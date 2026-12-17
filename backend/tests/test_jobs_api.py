"""BAC-03: /api/v1/jobs and /api/v1/internships — 14-day cutoff, closing date, fresher filter, pagination.

Runs on SQLite by default; set RADAR_POSTGRES_ACCEPTANCE_URL to also run against PostgreSQL 16.
"""
import os
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models.job import Employer, Job
from app.schemas.job import JobsListParams
from app.services import job_service


def utcnow():
    return job_service.utcnow()


@pytest.fixture(params=["sqlite", "postgres"])
def api(request, tmp_path):
    if request.param == "sqlite":
        engine = create_engine(f"sqlite+pysqlite:///{(tmp_path / 'jobs_api.db').as_posix()}",
                               connect_args={"check_same_thread": False})
    else:
        url = os.getenv("RADAR_POSTGRES_ACCEPTANCE_URL")
        if not url:
            pytest.skip("Set RADAR_POSTGRES_ACCEPTANCE_URL for PostgreSQL 16 runs")
        engine = create_engine(url, pool_pre_ping=True)
    Base.metadata.create_all(engine, tables=[Employer.__table__, Job.__table__])
    sessions = sessionmaker(bind=engine, autoflush=False)

    def override_get_db():
        with sessions() as db:
            yield db

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield SimpleNamespace(client=client, sessions=sessions)
    finally:
        with sessions() as db:
            db.execute(delete(Job))
            db.execute(delete(Employer))
            db.commit()
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        if request.param == "sqlite":
            Base.metadata.drop_all(engine, tables=[Job.__table__, Employer.__table__])
        engine.dispose()


def seed(api, title="Junior Python Developer", employer="Acme Corp", published=None, **fields):
    """Insert one listing; `published` is a timedelta ago (or datetime) for first_published_at."""
    published = published if isinstance(published, datetime) else utcnow() - (published or timedelta(hours=1))
    with api.sessions() as db:
        owner = db.scalar(select(Employer).where(Employer.normalized_name == employer.lower()))
        if owner is None:
            owner = Employer(name=employer, normalized_name=employer.lower())
            db.add(owner)
            db.flush()
        job = Job(employer_id=owner.id, title=title, job_type=fields.pop("job_type", "job"),
                  apply_url=fields.pop("apply_url", f"https://jobs.example/{uuid.uuid4()}"),
                  source=fields.pop("source", "careers-site"), first_published_at=published,
                  last_checked_at=fields.pop("last_checked_at", utcnow()), **fields)
        db.add(job)
        db.commit()
        return str(job.id)


def names(response):
    assert response.status_code == 200, response.text
    return [row["title"] for row in response.json()["data"]]


def test_jobs_and_internships_are_separate_v1_collections(api):
    seed(api, title="Backend Engineer")
    seed(api, title="Apprentice Analyst", job_type="apprenticeship")
    seed(api, title="Data Intern", job_type="internship")
    assert sorted(names(api.client.get("/api/v1/jobs"))) == ["Apprentice Analyst", "Backend Engineer"]
    assert names(api.client.get("/api/v1/internships")) == ["Data Intern"]
    body = api.client.get("/api/v1/jobs").json()
    assert set(body) == {"message", "data", "total", "page", "page_size"}
    assert (body["total"], body["page"], body["page_size"]) == (2, 1, 20)
    assert names(api.client.get("/api/v1/jobs", params={"job_type": "apprenticeship"})) == ["Apprentice Analyst"]


# ---------- 14-day expiry cutoff ----------

def test_14_day_cutoff_through_the_api(api):
    seed(api, title="Day 13", published=timedelta(days=13, hours=23))
    seed(api, title="Day 14 plus", published=timedelta(days=14, minutes=5))
    seed(api, title="Day 30", published=timedelta(days=30))
    assert names(api.client.get("/api/v1/jobs")) == ["Day 13"]
    assert sorted(names(api.client.get("/api/v1/jobs/archive"))) == ["Day 14 plus", "Day 30"]
    expired = api.client.get("/api/v1/jobs/archive", params={"reason": "expired"})
    assert sorted(names(expired)) == ["Day 14 plus", "Day 30"]


