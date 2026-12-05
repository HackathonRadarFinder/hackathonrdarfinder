"""Tests for per-process IP and signed-token-account rate limiting and trusted-proxy handling."""
import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit as rl
from app.core.config import settings
from app.core.security import create_access_token
from app.main import app


@pytest.fixture
def rate_limited_client(monkeypatch):
    fake_now = [1000.0]
    store = rl.InMemorySlidingWindowStore(clock=lambda: fake_now[0])
    monkeypatch.setattr(rl, "rate_limiter", store)
    # `app.main` imported `rate_limiter` directly; patch that binding too.
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "rate_limiter", store)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "")
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_SECONDS", 60)
    monkeypatch.setattr(settings, "RATE_LIMIT_PUBLIC_LIMIT", 4)
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_ACCOUNT_LIMIT", 3)
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_LIMIT", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_PASSWORD_RESET_LIMIT", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_ADMIN_LIMIT", 2)

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, fake_now, monkeypatch


def test_ip_rate_limit_429_retry_after_and_window_reset(rate_limited_client):
    client, fake_now, _ = rate_limited_client

    for expected_remaining in ("3", "2", "1", "0"):
        resp = client.get("/api/v1/auth/status")
        assert resp.status_code == 200
        assert resp.headers["X-RateLimit-Limit"] == "4"
        assert resp.headers["X-RateLimit-Remaining"] == expected_remaining
        assert int(resp.headers["X-RateLimit-Reset"]) >= 1

    blocked = client.get("/api/v1/auth/status")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.headers["X-RateLimit-Remaining"] == "0"
    assert blocked.headers["X-Request-ID"] == blocked.json()["request_id"]
    assert blocked.json()["code"] == "RATE_LIMIT_EXCEEDED"

    # Advance clock past the 60s window and verify requests succeed again.
    fake_now[0] += 61.0
    recovered = client.get("/api/v1/auth/status")
    assert recovered.status_code == 200


def test_legacy_aliases_share_canonical_rate_limit_bucket(rate_limited_client):
    client, _, _ = rate_limited_client

    # Public limit is 4: split requests across /auth/status and /api/v1/auth/status.
    assert client.get("/auth/status").status_code == 200
    assert client.get("/api/v1/auth/status").status_code == 200
    assert client.get("/auth/status").status_code == 200
    assert client.get("/api/v1/auth/status").status_code == 200

    # 5th request on either alias must return 429.
    assert client.get("/auth/status").status_code == 429
    assert client.get("/api/v1/auth/status").status_code == 429

    # Login limit is 2: split across legacy and v1 paths.
    assert client.post("/auth/login", json={"email": "a@example.com", "password": "bad"}).status_code in (401, 422, 500)
    assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "bad"}).status_code in (401, 422, 500)
    assert client.post("/auth/login", json={"email": "a@example.com", "password": "bad"}).status_code == 429


def test_spoofed_forwarding_headers_ignored_when_proxy_untrusted(rate_limited_client):
    client, _, monkeypatch = rate_limited_client

    # With TRUSTED_PROXY_IPS empty, rotating X-Forwarded-For must NOT bypass IP limits.
    for idx in range(4):
        resp = client.get("/api/v1/auth/status", headers={"X-Forwarded-For": f"203.0.113.{idx + 1}"})
        assert resp.status_code == 200

    blocked = client.get("/api/v1/auth/status", headers={"X-Forwarded-For": "198.51.100.99"})
    assert blocked.status_code == 429

    # When TestClient's peer ("testclient") is untrusted and a valid IP proxy IS trusted:
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "127.0.0.1/32")
    # Peer is "testclient" (not 127.0.0.1), so headers remain ignored.
    assert client.get("/api/v1/auth/status", headers={"X-Real-IP": "198.51.100.55"}).status_code == 429


def test_trusted_proxy_extracts_rightmost_untrusted_ip_and_account_limit_across_ips(rate_limited_client):
    client, _, monkeypatch = rate_limited_client
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "127.0.0.1,10.0.0.0/8")

    # Verify rightmost untrusted hop logic directly for proxy peers.
    class _Addr:
        host = "10.0.0.5"

    class _Req:
        client = _Addr()
        headers = {"X-Forwarded-For": "198.51.100.10, 203.0.113.44, 10.0.0.2"}

    assert rl.extract_client_ip(_Req()) == "203.0.113.44"

    # Signed-token account limit (3) applies across distinct client IPs when peer is trusted.
    # For TestClient, patch extract_client_ip to simulate rotating IPs behind a trusted proxy.
    ips = iter(["198.51.100.1", "198.51.100.2", "198.51.100.3", "198.51.100.4"])
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "extract_client_ip", lambda _req: next(ips))

    token = create_access_token("11111111-1111-1111-1111-111111111111", "user")
    auth = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/auth/status", headers=auth).status_code == 200
    assert client.get("/api/v1/auth/status", headers=auth).status_code == 200
    assert client.get("/auth/status", headers=auth).status_code == 200
    # 4th request from a brand-new IP must still hit the account limit of 3.
    blocked = client.get("/api/v1/auth/status", headers=auth)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1


def test_unsigned_or_forged_jwt_does_not_create_account_bucket(rate_limited_client):
    client, _, _ = rate_limited_client
    forged = {"Authorization": "Bearer header.eyJzdWIiOiAiMTExMTExMTEtMTExMS0xMTExLTExMTEtMTExMTExMTExMTExIn0.sig"}
    # Falls back to IP limit (4) rather than account limit (3).
    for _ in range(4):
        assert client.get("/api/v1/auth/status", headers=forged).status_code == 200
    assert client.get("/api/v1/auth/status", headers=forged).status_code == 429


def test_health_probes_are_exempt_from_rate_limits(rate_limited_client):
    client, _, _ = rate_limited_client
    for _ in range(10):
        assert client.get("/health").status_code == 200
