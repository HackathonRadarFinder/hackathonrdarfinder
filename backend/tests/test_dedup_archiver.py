"""FastAPI/SQLAlchemy service tests for DAT-03 deduplication, change history & lifecycle archiver."""
from datetime import datetime, timedelta
from pathlib import Path
import sys

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.database import Base  # noqa: E402
from app.models.core import EventVersion, User  # noqa: E402
from app.models.hackathon import Hackathon  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.services.duplicate_review import merge_reviewed, review_token  # noqa: E402
from app.services.event_service import (  # noqa: E402
    archive_ended_events,
    get_event_history,
    ingest_event,
    ingest_events,
)


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enforce_fk(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _base_event(**overrides):
    data = {
        "title": "National AI Hackathon 2026",
        "organization": "Tech Builders",
        "start_date": datetime(2026, 12, 15, 9, 0),
        "end_date": datetime(2026, 12, 16, 18, 0),
        "location": "Bengaluru",
        "mode": "hybrid",
        "prize": "50000",
        "description": "Build open AI tools.",
        "url": "https://unstop.com/hackathons/national-ai-2026",
        "registration_url": "https://unstop.com/hackathons/national-ai-2026/register",
        "source": "Unstop",
        "source_id": "unstop-1001",
        "scraped_at": datetime(2026, 12, 1, 10, 0),
    }
    data.update(overrides)
    return data


def test_idempotent_reingestion_and_last_seen_update(db):
    t1 = datetime(2026, 12, 1, 10, 0)
    t2 = datetime(2026, 12, 2, 12, 0)

    first = ingest_events(db, [_base_event(scraped_at=t1)], auto_archive=False, now=t1)
    assert first["inserted"] == 1
    assert first["updated"] == 0
    assert first["unchanged"] == 0
    assert len(first["events"]) == 1
    assert first["outcomes"][0]["action"] == "inserted"
    event_id = first["events"][0].id

    second = ingest_events(
        db,
        [
            _base_event(
                url="https://www.unstop.com/hackathons/national-ai-2026/?utm_source=cron",
                scraped_at=t2,
            )
        ],
        auto_archive=False,
        now=t2,
    )
    assert second["inserted"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] == 1
    assert second["outcomes"][0]["action"] == "unchanged"
    assert db.scalar(select(func.count()).select_from(Hackathon)) == 1
    assert db.scalar(select(func.count()).select_from(EventVersion)) == 1

    history = get_event_history(db, event_id)
    assert history["first_seen"] == t1.isoformat()
    assert history["last_seen"] == t2.isoformat()
    assert history["lifecycle_state"] == "active"
    assert len(history["versions"]) == 1
    assert history["versions"][0]["action"] == "created"
    assert history["versions"][0]["lifecycle_state"] == "active"
    assert second["events"][0].lifecycle_state == "active"
    assert second["events"][0].first_seen == t1.isoformat()
    assert second["events"][0].last_seen == t2.isoformat()
    assert second["events"][0].source_id == "unstop-1001"


def test_first_seen_last_seen_and_event_version_diffs(db):
    t1 = datetime(2026, 12, 1, 9, 0)
    t2 = datetime(2026, 12, 2, 15, 30)

    res1 = ingest_event(db, _base_event(scraped_at=t1), now=t1)
    event_id = res1["event"].id

    res2 = ingest_event(
        db,
        _base_event(
            prize="100000",
            description="Updated prize pool and mentorship.",
            scraped_at=t2,
        ),
        now=t2,
    )
    assert res2["action"] == "updated"
    assert set(res2["changed_fields"]) == {"prize", "description"}
    assert res2["diff"]["prize"] == {"before": "50000", "after": "100000"}
    assert res2["diff"]["description"] == {
        "before": "Build open AI tools.",
        "after": "Updated prize pool and mentorship.",
    }

    row = db.get(Hackathon, event_id)
    assert row.prize == "100000"
    assert row.description == "Updated prize pool and mentorship."

    history = get_event_history(db, event_id)
    assert history["first_seen"] == t1.isoformat()
    assert history["last_seen"] == t2.isoformat()
    assert history["lifecycle_state"] == "active"
    assert [v["action"] for v in history["versions"]] == ["created", "updated"]
    assert history["versions"][1]["diff"]["prize"] == {"before": "50000", "after": "100000"}


def test_multi_key_matching_url_source_id_trailing_id_fuzzy_and_merged_alias(db):
    now = datetime(2026, 12, 1, 10, 0)

    # 1. Seed initial event
    base = ingest_event(
        db,
        _base_event(
            title="AI Innovation Challenge",
            url="https://unstop.com/hackathons/ai-innovation-challenge-1752595",
            registration_url="https://apply.example.org/ai-2026",
            source="Unstop",
            source_id="u-1752595",
            location="Bangalore",
            scraped_at=now,
        ),
        now=now,
    )
    event_id = base["event"].id

    # 2. Match by normalized registration_url with a different source & page URL
    by_reg = ingest_event(
        db,
        _base_event(
            title="AI Innovation Challenge",
            url="https://devfolio.co/ai-innovation-2026",
            registration_url="https://www.apply.example.org/ai-2026/?utm_source=devfolio",
            source="Devfolio",
            source_id="df-88",
            scraped_at=now + timedelta(hours=1),
        ),
        now=now + timedelta(hours=1),
    )
    assert by_reg["event"].id == event_id

    # 3. Match by (source, source_id) when URL host does not conflict
    by_sid = ingest_event(
        db,
        _base_event(
            title="AI Innovation Challenge",
            url="https://unstop.com/hackathons/ai-innovation-renamed",
            registration_url="https://unstop.com/hackathons/ai-innovation-renamed/reg",
            source="Unstop",
            source_id="u-1752595",
            scraped_at=now + timedelta(hours=2),
        ),
        now=now + timedelta(hours=2),
    )
    assert by_sid["event"].id == event_id

    # 4. Match by trailing numeric ID on same host
    by_trailing = ingest_event(
        db,
        _base_event(
            title="AI Innovation Challenge 2026",
            url="https://unstop.com/competitions/ai-innovation-1752595",
            registration_url=None,
            source="UnstopMirror",
            source_id="um-1",
            scraped_at=now + timedelta(hours=3),
        ),
        now=now + timedelta(hours=3),
    )
    assert by_trailing["event"].id == event_id

    # 5. Match by Level 2 fuzzy title + organizer + start date + location alias
    by_fuzzy = ingest_event(
        db,
        _base_event(
            title="AI Innovation Challenge",
            url="https://mlh.io/events/ai-innovation",
            registration_url="https://mlh.io/events/ai-innovation/apply",
            location="Bengaluru",
            start_date=datetime(2026, 12, 16, 9, 0),
            end_date=datetime(2026, 12, 17, 18, 0),
            source="MLH",
            source_id="mlh-42",
            scraped_at=now + timedelta(hours=4),
        ),
        now=now + timedelta(hours=4),
    )
    assert by_fuzzy["event"].id == event_id

    history = get_event_history(db, event_id)
    assert "unstop:u-1752595" in history["source_ids"]
    assert "devfolio:df-88" in history["source_ids"]
    assert "mlh:mlh-42" in history["source_ids"]
    assert db.scalar(select(func.count()).select_from(Hackathon)) == 1

    # 6. Reviewed merged_alias_id resolution
    org = Organization(name="Alias Org")
    reviewer = User(name="Admin", email="admin@example.test", password_hash="unused")
    db.add_all([org, reviewer])
    db.flush()
    keep = Hackathon(
        title="Campus Builder Hack 2026",
        organization_id=org.id,
        start_date=datetime(2026, 12, 20),
        location="Online",
        source="alpha",
        url="https://alpha.test/campus-builder",
    )
    dup = Hackathon(
        title="2026 Campus Builder Hack",
        organization_id=org.id,
        start_date=datetime(2026, 12, 20),
        location="Virtual",
        source="beta",
        url="https://beta.test/campus-builder",
    )
    db.add_all([keep, dup])
    db.commit()
    merge_reviewed(db, keep.id, dup.id, review_token(keep, dup), reviewer.id, "Verified duplicate")
    db.commit()

    via_alias = ingest_event(
        db,
        {
            "title": "2026 Campus Builder Hack",
            "organization": "Alias Org",
            "start_date": datetime(2026, 12, 20),
            "location": "Online",
            "source": "beta",
            "source_id": "beta-alias-1",
            "url": "https://beta.test/campus-builder?utm_source=retry",
            "scraped_at": now + timedelta(hours=5),
        },
        now=now + timedelta(hours=5),
    )
    assert via_alias["event"].id == keep.id


def test_annual_versioned_and_seasonal_editions_stay_separate(db):
    now = datetime(2026, 12, 1, 10, 0)
    editions = [
        _base_event(
            title="HackFest 2026",
            url="https://example.test/hackfest",
            registration_url="https://example.test/hackfest/apply",
            source="Unstop",
            source_id="hf-shared",
            start_date=datetime(2026, 12, 15),
            end_date=datetime(2026, 12, 16),
            scraped_at=now,
        ),
        _base_event(
            title="HackFest 2027",
            url="https://example.test/hackfest",
            registration_url="https://example.test/hackfest/apply",
            source="Unstop",
            source_id="hf-shared",
            start_date=datetime(2027, 12, 15),
            end_date=datetime(2027, 12, 16),
            scraped_at=now,
        ),
        _base_event(
            title="CodeSprint 2.0",
            url="https://example.test/codesprint",
            registration_url="https://example.test/codesprint/apply",
            source="Devfolio",
            source_id="cs-shared",
            start_date=datetime(2026, 12, 20),
            end_date=datetime(2026, 12, 21),
            scraped_at=now,
        ),
        _base_event(
            title="CodeSprint 3.0",
            url="https://example.test/codesprint",
            registration_url="https://example.test/codesprint/apply",
            source="Devfolio",
            source_id="cs-shared",
            start_date=datetime(2026, 12, 20),
            end_date=datetime(2026, 12, 21),
            scraped_at=now,
        ),
        _base_event(
            title="Campus Hack Spring",
            url="https://example.test/campus",
            registration_url="https://example.test/campus/apply",
            source="MLH",
            source_id="ch-shared",
            start_date=datetime(2026, 12, 22),
            end_date=datetime(2026, 12, 23),
            scraped_at=now,
        ),
        _base_event(
            title="Campus Hack Fall",
            url="https://example.test/campus",
            registration_url="https://example.test/campus/apply",
            source="MLH",
            source_id="ch-shared",
            start_date=datetime(2026, 12, 22),
            end_date=datetime(2026, 12, 23),
            scraped_at=now,
        ),
    ]
    res = ingest_events(db, editions, auto_archive=False, now=now)
    assert res["inserted"] == 6
    assert res["updated"] == 0
    assert db.scalar(select(func.count()).select_from(Hackathon)) == 6


def test_lifecycle_archiver_transitions_ended_and_cancelled_events(db):
    t0 = datetime(2026, 12, 1, 10, 0)
    t_after = datetime(2026, 12, 20, 0, 0)

    # Already ended at ingestion time -> v1 immediately archived
    already_ended = _base_event(
        title="Past Hackathon",
        url="https://example.test/past",
        registration_url="https://example.test/past/apply",
        source_id="past-1",
        start_date=datetime(2026, 11, 10),
        end_date=datetime(2026, 11, 12),
        scraped_at=t0,
    )
    # Active event with end_date in future relative to t0
    upcoming_with_end = _base_event(
        title="Mid-December Hack",
        url="https://example.test/mid-dec",
        registration_url="https://example.test/mid-dec/apply",
        source_id="mid-1",
        start_date=datetime(2026, 12, 15),
        end_date=datetime(2026, 12, 16),
        scraped_at=t0,
    )
    # Active event without end_date (falls back to start_date)
    start_only = _base_event(
        title="Single Day Hack",
        url="https://example.test/single-day",
        registration_url="https://example.test/single-day/apply",
        source_id="single-1",
        start_date=datetime(2026, 12, 18),
        end_date=None,
        scraped_at=t0,
    )
    # Future active event that gets cancelled later
    cancelled_later = _base_event(
        title="Future Cancelled Hack",
        url="https://example.test/cancelled",
        registration_url="https://example.test/cancelled/apply",
        source_id="cancel-1",
        start_date=datetime(2027, 2, 10),
        end_date=datetime(2027, 2, 12),
        scraped_at=t0,
    )
    # Still active in 2027
    still_active = _base_event(
        title="Future Active Hack",
        url="https://example.test/future",
        registration_url="https://example.test/future/apply",
        source_id="future-1",
        start_date=datetime(2027, 3, 10),
        end_date=datetime(2027, 3, 12),
        scraped_at=t0,
    )

    batch = ingest_events(
        db,
        [already_ended, upcoming_with_end, start_only, cancelled_later, still_active],
        auto_archive=False,
        now=t0,
    )
    assert batch["inserted"] == 5
    by_title = {e.title: e.id for e in batch["events"]}

    assert get_event_history(db, by_title["Past Hackathon"])["lifecycle_state"] == "archived"
    assert get_event_history(db, by_title["Mid-December Hack"])["lifecycle_state"] == "active"

    # Update cancelled_later status to cancelled, and trigger auto_archive=True at t_after
    auto_res = ingest_events(
        db,
        [{**cancelled_later, "status": "cancelled", "scraped_at": t_after}],
        auto_archive=True,
        now=t_after,
    )
    assert auto_res["updated"] == 1

    # Verify mid-dec, single-day, and cancelled_later were archived automatically
    for title in ("Mid-December Hack", "Single Day Hack", "Future Cancelled Hack"):
        hist = get_event_history(db, by_title[title])
        assert hist["lifecycle_state"] == "archived"
        assert hist["versions"][-1]["action"] == "archived"
        assert hist["versions"][-1]["lifecycle_state"] == "archived"
        assert hist["versions"][-1]["diff"]["lifecycle_state"] == {
            "before": "active",
            "after": "archived",
        }

    assert get_event_history(db, by_title["Future Active Hack"])["lifecycle_state"] == "active"

    # Calling archive_ended_events again is idempotent
    repeat = archive_ended_events(db, now=t_after)
    assert repeat["archived"] == 0
    assert repeat["archived_ids"] == []
    assert repeat["already_archived"] == 4


def test_stale_observation_protection_ignores_older_scraped_at(db):
    t_newer = datetime(2026, 12, 5, 12, 0)
    t_older = datetime(2026, 12, 1, 8, 0)

    res1 = ingest_event(
        db,
        _base_event(
            title="Fresh Hackathon",
            prize="200000",
            description="Latest verified details",
            scraped_at=t_newer,
        ),
        now=t_newer,
    )
    event_id = res1["event"].id

    stale = ingest_event(
        db,
        _base_event(
            title="Outdated Hackathon Title",
            prize="1000",
            description="Stale cache data",
            scraped_at=t_older,
        ),
    )
    assert stale["action"] == "unchanged"
    assert stale["reason"] == "stale_observation"

    row = db.get(Hackathon, event_id)
    assert row.title == "Fresh Hackathon"
    assert row.prize == "200000"
    assert row.description == "Latest verified details"
    assert row.scraped_at == t_newer

    history = get_event_history(db, event_id)
    assert history["first_seen"] == t_newer.isoformat()
    assert history["last_seen"] == t_newer.isoformat()
    assert len(history["versions"]) == 1

    with pytest.raises(HTTPException):
        get_event_history(db, 999999)


def test_fallback_dedup_works_when_module_directory_is_absent(monkeypatch, db):
    from app.services import event_service

    monkeypatch.setattr(event_service, "_dedup", event_service._FallbackDedup)
    t0 = datetime(2026, 12, 1, 10, 0)
    res = ingest_events(
        db,
        [
            _base_event(title="Cloud Hack 2026", url="https://a.test/cloud", scraped_at=t0),
            _base_event(
                title="Cloud Hack 2026",
                url="https://www.a.test/cloud/?utm_source=x",
                scraped_at=t0 + timedelta(hours=1),
            ),
            _base_event(
                title="Cloud Hack 2027",
                url="https://a.test/cloud",
                start_date=datetime(2027, 12, 15),
                end_date=datetime(2027, 12, 16),
                scraped_at=t0,
            ),
        ],
        auto_archive=False,
        now=t0,
    )
    assert res["inserted"] == 2
    assert res["unchanged"] == 1
    assert db.scalar(select(func.count()).select_from(Hackathon)) == 2