def test_14_day_boundary_is_inclusive_and_exact(api):
    published = datetime(2026, 11, 24, 12, 0, 0)
    seed(api, title="Boundary", published=published)
    with api.sessions() as db:
        def count(now, archive=False):
            return job_service.list_listings(db, "jobs", JobsListParams(), archive=archive, now=now)[1]
        limit = published + timedelta(days=14)
        assert count(limit - timedelta(seconds=1)) == 1
        assert count(limit) == 1          # exactly 14 days after first publication is still active
        assert count(limit + timedelta(seconds=1)) == 0
        assert count(limit + timedelta(seconds=1), archive=True) == 1
        assert count(limit, archive=True) == 0


def test_expired_detail_is_404_but_served_by_archive_detail(api):
    fresh = seed(api, title="Fresh", published=timedelta(days=1))
    stale = seed(api, title="Stale", published=timedelta(days=20))
    assert api.client.get(f"/api/v1/jobs/{fresh}").status_code == 200
    gone = api.client.get(f"/api/v1/jobs/{stale}")
    assert gone.status_code == 404 and gone.json()["code"] == "job_not_found"
    archived = api.client.get(f"/api/v1/jobs/archive/{stale}").json()["data"]
    assert archived["archive_reason"] == "expired" and archived["title"] == "Stale"
    assert api.client.get(f"/api/v1/jobs/archive/{fresh}").status_code == 404
    assert api.client.get(f"/api/v1/jobs/{fresh}").json()["data"]["archive_reason"] is None


def test_archived_at_removes_a_listing_from_active_results_immediately(api):
    seed(api, title="Archived early", archived_at=utcnow(), published=timedelta(days=1))
    seed(api, title="Still active", published=timedelta(days=1))
    assert names(api.client.get("/api/v1/jobs")) == ["Still active"]
    assert names(api.client.get("/api/v1/jobs/archive", params={"reason": "archived"})) == ["Archived early"]


# ---------- closing-date cutoff ----------

def test_closing_date_ends_visibility_before_14_days(api):
    now = utcnow()
    seed(api, title="Closes soon", closes_at=now + timedelta(days=2), published=timedelta(days=1))
    seed(api, title="Closed yesterday", closes_at=now - timedelta(days=1), published=timedelta(days=2))
    seed(api, title="Closes far away", closes_at=now + timedelta(days=60), published=timedelta(days=1))
    active = {row["title"]: row for row in api.client.get("/api/v1/jobs").json()["data"]}
    assert set(active) == {"Closes soon", "Closes far away"}
    far = active["Closes far away"]
    assert datetime.fromisoformat(far["visible_until"].removesuffix("Z")) - \
        datetime.fromisoformat(far["first_published_at"].removesuffix("Z")) == timedelta(days=14)
    soon = datetime.fromisoformat(active["Closes soon"]["visible_until"].removesuffix("Z"))
    assert abs(soon - (now + timedelta(days=2))) < timedelta(seconds=5)
    assert names(api.client.get("/api/v1/jobs/archive")) == ["Closed yesterday"]
    assert names(api.client.get("/api/v1/jobs/archive", params={"reason": "closed"})) == ["Closed yesterday"]
    assert names(api.client.get("/api/v1/jobs/archive", params={"reason": "expired"})) == []


def test_closing_date_boundary_is_inclusive(api):
    closes = datetime(2026, 12, 10, 18, 0, 0)
    seed(api, title="Closing", closes_at=closes, published=datetime(2026, 12, 8, 9, 0, 0))
    with api.sessions() as db:
        def count(now, archive=False):
            return job_service.list_listings(db, "jobs", JobsListParams(), archive=archive, now=now)[1]
        assert count(closes) == 1
        assert count(closes + timedelta(seconds=1)) == 0
        assert count(closes + timedelta(seconds=1), archive=True) == 1


def test_closed_precedes_expired_and_archive_reason_filter_validates(api):
    seed(api, title="Closed and old", closes_at=utcnow() - timedelta(days=3), published=timedelta(days=30))
    rows = api.client.get("/api/v1/jobs/archive").json()["data"]
    assert [row["archive_reason"] for row in rows] == ["closed"]
    assert api.client.get("/api/v1/jobs/archive", params={"reason": "bogus"}).status_code == 422


# ---------- fresher-only filter ----------

