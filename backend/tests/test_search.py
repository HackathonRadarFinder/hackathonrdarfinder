import pytest
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models
from app.core.database import Base, get_db
from app.main import app
from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.models.investor import Investor
from app.models.organization import Organization


@pytest.fixture
def search_client(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'search.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False)

    with SessionLocal() as db:
        organization = Organization(
            name="Search Test Organization",
            website="https://example.org",
        )
        db.add(organization)
        db.flush()

        db.add(
            Hackathon(
                title="Java Coding Challenge",
                organization_id=organization.id,
                location="Bengaluru",
                mode="online",
            )
        )

        db.add(
            Institution(
                identifier="SEARCH-TEST-001",
                name="Bengaluru Engineering College",
                state="Karnataka",
                district="Bengaluru Urban",
                city="Bengaluru",
                category="University",
                university="Test University",
                country="India",
                website="https://college.example.edu",
                event_urls=[],
                provenance={"source": "test"},
                last_verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
                permission_status="public_directory",
            )
        )

        db.add(Investor(name="Test Angel Investor"))
        db.commit()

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
            yield client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous

        Base.metadata.drop_all(engine)
        engine.dispose()


def test_search_hackathons(search_client):
    response = search_client.get(
        "/api/v1/search",
        params={"q": "Java", "type": "hackathon"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 1
    assert data["results"][0]["title"] == "Java Coding Challenge"


def test_search_colleges(search_client):
    response = search_client.get(
        "/api/v1/search",
        params={"q": "Bengaluru", "type": "college"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 1
    assert data["results"][0]["title"] == "Bengaluru Engineering College"


def test_search_investors(search_client):
    response = search_client.get(
        "/api/v1/search",
        params={"q": "Angel", "type": "investor"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 1
    assert data["results"][0]["title"] == "Test Angel Investor"


@pytest.mark.parametrize("entity_type", ["jobs", "internships"])
def test_optional_search_tables_return_empty_when_missing(
    search_client, entity_type
):
    response = search_client.get(
        "/api/v1/search",
        params={"q": "Java", "type": entity_type},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 0
    assert data["results"] == []


def test_search_returns_empty_for_no_match(search_client):
    response = search_client.get(
        "/api/v1/search",
        params={"q": "NoMatchingRecord123"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["results"] == []


def test_search_pagination(search_client):
    response = search_client.get(
        "/api/v1/search",
        params={"page": 1, "page_size": 1},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["page"] == 1
    assert data["page_size"] == 1
    assert len(data["results"]) == 1
    assert data["total"] >= 3