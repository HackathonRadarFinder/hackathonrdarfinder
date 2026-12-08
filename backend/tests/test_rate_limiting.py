"""Tests for per-process IP and signed-token-account rate limiting and trusted-proxy handling."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import rate_limit as rl
from app.core.config import Settings, parse_trusted_proxy_networks, settings
from app.core.security import create_access_token
from app.main import app


def assert_rate_limit_headers(response, limit):
    assert response.status_code == 429
    assert response.headers["X-RateLimit-Limit"] == str(limit)
    assert response.headers["X-RateLimit-Remaining"] == "0"
    assert int(response.headers["X-RateLimit-Reset"]) >= 1
    assert int(response.headers["Retry-After"]) >= 1
    assert response.headers["X-Request-ID"] == response.json()["request_id"]
    assert response.json()["code"] == "RATE_LIMIT_EXCEEDED"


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

    with TestClient(app, raise_server_exceptions=False, client=("10.0.0.5", 50000)) as client:
        yield client, fake_now, monkeypatch


def test_trusted_proxy_settings_validate_and_cache_networks():
    settings_kwargs = {
        "DATABASE_URL": "sqlite+pysqlite://",
        "SECRET_KEY": "trusted-proxy-validation-secret-key",
    }

    with pytest.raises(ValidationError):
        Settings(**settings_kwargs, TRUSTED_PROXY_IPS="not-an-ip")

    configured = Settings(
        **settings_kwargs,
        TRUSTED_PROXY_IPS="10.0.0.0/8, 192.0.2.7",
    )
    networks = parse_trusted_proxy_networks(configured.TRUSTED_PROXY_IPS)
    assert [str(network) for network in networks] == ["10.0.0.0/8", "192.0.2.7/32"]
    assert parse_trusted_proxy_networks(configured.TRUSTED_PROXY_IPS) is networks


def test_ip_rate_limit_429_retry_after_and_window_reset(rate_limited_client):
    client, fake_now, _ = rate_limited_client

    for expected_remaining in ("3", "2", "1", "0"):
        resp = client.get("/api/v1/auth/status")
        assert resp.status_code == 200
        assert resp.headers["X-RateLimit-Limit"] == "4"
        assert resp.headers["X-RateLimit-Remaining"] == expected_remaining
        assert int(resp.headers["X-RateLimit-Reset"]) >= 1

    blocked = client.get("/api/v1/auth/status")
    assert_rate_limit_headers(blocked, 4)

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
    assert client.post("/auth/login", json={}).status_code == 422
    assert client.post("/api/v1/auth/login", json={}).status_code == 422
    assert_rate_limit_headers(client.post("/auth/login", json={}), 2)


def test_spoofed_forwarding_headers_ignored_when_proxy_untrusted(rate_limited_client):
    client, _, monkeypatch = rate_limited_client

    # With TRUSTED_PROXY_IPS empty, rotating X-Forwarded-For must NOT bypass IP limits.
    for idx in range(4):
        resp = client.get("/api/v1/auth/status", headers={"X-Forwarded-For": f"203.0.113.{idx + 1}"})
        assert resp.status_code == 200

    blocked = client.get("/api/v1/auth/status", headers={"X-Forwarded-For": "198.51.100.99"})
    assert blocked.status_code == 429

    # A configured proxy range that does not contain TestClient's peer is still untrusted.
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "127.0.0.1/32")
    assert client.get("/api/v1/auth/status", headers={"X-Real-IP": "198.51.100.55"}).status_code == 429


def test_trusted_proxy_extracts_client_ip_through_testclient(rate_limited_client):
    client, _, monkeypatch = rate_limited_client
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "10.0.0.0/8")
    monkeypatch.setattr(settings, "RATE_LIMIT_PUBLIC_LIMIT", 1)
    rl.rate_limiter.reset()

    forwarded = {"X-Forwarded-For": "198.51.100.10, 10.0.0.2"}
    assert client.get("/api/v1/auth/status", headers=forwarded).status_code == 200
    assert_rate_limit_headers(client.get("/api/v1/auth/status", headers=forwarded), 1)

    # The rightmost untrusted hop is selected even when earlier hops differ.
    different_client = {"X-Forwarded-For": "198.51.100.99, 203.0.113.44, 10.0.0.2"}
    assert client.get("/api/v1/auth/status", headers=different_client).status_code == 200


def test_unknown_routes_share_bucket_and_expire(rate_limited_client):
    client, fake_now, _ = rate_limited_client
    for path in (
        "/unknown-one/first",
        "/unknown-two/second",
        "/unknown-three/third",
        "/unknown-four/fourth",
    ):
        assert client.get(path).status_code == 404

    assert_rate_limit_headers(client.get("/unknown-five/fifth"), 4)
    fake_now[0] += 61.0
    assert client.get("/unknown-six/sixth").status_code == 404


def test_store_prunes_expired_buckets_and_enforces_capacity():
    now = [1000.0]
    store = rl.InMemorySlidingWindowStore(clock=lambda: now[0], max_buckets=2)

    store.check_and_record([(("ip", "unknown", "first"), 4)], 60)
    now[0] += 61.0
    store.check_and_record([(("ip", "unknown", "second"), 4)], 60)
    assert store.bucket_count == 1

    store.check_and_record([(("ip", "unknown", "third"), 4)], 60)
    store.check_and_record([(("ip", "unknown", "fourth"), 4)], 60)
    assert store.bucket_count == 2


@pytest.mark.parametrize(
    "path,bucket_name",
    [
        ("/api/v1/admin/status", "admin"),
        ("/api/v1/admin/ingestion/unknown", "admin_ingestion"),
    ],
)
def test_authenticated_admin_routes_apply_both_quotas_and_preserve_429_headers(
    rate_limited_client, path, bucket_name
):
    client, _, monkeypatch = rate_limited_client
    import app.main as main_mod

    account_id = "11111111-1111-1111-1111-111111111111"
    buckets = rl.resolve_buckets("GET", path, "203.0.113.1", account_id)
    assert {key[1] for key, _ in buckets} == {bucket_name}
    assert {key[0] for key, _ in buckets} == {"ip", "acct"}
    assert {limit for _, limit in buckets} == {settings.RATE_LIMIT_ADMIN_LIMIT}

    expected_status = 200 if path == "/api/v1/admin/status" else 404

    # Rotating IPs isolates and verifies the account quota.
    ips = iter(["198.51.100.1", "198.51.100.2", "198.51.100.3"])
    monkeypatch.setattr(main_mod, "extract_client_ip", lambda _req: next(ips))
    token = create_access_token(account_id, "administrator")
    auth = {"Authorization": f"Bearer {token}"}
    assert client.get(path, headers=auth).status_code == expected_status
    assert client.get(path, headers=auth).status_code == expected_status
    assert_rate_limit_headers(client.get(path, headers=auth), settings.RATE_LIMIT_ADMIN_LIMIT)

    # A shared IP across different accounts independently hits the IP quota.
    rl.rate_limiter.reset()
    monkeypatch.setattr(main_mod, "extract_client_ip", lambda _req: "203.0.113.8")
    for _ in range(settings.RATE_LIMIT_ADMIN_LIMIT):
        token = create_access_token(str(uuid4()), "administrator")
        response = client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == expected_status
    token = create_access_token(str(uuid4()), "administrator")
    assert_rate_limit_headers(
        client.get(path, headers={"Authorization": f"Bearer {token}"}),
        settings.RATE_LIMIT_ADMIN_LIMIT,
    )


def test_unknown_routes_resolve_to_shared_bucket():
    assert rl.resolve_buckets("GET", "/unknown-one/a", "203.0.113.1", None) == rl.resolve_buckets(
        "GET", "/unknown-two/b", "203.0.113.1", None
    )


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