def test_fresher_filter_hides_senior_only_roles(api):
    seed(api, title="Graduate Engineer", experience_min_years=0)
    seed(api, title="Platform Engineer", seniority="senior")
    seed(api, title="Senior Backend Developer")
    seed(api, title="Data Engineer", experience_min_years=5)
    seed(api, title="VP of Engineering")
    seed(api, title="Sr. QA Analyst")
    seed(api, title="Senior Mentor Program", seniority="entry")  # explicitly entry-level wins over the title
    seed(api, title="Lead Generation Executive")
    assert sorted(names(api.client.get("/api/v1/jobs"))) == [
        "Graduate Engineer", "Lead Generation Executive", "Senior Mentor Program"]
    everything = names(api.client.get("/api/v1/jobs", params={"fresher_only": "false"}))
    assert len(everything) == 8


def test_internships_are_not_hidden_by_senior_sounding_titles(api):
    seed(api, title="Senior Intern Buddy", job_type="internship")
    seed(api, title="Principal Scientist Intern", job_type="internship", seniority="senior")
    assert names(api.client.get("/api/v1/internships")) == ["Senior Intern Buddy"]
    assert len(names(api.client.get("/api/v1/internships", params={"fresher_only": "false"}))) == 2


def test_fresher_experience_threshold(api):
    seed(api, title="One year role", experience_min_years=1)
    seed(api, title="Two year role", experience_min_years=2)
    assert names(api.client.get("/api/v1/jobs")) == ["One year role"]


# ---------- pagination and sorting ----------

def test_pagination_metadata_and_stable_ordering(api):
    for index in range(5):
        seed(api, title=f"Role {index}", published=timedelta(hours=index + 1))
    first = api.client.get("/api/v1/jobs", params={"page": 1, "page_size": 2}).json()
    second = api.client.get("/api/v1/jobs", params={"page": 2, "page_size": 2}).json()
    third = api.client.get("/api/v1/jobs", params={"page": 3, "page_size": 2}).json()
    assert [r["title"] for r in first["data"]] == ["Role 0", "Role 1"]
    assert [r["title"] for r in second["data"]] == ["Role 2", "Role 3"]
    assert [r["title"] for r in third["data"]] == ["Role 4"]
    assert all(page["total"] == 5 and page["page_size"] == 2 for page in (first, second, third))
    assert (first["page"], second["page"], third["page"]) == (1, 2, 3)
    assert api.client.get("/api/v1/jobs", params={"page": 9}).json()["data"] == []
    assert api.client.get("/api/v1/jobs", params={"page": 9}).json()["total"] == 5


def test_sorting_and_posted_date_filters(api):
    seed(api, title="Newest", published=timedelta(hours=1))
    seed(api, title="Middle", published=timedelta(days=3))
    seed(api, title="Oldest", published=timedelta(days=10))
    assert names(api.client.get("/api/v1/jobs")) == ["Newest", "Middle", "Oldest"]
    assert names(api.client.get("/api/v1/jobs", params={"sort": "posted_asc"})) == ["Oldest", "Middle", "Newest"]
    assert names(api.client.get("/api/v1/jobs", params={"sort": "title"})) == ["Middle", "Newest", "Oldest"]
    assert names(api.client.get("/api/v1/jobs", params={"posted_within_days": 5})) == ["Newest", "Middle"]
    cutoff = (utcnow() - timedelta(days=2)).date().isoformat()
    assert names(api.client.get("/api/v1/jobs", params={"posted_after": cutoff})) == ["Newest"]
    # the source's own posted date wins over first_published_at for the posted filters
    seed(api, title="Old posting, new here", published=timedelta(hours=2), posted_at=utcnow() - timedelta(days=9))
    assert "Old posting, new here" not in names(api.client.get("/api/v1/jobs", params={"posted_within_days": 5}))


# ---------- discovery filters ----------

def test_filters_role_skills_remote_location_employer(api):
    seed(api, title="Junior Python Developer", skills=["Python", "SQL"], remote_mode="hybrid",
         city="Bengaluru", country="India", location_text="Bengaluru, India")
    seed(api, title="QA Trainee", employer="Globex", skills=["selenium"], remote_mode="onsite",
         city="Berlin", country="Germany")
    seed(api, title="Cloud Associate", employer="Initech", skills=["AWS", "python"], remote_mode="remote")
    get = lambda **p: sorted(names(api.client.get("/api/v1/jobs", params=p)))  # noqa: E731
    assert get(role="python") == ["Junior Python Developer"]
    assert get(role="PYTHON") == ["Junior Python Developer"]
    assert get(skills="python") == ["Cloud Associate", "Junior Python Developer"]
    assert get(skills="PYTHON, sql", skills_match="any") == ["Cloud Associate", "Junior Python Developer"]
    assert get(skills=["python", "aws"], skills_match="all") == ["Cloud Associate"]
    assert get(skills="pyth") == []  # whole skill only, not a fragment
    assert get(remote_mode="remote") == ["Cloud Associate"]
    assert get(location="berlin") == ["QA Trainee"]
    assert get(location="germany") == ["QA Trainee"]
    assert get(country="INDIA") == ["Junior Python Developer"]
    assert get(employer="glob") == ["QA Trainee"]
    assert get(employer="acme", remote_mode="hybrid", skills="sql") == ["Junior Python Developer"]
    assert get(role="no-such-role") == []


