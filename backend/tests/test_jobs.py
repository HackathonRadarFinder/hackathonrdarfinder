"""JOB-01..JOB-03: /jobs and /internships discovery, 14-day visibility, archive, dedupe and auth."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.core import AuditLog, Role, User
from app.models.job import Employer, Job
from app.schemas.job import JobCreate
from app.services import job_service


def make_payload(**overrides):
    base = dict(
        title="Junior Python Developer", employer="Acme Corp", job_type="job", location="Bengaluru, India",
        country="India", remote_mode="hybrid", skills=["Python", "SQL"], source="careers-acme",
        application_url="https://careers.acme.example/jobs/101", requisition_id="REQ-101",
    )
    return {**base, **overrides}


@pytest.fixture
def api(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{(tmp_path / 'jobs.db').as_posix()}",
                           connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    sessions = sessionmaker(bind=engine, autoflush=False)
    Base.metadata.create_all(engine)
    with sessions() as db:
        manager = User(name="Source Manager", email="jobs-manager@example.com", password_hash="x",
                       roles=[Role(name="source_manager")])
        member = User(name="Member", email="jobs-member@example.com", password_hash="x",
                      roles=[Role(name="user")])
        db.add_all([manager, member])
        db.flush()
        tokens = (create_access_token(manager.id, "source_manager"), create_access_token(member.id, "user"))
        db.commit()

    def override_get_db():
        with sessions() as db:
            yield db

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield SimpleNamespace(
                client=client, sessions=sessions,
                manager={"Authorization": f"Bearer {tokens[0]}"}, member={"Authorization": f"Bearer {tokens[1]}"})
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        engine.dispose()


def seed(api, now=None, **overrides):
    with api.sessions() as db:
        job, _ = job_service.ingest_listing(db, JobCreate(**make_payload(**overrides)), now=now)
        return job.id


def ago(**delta):
    return job_service.utcnow() - timedelta(**delta)


def titles(response):
    assert response.status_code == 200, response.text
    return [row["title"] for row in response.json()["data"]]


# ---------- JOB-03 discovery ----------

def test_jobs_and_internships_are_separate_collections(api):
    seed(api, title="Backend Engineer", requisition_id="J1", application_url="https://x.example/j1")
    seed(api, title="Apprentice Analyst", job_type="apprenticeship", requisition_id="J2",
         application_url="https://x.example/j2")
    seed(api, title="Data Intern", job_type="internship", requisition_id="I1", application_url="https://x.example/i1")
    assert sorted(titles(api.client.get("/jobs"))) == ["Apprentice Analyst", "Backend Engineer"]
    assert titles(api.client.get("/internships")) == ["Data Intern"]
    body = api.client.get("/jobs").json()
    assert set(body) == {"message", "data", "total", "page", "page_size"}
    assert body["total"] == 2 and body["page"] == 1 and body["page_size"] == 20


def test_versioned_routes_serve_the_same_data(api):
    seed(api)
    assert titles(api.client.get("/api/v1/jobs")) == ["Junior Python Developer"]
    assert titles(api.client.get("/api/v1/internships")) == []


def test_filters_role_skills_remote_location_employer(api):
    seed(api, title="Junior Python Developer", requisition_id="A", application_url="https://x.example/a")
    seed(api, title="QA Trainee", employer="Globex", location="Berlin, Germany", country="Germany",
         remote_mode="onsite", skills=["selenium"], requisition_id="B", application_url="https://x.example/b")
    seed(api, title="Cloud Associate", employer="Initech", location=None, country=None, remote_mode="remote",
         skills=["aws", "python"], requisition_id="C", application_url="https://x.example/c")
    get = lambda **p: sorted(titles(api.client.get("/jobs", params=p)))  # noqa: E731
    assert get(role="python") == ["Junior Python Developer"]
    assert get(role="PYTHON") == ["Junior Python Developer"]
    assert get(skills="python") == ["Cloud Associate", "Junior Python Developer"]
    assert get(skills=["python", "aws"], skills_match="all") == ["Cloud Associate"]
    assert get(skills="python,aws", skills_match="any") == ["Cloud Associate", "Junior Python Developer"]
    assert get(remote_mode="remote") == ["Cloud Associate"]
    assert get(location="berlin") == ["QA Trainee"]
    assert get(location="germany") == ["QA Trainee"]
    assert get(country="india") == ["Junior Python Developer"]
    assert get(employer="glob") == ["QA Trainee"]
    assert get(employer="acme", remote_mode="hybrid", skills="sql") == ["Junior Python Developer"]
    assert get(role="nothing-matches") == []


def test_employer_id_filter_and_wildcards_are_literal(api):
    job_id = seed(api)
    seed(api, title="100% Remote Intern Role", employer="Other", requisition_id="Z",
         application_url="https://x.example/z")
    with api.sessions() as db:
        employer_id = db.get(Job, job_id).employer_id
    assert titles(api.client.get("/jobs", params={"employer_id": employer_id})) == ["Junior Python Developer"]
    assert titles(api.client.get("/jobs", params={"role": "%"})) == ["100% Remote Intern Role"]
    assert titles(api.client.get("/jobs", params={"role": "_"})) == []


def test_posted_date_filters_sorting_and_pagination(api):
    seed(api, title="Newest", requisition_id="1", application_url="https://x.example/1", now=ago(hours=1))
    seed(api, title="Middle", requisition_id="2", application_url="https://x.example/2", now=ago(days=3))
    seed(api, title="Oldest", requisition_id="3", application_url="https://x.example/3", now=ago(days=10))
    assert titles(api.client.get("/jobs")) == ["Newest", "Middle", "Oldest"]
    assert titles(api.client.get("/jobs", params={"sort": "posted_asc"})) == ["Oldest", "Middle", "Newest"]
    assert titles(api.client.get("/jobs", params={"sort": "expiring_soon"})) == ["Oldest", "Middle", "Newest"]
    assert titles(api.client.get("/jobs", params={"sort": "title"})) == ["Middle", "Newest", "Oldest"]
    assert titles(api.client.get("/jobs", params={"posted_within_days": 5})) == ["Newest", "Middle"]
    cutoff = (job_service.utcnow() - timedelta(days=2)).date().isoformat()
    assert titles(api.client.get("/jobs", params={"posted_after": cutoff})) == ["Newest"]
    page2 = api.client.get("/jobs", params={"page": 2, "page_size": 2}).json()
    assert [r["title"] for r in page2["data"]] == ["Oldest"] and page2["total"] == 3
    assert api.client.get("/jobs", params={"page": 9}).json()["data"] == []


def test_validation_errors_use_the_standard_error_envelope(api):
    for params in ({"page": 0}, {"page_size": 101}, {"remote_mode": "moon"}, {"sort": "random"},
                   {"posted_after": "12/01/2026"}, {"posted_within_days": 0}, {"unknown": "1"},
                   {"posted_within_days": 3, "posted_after": "2026-12-01"}, {"job_type": "internship"}):
        response = api.client.get("/jobs", params=params)
        assert response.status_code == 422, params
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert api.client.get("/internships", params={"job_type": "job"}).status_code == 422
    assert api.client.get("/jobs/abc").status_code == 422
    assert api.client.get("/jobs/0").status_code == 422


# ---------- JOB-01 fresher eligibility ----------

def test_senior_only_roles_are_hidden_unless_exception_or_opted_out(api):
    seed(api, title="Graduate Engineer", requisition_id="1", application_url="https://x.example/1",
         experience_min_years=0)
    seed(api, title="Staff Engineer", seniority="senior", requisition_id="2", application_url="https://x.example/2")
    seed(api, title="Senior Backend Developer", requisition_id="3", application_url="https://x.example/3")
    seed(api, title="Platform Engineer", experience_min_years=5, requisition_id="4",
         application_url="https://x.example/4")
    seed(api, title="Senior Mentor Program Lead", fresher_exception=True, seniority="senior",
         requisition_id="5", application_url="https://x.example/5")
    assert sorted(titles(api.client.get("/jobs"))) == ["Graduate Engineer", "Senior Mentor Program Lead"]
    everything = titles(api.client.get("/jobs", params={"fresher_only": "false"}))
    assert len(everything) == 5
    flags = {r["title"]: r["fresher_eligible"]
             for r in api.client.get("/jobs", params={"fresher_only": "false"}).json()["data"]}
    assert flags["Staff Engineer"] is False and flags["Senior Mentor Program Lead"] is True


def test_eligibility_rules_unit():
    rule = job_service.is_fresher_eligible
    assert rule("Software Engineer", "job", None, None, False)
    assert rule("Software Engineer", "job", "entry", 1, False)
    assert not rule("Software Engineer", "job", None, 2, False)
    assert not rule("Sr. Developer", "job", None, None, False)
    assert not rule("Head of Data", "job", None, None, False)
    assert rule("Lead Generation Executive", "job", None, None, False)
    assert rule("Senior Intern Buddy", "internship", None, None, False)
    assert not rule("Intern", "internship", "senior", None, False)
    assert rule("Principal Fellow", "job", "senior", 10, True)


# ---------- JOB-02 14-day visibility and archive ----------

def test_listing_is_active_for_14_days_then_moves_to_archive(api):
    fresh = seed(api, title="Fresh", requisition_id="1", application_url="https://x.example/1", now=ago(days=13, hours=23))
    stale = seed(api, title="Stale", requisition_id="2", application_url="https://x.example/2", now=ago(days=14, minutes=1))
    assert titles(api.client.get("/jobs")) == ["Fresh"]
    assert titles(api.client.get("/jobs/archive")) == ["Stale"]
    assert api.client.get(f"/jobs/{fresh}").status_code == 200
    expired = api.client.get(f"/jobs/{stale}")
    assert expired.status_code == 404 and expired.json()["code"] == "HTTP_404"
    detail = api.client.get(f"/jobs/archive/{stale}").json()["data"]
    assert detail["archive_reason"] == "expired" and detail["status"] == "open"
    assert api.client.get(f"/jobs/archive/{fresh}").status_code == 404
    assert api.client.get(f"/jobs/{fresh}").json()["data"]["archive_reason"] is None


def test_known_closing_date_ends_visibility_earlier_than_14_days(api):
    soon = job_service.utcnow() + timedelta(days=2)
    seed(api, title="Closes Soon", closing_date=soon, requisition_id="1", application_url="https://x.example/1")
    seed(api, title="Closed Yesterday", closing_date=ago(days=1), requisition_id="2",
         application_url="https://x.example/2")
    seed(api, title="Far Closing", closing_date=job_service.utcnow() + timedelta(days=60), requisition_id="3",
         application_url="https://x.example/3")
    active = {r["title"]: r for r in api.client.get("/jobs").json()["data"]}
    assert set(active) == {"Closes Soon", "Far Closing"}
    # the 14-day cap wins over a later closing date
    far = datetime.fromisoformat(active["Far Closing"]["visible_until"].removesuffix("Z"))
    first = datetime.fromisoformat(active["Far Closing"]["first_published_at"].removesuffix("Z"))
    assert far - first == timedelta(days=14)
    assert titles(api.client.get("/jobs/archive")) == ["Closed Yesterday"]


def test_visibility_boundary_is_exclusive(api):
    published = datetime(2026, 12, 1, 9, 0)
    with api.sessions() as db:
        job, _ = job_service.ingest_listing(db, JobCreate(**make_payload()), now=published)
        limit = published + timedelta(days=14)
        before, after = limit - timedelta(seconds=1), limit
        from app.schemas.job import JobListParams
        assert job_service.list_listings(db, "jobs", JobListParams(), now=before)[1] == 1
        assert job_service.list_listings(db, "jobs", JobListParams(), now=after)[1] == 0
        assert job_service.list_listings(db, "jobs", JobListParams(), archive=True, now=after)[1] == 1


def test_closed_listing_leaves_active_results_immediately_and_filters_archive_by_reason(api):
    closed = seed(api, title="Closed By Source", requisition_id="1", application_url="https://x.example/1")
    seed(api, title="Open", requisition_id="2", application_url="https://x.example/2")
    seed(api, title="Expired", requisition_id="3", application_url="https://x.example/3", now=ago(days=20))
    assert api.client.post(f"/admin/jobs/{closed}/close", headers=api.manager).status_code == 200
    assert api.client.post(f"/admin/jobs/{closed}/close", headers=api.manager).status_code == 200  # idempotent
    assert titles(api.client.get("/jobs")) == ["Open"]
    assert sorted(titles(api.client.get("/jobs/archive"))) == ["Closed By Source", "Expired"]
    assert titles(api.client.get("/jobs/archive", params={"reason": "closed"})) == ["Closed By Source"]
    assert titles(api.client.get("/jobs/archive", params={"reason": "expired"})) == ["Expired"]
    assert api.client.get("/jobs/archive", params={"reason": "bogus"}).status_code == 422
    assert api.client.post("/admin/jobs/9999/close", headers=api.manager).status_code == 404


def test_archive_supports_same_filters_and_is_separate_per_kind(api):
    seed(api, title="Old Intern", job_type="internship", requisition_id="1", application_url="https://x.example/1",
         now=ago(days=30), skills=["java"])
    seed(api, title="Old Job", requisition_id="2", application_url="https://x.example/2", now=ago(days=30))
    assert titles(api.client.get("/internships/archive")) == ["Old Intern"]
    assert titles(api.client.get("/internships/archive", params={"skills": "java"})) == ["Old Intern"]
    assert titles(api.client.get("/internships/archive", params={"skills": "go"})) == []
    assert titles(api.client.get("/jobs/archive")) == ["Old Job"]
    assert titles(api.client.get("/internships")) == []


def test_recollecting_never_resets_the_14_day_window(api):
    first = seed(api, requisition_id="R1", now=ago(days=13))
    again = seed(api, requisition_id="R1", compensation="INR 4 LPA")  # hourly re-check, now
    assert first == again
    with api.sessions() as db:
        job = db.get(Job, first)
        assert job.compensation == "INR 4 LPA"
        assert job.visible_until < job_service.utcnow() + timedelta(days=2)
        assert job.last_checked_at > job.first_published_at + timedelta(days=12)


# ---------- JOB-02 deduplication ----------

def test_dedupe_by_requisition_canonical_url_and_title_location(api):
    base = seed(api)
    assert seed(api) == base  # requisition id
    assert seed(api, requisition_id=None, application_url="https://careers.acme.example/jobs/101?utm_source=x#top") == base
    other = seed(api, requisition_id=None, application_url="https://aggregator.example/x1",
                 title="junior python developer", employer="ACME corp.", location="bengaluru india")
    assert other == base  # employer-normalized + title + location
    different_city = seed(api, requisition_id=None, application_url="https://aggregator.example/x2",
                          location="Pune, India")
    assert different_city != base
    with api.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 2
        assert db.scalar(select(func.count()).select_from(Employer)) == 1


def test_repost_after_expiry_with_same_title_creates_a_new_listing(api):
    old = seed(api, requisition_id=None, application_url="https://a.example/1", now=ago(days=40))
    new = seed(api, requisition_id=None, application_url="https://a.example/2")
    assert old != new
    assert titles(api.client.get("/jobs")) == ["Junior Python Developer"]


def test_omitted_values_do_not_erase_known_data_but_skills_replace(api):
    job_id = seed(api, compensation="INR 5 LPA", skills=["python", "sql"])
    seed(api, compensation=None, skills=["go"])
    data = api.client.get(f"/jobs/{job_id}").json()["data"]
    assert data["compensation"] == "INR 5 LPA" and data["skills"] == ["go"]
    seed(api, skills=["go", "python"])  # same skill re-added while others removed
    assert api.client.get(f"/jobs/{job_id}").json()["data"]["skills"] == ["go", "python"]


# ---------- detail view, unknown-data state ----------

def test_detail_shape_source_and_unknown_fields(api):
    job_id = seed(api, location=None, country=None, remote_mode=None, skills=[], requisition_id="U",
                  application_url="https://x.example/u")
    response = api.client.get(f"/jobs/{job_id}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["employer"]["name"] == "Acme Corp" and data["source"] == "careers-acme"
    assert data["application_url"] == "https://x.example/u"
    assert data["compensation"] is None and data["location"] is None
    assert {"location", "country", "remote_mode", "compensation", "skills", "experience",
            "closing_date", "posted_at"} <= set(data["unknown_fields"])
    assert data["first_published_at"].endswith("Z") and data["visible_until"].endswith("Z")
    assert api.client.get(f"/internships/{job_id}").status_code == 404  # wrong collection
    assert api.client.get("/jobs/424242").status_code == 404


# ---------- ingestion endpoint: auth and validation ----------

def test_ingestion_requires_source_manager_and_audits(api):
    payload = make_payload()
    assert api.client.post("/admin/jobs", json=payload).status_code == 401
    assert api.client.post("/admin/jobs", json=payload, headers=api.member).status_code == 403
    created = api.client.post("/admin/jobs", json=payload, headers=api.manager)
    assert created.status_code == 201 and created.json()["message"] == "Listing created successfully"
    updated = api.client.post("/admin/jobs", json=payload, headers=api.manager)
    assert updated.status_code == 200 and updated.json()["data"]["id"] == created.json()["data"]["id"]
    assert api.client.post("/admin/jobs/1/close", headers=api.member).status_code == 403
    with api.sessions() as db:
        actions = db.scalars(select(AuditLog.action).order_by(AuditLog.created_at)).all()
        assert sorted(actions) == ["job_ingested", "job_ingested"]
        assert db.scalar(select(func.count()).select_from(Job)) == 1


@pytest.mark.parametrize("change", [
    {"title": ""}, {"employer": " "}, {"job_type": "gig"}, {"application_url": "javascript:alert(1)"},
    {"application_url": "not a url"}, {"remote_mode": "everywhere"}, {"experience_min_years": -1},
    {"experience_min_years": 3, "experience_max_years": 1}, {"unexpected": 1}, {"skills": ["x" * 51]},
    {"job_type": "internship", "seniority": "senior"},
    {"posted_at": "2026-12-05T00:00:00Z", "closing_date": "2026-12-01T00:00:00Z"},
])
def test_ingestion_rejects_invalid_payloads(api, change):
    response = api.client.post("/admin/jobs", json={**make_payload(), **change}, headers=api.manager)
    assert response.status_code == 422 and response.json()["code"] == "VALIDATION_ERROR"


def test_ingestion_normalizes_skills_and_offset_datetimes(api):
    response = api.client.post("/admin/jobs", headers=api.manager, json=make_payload(
        skills=[" Python ", "python", "SQL, Node.js"], posted_at="2026-12-01T10:00:00+05:30"))
    data = response.json()["data"]
    assert data["skills"] == ["node.js", "python", "sql"]
    assert data["posted_at"] == "2026-12-01T04:30:00Z"
    assert len(data["unknown_fields"]) == len(set(data["unknown_fields"]))


def test_new_ingested_listing_is_active_then_expires_via_api_clock(api):
    created = api.client.post("/admin/jobs", json=make_payload(), headers=api.manager).json()["data"]
    assert titles(api.client.get("/jobs")) == ["Junior Python Developer"]
    with api.sessions() as db:
        db.get(Job, created["id"]).visible_until = ago(seconds=1)  # simulate the passage of 14 days
        db.commit()
    assert titles(api.client.get("/jobs")) == []
    assert titles(api.client.get("/jobs/archive")) == ["Junior Python Developer"]
