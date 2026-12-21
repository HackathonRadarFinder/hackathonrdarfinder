"""Tests for BAC-01 /api/v1 router registration, parity, RBAC preservation, and error headers."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models
from app.api import router as versioned_api_router
from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.core import Role, User
from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.models.investor import Investor
from app.models.organization import Organization
from app.schemas.user import UserRole


@pytest.fixture
def v1_client(tmp_path):
    engine = create_engine(
        f"sqlite+pysqlite:///{(tmp_path / 'v1-router.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_fk(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False)

    headers = {}
    with SessionLocal() as db:
        for role in UserRole:
            user = User(
                name=f"V1 {role.value}",
                email=f"v1-{role.value}@example.com",
                password_hash="not-for-login",
                roles=[Role(name=role.value)],
            )
            db.add(user)
            db.flush()
            token = create_access_token(user.id, role.value)
            headers[role.value] = {"Authorization": f"Bearer {token}"}

        org = Organization(name="V1 Org", website="https://example.org")
        db.add(org)
        db.flush()

        inst = Institution(
            identifier="AISHE-V1-1",
            name="V1 Institute of Technology",
            state="Karnataka",
            district="Bengaluru Urban",
            city="Bengaluru",
            category="University",
            website="https://vit.example.edu",
            event_urls=["https://vit.example.edu/events"],
            provenance={"source": "test"},
            last_verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
            permission_status="public_directory",
        )
        db.add(inst)
        db.flush()

        hack = Hackathon(
            title="V1 Parity Hackathon",
            organization_id=org.id,
            location="Bengaluru",
            mode="online",
            state="Karnataka",
            institution_id=inst.id,
        )
        db.add(hack)
        db.add(Investor(name="V1 Seed Fund"))
        db.commit()
        seeded = {"org_id": org.id, "hackathon_id": hack.id}

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, headers, seeded
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.mark.parametrize(
    "resource",
    [
        "hackathons",
        "investors",
        "colleges",
        "users",
        "auth",
        "organizations",
        "predictions",
        "notifications",
        "analytics",
        "admin",
        "admin/ingestion",
        "health",
    ],
)
def test_versioned_resources_registered_in_openapi(resource):
    response = TestClient(app).get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    prefix = f"/api/v1/{resource}"
    assert any(path == prefix or path.startswith(prefix + "/") for path in paths)


def test_optional_v1_router_is_empty_when_module_is_missing(monkeypatch):
    def missing_module(name):
        raise ModuleNotFoundError(f"No module named '{name}'", name=name)

    monkeypatch.setattr(versioned_api_router, "import_module", missing_module)
    assert versioned_api_router._optional_v1_router("jobs").routes == []


def test_optional_v1_router_does_not_hide_nested_import_errors(monkeypatch):
    def missing_dependency(_module_path):
        raise ModuleNotFoundError("No module named 'jobs_dependency'", name="jobs_dependency")

    monkeypatch.setattr(versioned_api_router, "import_module", missing_dependency)
    with pytest.raises(ModuleNotFoundError, match="jobs_dependency"):
        versioned_api_router._optional_v1_router("jobs")


def test_versioned_operations_have_unique_swagger_tags():
    response = TestClient(app).get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    expected_tags = {
        ("/api/v1/admin/status", "get"): ["Admin"],
        ("/api/v1/auth/status", "get"): ["Authentication & RBAC"],
        ("/api/v1/admin/duplicates", "get"): ["Duplicate review"],
        ("/api/v1/notifications/", "get"): ["Notifications"],
        ("/api/v1/organizations/", "get"): ["Organizations"],
        ("/api/v1/predictions/catalog", "get"): ["Predictions"],
        ("/api/v1/admin/audit", "get"): ["Admin operations"],
    }

    for (path, method), expected in expected_tags.items():
        operation = paths[path][method]
        assert operation["tags"] == expected

    for path, path_item in paths.items():
        if not path.startswith("/api/v1/"):
            continue
        for method, operation in path_item.items():
            if method in {"get", "post", "put", "patch", "delete", "options", "head", "trace"}:
                tags = operation.get("tags", [])
                assert len(tags) == len(set(tags)), (path, method, tags)


def test_public_v1_endpoints_match_legacy_responses(v1_client):
    client, _, seeded = v1_client

    legacy_events = client.get("/events/")
    v1_hackathons = client.get("/api/v1/hackathons/")
    assert legacy_events.status_code == 200
    assert v1_hackathons.status_code == 200
    assert v1_hackathons.json() == legacy_events.json()

    hid = seeded["hackathon_id"]
    assert client.get(f"/api/v1/hackathons/{hid}").json() == client.get(f"/events/{hid}").json()
    assert (
        client.get(f"/api/v1/hackathons/{hid}/discovery").json()
        == client.get(f"/events/{hid}/discovery").json()
    )

    assert client.get("/api/v1/investors").json() == client.get("/investors").json()
    assert client.get("/api/v1/colleges").json() == client.get("/colleges").json()
    assert client.get("/api/v1/colleges/facets").json() == client.get("/institutions/facets").json()
    assert client.get("/api/v1/colleges/coverage").json() == client.get("/institutions/coverage").json()
    assert client.get("/api/v1/organizations/").json() == client.get("/organizations/").json()
    v1_analytics = client.get("/api/v1/analytics").json()
    legacy_analytics = client.get("/analytics").json()
    v1_analytics.pop("generated_at", None)
    legacy_analytics.pop("generated_at", None)
    assert v1_analytics == legacy_analytics
    assert client.get("/api/v1/predictions/catalog").json() == client.get("/predictions/catalog").json()


def test_health_notifications_recommendations_and_profile_match_legacy(v1_client):
    client, headers, _ = v1_client

    legacy_health = client.get("/health")
    v1_health = client.get("/api/v1/health")
    assert legacy_health.status_code == v1_health.status_code == 200
    assert v1_health.json()["service"] == legacy_health.json()["service"]
    assert v1_health.json()["version"] == legacy_health.json()["version"]

    auth = headers["user"]
    legacy_notifications = client.get("/notifications/", headers=auth)
    v1_notifications = client.get("/api/v1/notifications/", headers=auth)
    assert v1_notifications.status_code == legacy_notifications.status_code == 200
    assert v1_notifications.json() == legacy_notifications.json()

    legacy_recommendations = client.get("/account/recommendations", headers=auth)
    v1_recommendations = client.get("/api/v1/users/recommendations", headers=auth)
    assert v1_recommendations.status_code == legacy_recommendations.status_code == 200
    assert v1_recommendations.json() == legacy_recommendations.json()

    profile_update = {"name": "Updated V1 User"}
    v1_profile = client.put("/api/v1/users/profile", json=profile_update, headers=auth)
    legacy_profile = client.put("/account/profile", json=profile_update, headers=auth)
    assert v1_profile.status_code == legacy_profile.status_code == 200
    assert v1_profile.json() == legacy_profile.json()


def test_user_and_admin_ingestion_rbac_preserved_on_v1(v1_client):
    client, headers, seeded = v1_client

    # Unauthenticated access must fail with 401 and preserve WWW-Authenticate header.
    unauth_user = client.get("/api/v1/users/saved")
    assert unauth_user.status_code == 401
    assert unauth_user.headers.get("WWW-Authenticate") == "Bearer"
    assert {"code", "message", "details", "request_id", "timestamp"}.issubset(unauth_user.json())

    # Authenticated user can access /api/v1/users/*
    v1_save = client.put(f"/api/v1/users/saved/{seeded['hackathon_id']}", headers=headers["user"])
    legacy_save = client.put(f"/account/saved/{seeded['hackathon_id']}", headers=headers["user"])
    assert v1_save.status_code == legacy_save.status_code == 200
    assert v1_save.json() == legacy_save.json()
    assert len(client.get("/api/v1/users/saved", headers=headers["user"]).json()["data"]) == 1
    assert len(client.get("/account/saved", headers=headers["user"]).json()["data"]) == 1

    # Ordinary user cannot access admin or admin/ingestion endpoints or event writes.
    for method, path in [
        ("GET", "/api/v1/admin/stats"),
        ("GET", "/api/v1/admin/ingestion/institutions"),
        ("GET", "/api/v1/admin/ingestion/sources"),
        ("GET", "/api/v1/admin/ingestion/announcements"),
        ("POST", "/api/v1/admin/ingestion/dataset-imports"),
        ("POST", "/api/v1/hackathons/"),
    ]:
        unauth = client.request(method, path)
        assert unauth.status_code == 401, (method, path, unauth.text)
        assert unauth.headers.get("WWW-Authenticate") == "Bearer"

        forbidden = client.request(method, path, headers=headers["user"])
        assert forbidden.status_code == 403, (method, path, forbidden.text)

    # Authorized roles retain access on v1 routes.
    assert client.get("/api/v1/admin/stats", headers=headers["administrator"]).status_code == 200
    assert client.get("/api/v1/admin/ingestion/sources", headers=headers["source_manager"]).status_code == 200
    assert client.get("/api/v1/admin/ingestion/coverage", headers=headers["source_manager"]).status_code == 200
    assert client.get("/api/v1/admin/ingestion/announcements", headers=headers["reviewer"]).status_code == 200
    # Private staging table isn't configured in SQLite, so 503 proves RBAC passed into the handler.
    assert client.get("/api/v1/admin/ingestion/institutions", headers=headers["administrator"]).status_code == 503
