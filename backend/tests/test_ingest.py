from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.ingest_run import IngestRun
from app.models.job import Employer, Job
from app.services.job_ingestion import canonicalize_url, run_job_ingestion
from workers.ingest_jobs import execute_once


def _make_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionTesting()


def test_canonicalize_url_strips_tracking_params_and_trailing_slashes():
    cleaned = canonicalize_url(
        "https://Jobs.Example.org/roles/backend-dev/?utm_source=linkedin&ref=123&gh_jid=45/"
    )
    assert cleaned == "https://jobs.example.org/roles/backend-dev"


def test_run_job_ingestion_creates_employer_job_and_ingest_run():
    db = _make_session()
    try:
        records = [
            {
                "external_id": "ext-101",
                "source": "greenhouse",
                "title": "Backend Engineer Intern",
                "employer_name": "Acme Labs",
                "job_type": "internship",
                "seniority": "entry",
                "country": "India",
                "city": "Pune",
                "location_text": "Pune, India",
                "remote_mode": "hybrid",
                "skills": ["Python", "FastAPI"],
                "apply_url": "https://boards.greenhouse.io/acme/jobs/101?utm_source=twitter",
            }
        ]
        summary = run_job_ingestion(records, db=db, source="greenhouse")
        assert summary["status"] == "success"
        assert summary["items_seen"] == 1
        assert summary["items_new"] == 1
        assert summary["items_updated"] == 0
        assert summary["items_failed"] == 0

        assert db.query(Employer).count() == 1
        assert db.query(Job).count() == 1
        assert db.query(IngestRun).count() == 1

        job = db.query(Job).first()
        assert job is not None
        assert job.title == "Backend Engineer Intern"
        assert job.job_type == "internship"
        assert job.apply_url == "https://boards.greenhouse.io/acme/jobs/101"

        summary2 = run_job_ingestion(
            [
                {
                    "external_id": "ext-101",
                    "source": "greenhouse",
                    "title": "Backend Engineer Intern (Updated)",
                    "employer_name": "Acme Labs",
                    "job_type": "internship",
                    "apply_url": "https://boards.greenhouse.io/acme/jobs/101",
                }
            ],
            db=db,
            source="greenhouse",
        )
        assert summary2["items_new"] == 0
        assert summary2["items_updated"] == 1
        assert db.query(Job).count() == 1
        assert db.query(Employer).count() == 1
    finally:
        db.close()


def test_worker_execute_once_returns_zero_on_valid_records():
    db = _make_session()
    try:
        exit_code = execute_once(
            db=db,
            records=[
                {
                    "external_id": "ext-202",
                    "source": "lever",
                    "title": "Software Engineer",
                    "employer_name": "Nova Systems",
                    "job_type": "job",
                    "apply_url": "https://jobs.lever.co/nova/202",
                }
            ],
        )
        assert exit_code == 0
        assert db.query(Job).count() == 1
    finally:
        db.close()
