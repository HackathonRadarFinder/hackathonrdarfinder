"""Thread-safe per-process sliding-window rate limiter with trusted-proxy and canonical-bucket support.

Limitation: This limiter stores request timestamps in process memory, so it enforces limits
per worker process rather than globally across multiple workers or horizontally scaled replicas.
Multi-worker or multi-replica production deployments require either a single process or a shared
datastore backend (such as Redis).
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
import ipaddress
import math
import threading
import time
from typing import Callable
from uuid import UUID

import jwt
from fastapi import Request

from app.core.config import parse_trusted_proxy_networks, settings


_EXEMPT_PATHS = frozenset({"/health", "/ready", "/api/v1/health"})

_RESOURCE_ALIASES = {
    "events": "hackathons",
    "hackathons": "hackathons",
    "institutions": "colleges",
    "colleges": "colleges",
    "account": "users",
    "users": "users",
    "investors": "investors",
    "organizations": "organizations",
    "predictions": "predictions",
    "notifications": "notifications",
    "analytics": "analytics",
    "auth": "auth",
    "admin": "admin",
    "jobs": "jobs",
    "internships": "internships",
    "search": "search",
}


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int
    reset_at: int


class InMemorySlidingWindowStore:
    """Thread-safe in-process sliding-window counter store."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        max_buckets: int = 10_000,
    ):
        if max_buckets < 1:
            raise ValueError("max_buckets must be at least 1")
        self._clock = clock
        self._max_buckets = max_buckets
        self._lock = threading.Lock()
        self._buckets: OrderedDict[tuple[str, str, str], deque[float]] = OrderedDict()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    @property
    def bucket_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def _prune_expired_buckets(self, cutoff: float) -> None:
        while self._buckets:
            _, entries = next(iter(self._buckets.items()))
            if entries[-1] > cutoff:
                break
            self._buckets.popitem(last=False)

    def check_and_record(
        self,
        buckets: list[tuple[tuple[str, str, str], int]],
        window_seconds: int,
    ) -> RateLimitDecision:
        """Atomically evaluate all applicable buckets and record one hit when all permit."""
        now = self._clock()
        cutoff = now - window_seconds

        with self._lock:
            best_remaining: int | None = None
            enforced_limit = 0
            max_retry_after = 0

            # Ordered access lets expired idle buckets be removed without scanning the store.
            self._prune_expired_buckets(cutoff)

            required_keys = {key for key, _ in buckets}
            if len(required_keys) > self._max_buckets:
                retry_after = max(1, window_seconds)
                return RateLimitDecision(
                    allowed=False,
                    limit=min((limit for _, limit in buckets), default=1),
                    remaining=0,
                    retry_after=retry_after,
                    reset_at=int(time.time()) + retry_after,
                )

            # First pass: check whether any bucket is already full.
            for key, limit in buckets:
                entries = self._buckets.get(key)
                if entries is not None:
                    while entries and entries[0] <= cutoff:
                        entries.popleft()
                    if not entries:
                        self._buckets.pop(key, None)
                        entries = None
                    else:
                        self._buckets.move_to_end(key)

                count = len(entries) if entries is not None else 0
                if count >= limit:
                    oldest = entries[0] if entries else now
                    retry_after = max(1, math.ceil((oldest + window_seconds) - now))
                    if retry_after > max_retry_after:
                        max_retry_after = retry_after
                        enforced_limit = limit

            if max_retry_after > 0:
                reset_at = int(time.time()) + max_retry_after
                return RateLimitDecision(
                    allowed=False,
                    limit=enforced_limit,
                    remaining=0,
                    retry_after=max_retry_after,
                    reset_at=reset_at,
                )

            # Second pass: all buckets permit this request, so record it across all keys.
            for key, limit in buckets:
                entries = self._buckets.get(key)
                if entries is None:
                    while len(self._buckets) >= self._max_buckets:
                        oldest_unused = next(
                            (stored_key for stored_key in self._buckets if stored_key not in required_keys),
                            None,
                        )
                        if oldest_unused is None:
                            retry_after = max(1, window_seconds)
                            return RateLimitDecision(
                                allowed=False,
                                limit=limit,
                                remaining=0,
                                retry_after=retry_after,
                                reset_at=int(time.time()) + retry_after,
                            )
                        self._buckets.pop(oldest_unused)
                    entries = deque()
                    self._buckets[key] = entries
                self._buckets.move_to_end(key)
                entries.append(now)
                remaining = max(0, limit - len(entries))
                if best_remaining is None or remaining < best_remaining:
                    best_remaining = remaining
                    enforced_limit = limit

            reset_at = int(time.time()) + window_seconds
            return RateLimitDecision(
                allowed=True,
                limit=enforced_limit,
                remaining=best_remaining if best_remaining is not None else 0,
                retry_after=0,
                reset_at=reset_at,
            )


