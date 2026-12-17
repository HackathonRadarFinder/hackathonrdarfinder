"""INT-05 analytics summary: counts, freshness, and honest 'unavailable' states."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.services import analytics_service


def naive_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture(autouse=True)
def fresh_schema_cache():
    analytics_service.clear_schema_cache()
    yield
    analytics_service.clear_schema_cache()


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


@pytest.fixture
def legacy(session):
    """A database from before the v4.1 migration: jobs, ingest_runs and hackathons.category do not exist yet."""
    for table in ("jobs", "ingest_runs"):
        session.execute(text(f"DROP TABLE {table}"))
    for index in ("ix_hackathons_category", "ix_hackathons_category_start_date"):
        session.execute(text(f"DROP INDEX {index}"))
    session.execute(text("ALTER TABLE hackathons DROP COLUMN category"))
    session.commit()


@pytest.fixture
def client(session):
    app.dependency_overrides[get_db] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def add_college(db, n):
    db.add(Institution(identifier=f"AISHE-{n}", name=f"College {n}", state="Rajasthan",
                       category="College", provenance={}, last_verified_at=naive_now()))


def test_empty_database_reports_zeros_and_unavailable_not_guesses(client, legacy):
    body = client.get("/analytics/summary").json()
    assert body["hackathons_total"] == 0
    assert body["indexed_colleges"] == 0
    assert body["active_jobs_14d"]["value"] is None
    assert body["active_jobs_14d"]["status"] == "unavailable"
    assert body["hackathons_by_category"] is None
    assert body["hackathons_by_category_status"] == "unavailable_until_category_migration"
    assert body["freshness"]["status"] == "no_collection_data"
    assert body["freshness"]["latest_hackathon_collected_at"] is None


def test_counts_upcoming_colleges_and_freshness(client, session):
    now = naive_now()
    session.add_all([
        Hackathon(title="Upcoming", start_date=now + timedelta(days=10), scraped_at=now - timedelta(hours=2)),
        Hackathon(title="Past recent", start_date=now - timedelta(days=5), scraped_at=now - timedelta(days=3)),
        Hackathon(title="Past old", start_date=now - timedelta(days=400), scraped_at=now - timedelta(days=60)),
    ])
    for n in range(4):
        add_college(session, n)
    session.commit()
    body = client.get("/analytics/summary").json()
    assert body["hackathons_total"] == 3
    assert body["hackathons_upcoming"] == 1
    assert body["indexed_colleges"] == 4
    assert body["freshness"]["hackathons_collected_last_24h"] == 1
    assert body["freshness"]["hackathons_collected_last_7d"] == 2
    assert body["freshness"]["status"] == "available"


def test_jobs_table_without_timestamp_column_stays_unavailable(client, session, legacy):
    session.execute(text("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT)"))
    session.commit()
    jobs = client.get("/analytics/summary").json()["active_jobs_14d"]
    assert jobs["value"] is None and jobs["status"] == "unavailable"


def test_jobs_use_14_day_window_and_closing_date(client, session, legacy):
    now = naive_now()
    session.execute(text("CREATE TABLE jobs (id INTEGER PRIMARY KEY, first_published_at DATETIME, closes_at DATETIME)"))
    rows = [
        (now - timedelta(days=1), None),                       # active
        (now - timedelta(days=13), now + timedelta(days=5)),   # active
        (now - timedelta(days=15), None),                      # older than 14 days
        (now - timedelta(days=2), now - timedelta(days=1)),    # already closed
    ]
    for published, closes in rows:
        session.execute(text("INSERT INTO jobs (first_published_at, closes_at) VALUES (:p, :c)"),
                        {"p": published, "c": closes})
    session.commit()
    jobs = client.get("/analytics/summary").json()["active_jobs_14d"]
    assert jobs == {"value": 2, "status": "available", "reason": None}


def test_category_breakdown_when_column_exists(client, session, legacy):
    session.execute(text("ALTER TABLE hackathons ADD COLUMN category VARCHAR(50)"))
    for title, category in [("a", "college"), ("b", "college"), ("c", "startup"), ("d", None)]:
        session.execute(text("INSERT INTO hackathons (title, category) VALUES (:t, :c)"),
                        {"t": title, "c": category})
    session.commit()
    body = client.get("/analytics/summary").json()
    assert body["hackathons_by_category_status"] == "available"
    assert body["hackathons_by_category"] == {"college": 2, "startup": 1, "unknown": 1}


def test_category_counts_only_live_hackathons(client, session, legacy):
    now = naive_now()
    session.execute(text("ALTER TABLE hackathons ADD COLUMN category VARCHAR(50)"))
    for title, category, end in [("live", "college", now + timedelta(days=3)),
                                 ("no end date", "college", None),
                                 ("ended", "college", now - timedelta(days=3))]:
        session.execute(text("INSERT INTO hackathons (title, category, end_date) VALUES (:t, :c, :e)"),
                        {"t": title, "c": category, "e": end})
    session.commit()
    body = client.get("/analytics").json()
    assert body["hackathons_total"] == 3
    assert body["hackathons_live"] == 2
    assert body["hackathons_by_category"] == {"college": 2}


def test_ingest_runs_freshness_uses_only_successful_runs(client, session, legacy):
    session.execute(text("CREATE TABLE ingest_runs (id INTEGER PRIMARY KEY, area TEXT, status TEXT, finished_at DATETIME)"))
    rows = [("hackathons", "success", "2026-11-01 10:00:00"), ("hackathons", "success", "2026-11-02 10:00:00"),
            ("hackathons", "failed", "2026-11-03 10:00:00"), ("jobs", "failed", "2026-11-03 11:00:00")]
    for area, status, finished in rows:
        session.execute(text("INSERT INTO ingest_runs (area, status, finished_at) VALUES (:a, :s, :f)"),
                        {"a": area, "s": status, "f": finished})
    session.commit()
    fresh = client.get("/analytics").json()["freshness"]
    assert fresh["ingest_runs_status"] == "available"
    assert list(fresh["last_successful_ingest_by_area"]) == ["hackathons"]
    assert fresh["last_successful_ingest_by_area"]["hackathons"].startswith("2026-11-02T10:00:00")


def test_no_ingest_runs_table_is_reported_unavailable(client, legacy):
    fresh = client.get("/analytics").json()["freshness"]
    assert fresh["last_successful_ingest_by_area"] is None
    assert fresh["ingest_runs_status"] == "unavailable_until_ingest_runs_migration"


def test_with_the_v41_tables_an_empty_database_reports_real_zeros(client):
    body = client.get("/analytics/summary").json()
    assert body["active_jobs_14d"] == {"value": 0, "status": "available", "reason": None}
    assert body["hackathons_by_category_status"] == "available"


def test_real_v41_tables_feed_the_summary(client, session):
    from app.models import Employer, IngestRun, Job
    now = naive_now()
    employer = Employer(name="Acme", normalized_name="acme")
    session.add(employer)
    session.flush()

    def job(external_id, published, closes=None):
        return Job(employer_id=employer.id, title="Graduate Engineer", job_type="job", apply_url="https://example.test/apply",
                   source="example", external_id=external_id, first_published_at=published, closes_at=closes)
    session.add_all([job("1", now - timedelta(days=1)), job("2", now - timedelta(days=13), now + timedelta(days=5)),
                     job("3", now - timedelta(days=15)), job("4", now - timedelta(days=2), now - timedelta(days=1))])
    session.add_all([
        IngestRun(area="hackathons", status="success", started_at=datetime(2026, 11, 2, 9), finished_at=datetime(2026, 11, 2, 10)),
        IngestRun(area="hackathons", status="failed", started_at=datetime(2026, 11, 3, 9), finished_at=datetime(2026, 11, 3, 10)),
        IngestRun(area="jobs", status="failed", started_at=datetime(2026, 11, 3, 10), finished_at=datetime(2026, 11, 3, 11))])
    session.add_all([Hackathon(title="a", category="college"), Hackathon(title="b", category="college"), Hackathon(title="c")])
    session.commit()
    body = client.get("/analytics").json()
    assert body["active_jobs_14d"] == {"value": 2, "status": "available", "reason": None}
    assert body["hackathons_by_category"] == {"college": 2, "unknown": 1}
    fresh = body["freshness"]
    assert fresh["ingest_runs_status"] == "available"
    assert list(fresh["last_successful_ingest_by_area"]) == ["hackathons"]


def test_schema_reflection_is_cached_across_requests(client, monkeypatch):
    calls = []
    real_inspect = analytics_service.inspect
    monkeypatch.setattr(analytics_service, "inspect", lambda bind: calls.append(1) or real_inspect(bind))
    client.get("/analytics")
    first_request_calls = len(calls)
    assert 1 <= first_request_calls <= 3  # hackathons, jobs, ingest_runs: once each
    for _ in range(5):
        assert client.get("/analytics").status_code == 200
    assert len(calls) == first_request_calls  # no reflection on later requests


def test_missing_table_is_rechecked_after_short_ttl(client, session, legacy, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(analytics_service.time, "monotonic", lambda: clock[0])
    assert client.get("/analytics").json()["active_jobs_14d"]["status"] == "unavailable"
    session.execute(text("CREATE TABLE jobs (id INTEGER PRIMARY KEY, first_published_at DATETIME)"))
    session.commit()
    assert client.get("/analytics").json()["active_jobs_14d"]["status"] == "unavailable"  # still cached
    clock[0] += analytics_service.MISSING_TABLE_TTL_SECONDS + 1
    assert client.get("/analytics").json()["active_jobs_14d"]["status"] == "available"


def test_steady_state_request_uses_few_sql_statements(client, session):
    from sqlalchemy import event
    client.get("/analytics")  # warm the schema cache
    statements = []
    engine = session.get_bind()
    listener = lambda conn, cur, statement, params, ctx, many: statements.append(statement)
    event.listen(engine, "before_cursor_execute", listener)
    try:
        client.get("/analytics")
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    # 1 hackathon aggregate + live + category + colleges + jobs + ingest_runs
    assert len(statements) <= 8, statements
