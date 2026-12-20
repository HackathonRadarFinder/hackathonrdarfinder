"""Tests for public listing issue reports."""

from datetime import datetime

import pytest
from uuid import uuid4

from app.models.discovery import DiscoveryRun
from app.models.issue_report_source import IssueReportSource
from app.models.issue_report import IssueReport
from workers.discovery import update_issue_report_tracking

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.core.database import Base, get_db
from app.main import app

from app.models.hackathon import Hackathon
from app.models.issue_report import IssueReport
from app.models.core import User, Role, Source
from app.models.discovery import DiscoverySource, DiscoveryEvent
from app.core.security import create_access_token


@pytest.fixture
def db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'issue_reports.db'}"
    )

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session

    engine.dispose()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def hackathon(db):
    event = Hackathon(title="Test Hackathon")
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def test_submit_issue_report_success(client, hackathon):
    response = client.post(
        "/api/v1/issue-reports/",
        json={
            "listing_type": "hackathon",
            "listing_id": hackathon.id,
            "issue_type": "incorrect_information",
            "description": "The event date is incorrect.",
        },
    )

    assert response.status_code == 201

    data = response.json()["data"]

    assert data["listing_type"] == "hackathon"
    assert data["listing_id"] == hackathon.id
    assert data["issue_type"] == "incorrect_information"
    assert data["status"] == "pending"


def test_submit_issue_report_invalid_listing(client):
    response = client.post(
        "/api/v1/issue-reports/",
        json={
            "listing_type": "hackathon",
            "listing_id": 99999,
            "issue_type": "broken_link",
        },
    )

    assert response.status_code == 404


def test_submit_issue_report_invalid_type(client, hackathon):
    response = client.post(
        "/api/v1/issue-reports/",
        json={
            "listing_type": "hackathon",
            "listing_id": hackathon.id,
            "issue_type": "invalid_type",
        },
    )

    assert response.status_code == 422


def test_admin_can_view_issue_reports(client, db, hackathon):
    user = User(
        name="Test Administrator",
        email="issue-admin@example.com",
        password_hash="test",
    )

    user.roles.append(Role(name="administrator"))

    db.add(user)
    db.commit()

    headers = {
        "Authorization": "Bearer "
        + create_access_token(
            subject=str(user.id),
            role="administrator",
        )
    }

    client.post(
        "/api/v1/issue-reports/",
        json={
            "listing_type": "hackathon",
            "listing_id": hackathon.id,
            "issue_type": "broken_link",
        },
    )

    response = client.get(
        "/api/v1/issue-reports/",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()["data"]) == 1


def test_issue_report_list_requires_admin(client):
    response = client.get("/api/v1/issue-reports/")

    assert response.status_code == 401


def test_submit_issue_report_schedules_enabled_source(
    client, db, hackathon
):
    source = Source(
        name="Approved test source",
        url="https://example.test",
    )

    db.add(source)
    db.flush()

    future_date = datetime(2099, 1, 1)

    discovery_source = DiscoverySource(
        source_id=source.id,
        key="issue-report-test",
        config={},
        enabled=True,
        interval_seconds=21600,
        next_run_at=future_date,
    )

    discovery_event = DiscoveryEvent(
        source_id=source.id,
        canonical_url="https://example.test/hackathon",
        hackathon_id=hackathon.id,
        last_observed_at=datetime(2026, 12, 1),
    )

    db.add_all([discovery_source, discovery_event])
    db.commit()

    response = client.post(
        "/api/v1/issue-reports/",
        json={
            "listing_type": "hackathon",
            "listing_id": hackathon.id,
            "issue_type": "incorrect_information",
            "description": "Please verify the event details.",
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["status"] == "queued"

    db.refresh(discovery_source)

    assert discovery_source.next_run_at < future_date
def test_worker_updates_issue_report_tracking(db, hackathon):
    source = Source(
        name="Worker test source",
        url="https://example.test",
    )

    db.add(source)
    db.flush()

    discovery_source = DiscoverySource(
        source_id=source.id,
        key="worker-test-source",
        config={},
        enabled=True,
        interval_seconds=21600,
        next_run_at=datetime(2099, 1, 1),
    )

    issue = IssueReport(
        listing_type="hackathon",
        listing_id=hackathon.id,
        issue_type="incorrect_information",
        description="Verify event information.",
        status="queued",
    )

    db.add_all([discovery_source, issue])
    db.flush()

    run_id = uuid4()

    discovery_run = DiscoveryRun(
        id=run_id,
        source_id=source.id,
        started_at=datetime(2026, 12, 8),
        status="success",
        metrics={},
    )

    tracking = IssueReportSource(
        issue_report_id=issue.id,
        source_id=source.id,
        status="pending",
    )

    db.add_all([discovery_run, tracking])
    db.commit()

    update_issue_report_tracking(
        db,
        {
            "worker-test-source": {
                "status": "success",
                "run_id": str(run_id),
            }
        },
    )

    db.refresh(issue)
    db.refresh(tracking)

    assert tracking.status == "success"
    assert tracking.discovery_run_id == run_id
    assert issue.status == "re_evaluated"
    assert issue.processing_attempts == 1
    assert issue.processed_at is not None