def _is_trusted_ip(ip_str: str, networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> bool:
    if not ip_str or not networks:
        return False
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in networks)


def _parse_ip(candidate: str) -> str | None:
    token = candidate.strip()
    if not token:
        return None
    try:
        return str(ipaddress.ip_address(token))
    except ValueError:
        return None


def extract_client_ip(request: Request, trusted_proxies_raw: str | None = None) -> str:
    """Resolve the client IP, honoring forwarding headers only from configured trusted proxies."""
    peer_host = request.client.host if request.client and request.client.host else ""
    peer_ip = _parse_ip(peer_host) or peer_host
    networks = parse_trusted_proxy_networks(
        settings.TRUSTED_PROXY_IPS if trusted_proxies_raw is None else trusted_proxies_raw
    )

    if not _is_trusted_ip(peer_ip, networks):
        return peer_ip or "unknown"

    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        # Walk right-to-left skipping trusted proxy hops so client-injected left hops are ignored.
        hops = [part.strip() for part in xff.split(",") if part.strip()]
        for hop in reversed(hops):
            parsed = _parse_ip(hop)
            if parsed is None:
                continue
            if not _is_trusted_ip(parsed, networks):
                return parsed

    x_real_ip = _parse_ip(request.headers.get("X-Real-IP", ""))
    if x_real_ip is not None:
        return x_real_ip

    return peer_ip or "unknown"


def extract_signed_account_id(request: Request) -> str | None:
    """Extract the `sub` UUID from a validly signed access JWT (never from unverified claims)."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header:
        return None
    parts = auth_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    if not token:
        return None
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require": ["exp", "sub", "jti", "type"]},
        )
        if payload.get("type") != "access":
            return None
        subject = payload.get("sub")
        if not isinstance(subject, str):
            return None
        return str(UUID(subject))
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def canonicalize_path(path: str) -> str:
    """Strip `/api/v1` and trailing slashes so legacy and versioned aliases share one bucket."""
    normalized = path or "/"
    if normalized == settings.API_V1_PREFIX:
        normalized = "/"
    elif normalized.startswith(settings.API_V1_PREFIX + "/"):
        normalized = normalized[len(settings.API_V1_PREFIX):]
    if len(normalized) > 1:
        normalized = normalized.rstrip("/")
    return normalized


def resolve_buckets(
    method: str,
    path: str,
    client_ip: str,
    account_id: str | None,
) -> list[tuple[tuple[str, str, str], int]]:
    """Map an HTTP request to canonical `(key, limit)` pairs."""
    canonical = canonicalize_path(path)
    upper_method = method.upper()

    if upper_method == "POST":
        if canonical == "/auth/login":
            return [(("ip", "auth_login", client_ip), settings.RATE_LIMIT_LOGIN_LIMIT)]
        if canonical == "/auth/register":
            return [(("ip", "auth_register", client_ip), settings.RATE_LIMIT_REGISTER_LIMIT)]
        if canonical in {"/auth/password-reset/request", "/auth/password-reset/confirm"}:
            return [(("ip", "password_reset", client_ip), settings.RATE_LIMIT_PASSWORD_RESET_LIMIT)]

    if (
        canonical == "/admin/discovery"
        or canonical.startswith("/admin/discovery/")
        or canonical == "/admin/ingestion"
        or canonical.startswith("/admin/ingestion/")
    ):
        buckets = [(("ip", "admin_ingestion", client_ip), settings.RATE_LIMIT_ADMIN_LIMIT)]
        if account_id:
            buckets.append((("acct", "admin_ingestion", account_id), settings.RATE_LIMIT_ADMIN_LIMIT))
        return buckets

    if canonical == "/admin" or canonical.startswith("/admin/"):
        buckets = [(("ip", "admin", client_ip), settings.RATE_LIMIT_ADMIN_LIMIT)]
        if account_id:
            buckets.append((("acct", "admin", account_id), settings.RATE_LIMIT_ADMIN_LIMIT))
        return buckets

    first_segment = canonical.lstrip("/").split("/", 1)[0] or "root"
    resource = _RESOURCE_ALIASES.get(first_segment, "unknown")

    if account_id:
        return [
            (("acct", resource, account_id), settings.RATE_LIMIT_AUTH_ACCOUNT_LIMIT),
            (("ip", resource, client_ip), settings.RATE_LIMIT_PUBLIC_LIMIT),
        ]

    return [(("ip", resource, client_ip), settings.RATE_LIMIT_PUBLIC_LIMIT)]


rate_limiter = InMemorySlidingWindowStore()


def is_rate_limit_exempt(path: str) -> bool:
    normalized = path.rstrip("/") or "/"
    return normalized in _EXEMPT_PATHS