def test_employer_id_filter_and_wildcards_are_literal(api):
    seed(api, title="Acme role")
    seed(api, title="100% Remote Role", employer="Other")
    with api.sessions() as db:
        acme = str(db.scalar(select(Employer.id).where(Employer.name == "Acme Corp")))
    assert names(api.client.get("/api/v1/jobs", params={"employer_id": acme})) == ["Acme role"]
    assert names(api.client.get("/api/v1/jobs", params={"role": "%"})) == ["100% Remote Role"]
    assert names(api.client.get("/api/v1/jobs", params={"role": "_"})) == []
    assert api.client.get("/api/v1/jobs", params={"employer_id": "not-a-uuid"}).status_code == 422


def test_archive_uses_the_same_filters_and_stays_per_kind(api):
    seed(api, title="Old Intern", job_type="internship", skills=["java"], published=timedelta(days=30))
    seed(api, title="Old Job", published=timedelta(days=30))
    assert names(api.client.get("/api/v1/internships/archive")) == ["Old Intern"]
    assert names(api.client.get("/api/v1/internships/archive", params={"skills": "java"})) == ["Old Intern"]
    assert names(api.client.get("/api/v1/internships/archive", params={"skills": "go"})) == []
    assert names(api.client.get("/api/v1/jobs/archive")) == ["Old Job"]
    assert names(api.client.get("/api/v1/internships")) == []


# ---------- validation, detail shape ----------

def test_validation_errors_use_the_standard_error_envelope(api):
    for params in ({"page": 0}, {"page_size": 101}, {"remote_mode": "moon"}, {"sort": "random"},
                   {"posted_after": "12/01/2026"}, {"posted_within_days": 0}, {"unknown": "1"},
                   {"posted_within_days": 3, "posted_after": "2026-12-01"}, {"job_type": "internship"},
                   {"skills": "bad\"skill"}, {"skills": "x" * 51}):
        response = api.client.get("/api/v1/jobs", params=params)
        assert response.status_code == 422, params
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert api.client.get("/api/v1/internships", params={"job_type": "job"}).status_code == 422
    assert api.client.get("/api/v1/jobs/not-a-uuid").status_code == 422
    assert api.client.get(f"/api/v1/jobs/{uuid.uuid4()}").status_code == 404


def test_detail_shape_source_freshness_and_unknown_fields(api):
    job_id = seed(api, title="Sparse listing", source="acme-careers", apply_url="https://acme.example/apply/1")
    data = api.client.get(f"/api/v1/jobs/{job_id}").json()["data"]
    assert data["employer"] == "Acme Corp" and data["source"] == "acme-careers"
    assert data["apply_url"] == "https://acme.example/apply/1"
    assert data["compensation"] is None and data["location"] is None and data["skills"] == []
    assert {"location", "country", "remote_mode", "compensation", "skills", "experience", "closes_at",
            "posted_at"} <= set(data["unknown_fields"])
    assert data["first_published_at"].endswith("Z") and data["visible_until"].endswith("Z")
    assert data["updated_at"] == data["last_checked_at"]
    assert api.client.get(f"/api/v1/internships/{job_id}").status_code == 404  # wrong collection


def test_location_display_falls_back_to_city_and_country(api):
    seed(api, title="City only", city="Pune", country="India")
    assert api.client.get("/api/v1/jobs").json()["data"][0]["location"] == "Pune, India"


def test_internships_router_is_mounted_via_the_optional_router_hook():
    paths = set(app.openapi()["paths"])
    assert {"/api/v1/jobs", "/api/v1/jobs/archive", "/api/v1/jobs/archive/{job_id}", "/api/v1/jobs/{job_id}",
            "/api/v1/internships", "/api/v1/internships/archive", "/api/v1/internships/archive/{job_id}",
            "/api/v1/internships/{job_id}"} <= paths
