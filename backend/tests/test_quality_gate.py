"""DAT-01 / HAC-03: automated quality gate. Offline, disposable SQLite only."""
import json
import socket
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.hackathon import Hackathon
from app.models.organization import Organization
from app.services.scraper_ingestion import (
    VERIFICATION_METHOD, ReasonCode, evaluate_quality_gate,
    normalize_unstop_collection, publish_qualified,
)

API_URL = "https://unstop.com/api/public/opportunity/search-result?page=1"
NOW = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("quality gate must be offline")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


@pytest.fixture
def engine():
    engine = create_engine("sqlite+pysqlite://")

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def opportunity(**changes):
    return {"title": "Build a radar", "seo_url": "https://unstop.com/hackathons/radar-1",
            "organisation": {"name": "Builders"}, "region": "online",
            "details": "<p>Build together</p>", "start_date": "2026-10-12T10:00:00+05:30",
            "end_date": "2026-10-13T10:00:00+05:30", **changes}


def envelope(items):
    return {"http_status": 200, "status": "success", "url": API_URL, "final_url": API_URL,
            "fetched_at": "2026-10-12T10:00:00+05:30",
            "raw_content": json.dumps({"data": {"data": items}})}


def codes_for(item):
    result = normalize_unstop_collection(envelope([item]), now=NOW)
    assert result.events == [] and result.rejected == 1
    return result.rejections[0].reason_codes


def counts(db):
    return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Hackathon, Organization))


# ---------------------------------------------------------------- acceptance: auto-publish
def test_qualifying_records_publish_automatically_with_provenance(engine):
    items = [opportunity(), opportunity(title="Second", seo_url="https://unstop.com/hackathons/radar-2")]
    normalized = normalize_unstop_collection(envelope(items), now=NOW)
    with Session(engine) as db:
        outcome = publish_qualified(db, normalized)   # no approval step in between
        db.commit()
    assert (outcome.inserted, outcome.rejected, outcome.unpublished) == (2, 0, [])
    with Session(engine) as db:
        assert counts(db) == (2, 1)
    for record in outcome.published:
        assert record.provenance.evidence_url == API_URL
        assert record.provenance.verification_method == VERIFICATION_METHOD
        assert record.provenance.verified_at == NOW.isoformat()
        assert record.provenance.collected_at == "2026-10-12T04:30:00+00:00"
    assert [r.hackathon_id for r in outcome.published] and outcome.reason_code_counts() == {}


# ---------------------------------------------------------------- acceptance: reason codes
@pytest.mark.parametrize("changes, expected", [
    ({"start_date": None}, ReasonCode.START_DATE_MISSING),
    ({"start_date": "not-a-date"}, ReasonCode.START_DATE_MISSING),   # normaliser drops unparseable dates
    ({"end_date": "2026-01-01"}, ReasonCode.DATE_ORDER_INVALID),
    ({"start_date": "1850-01-01T00:00:00Z", "end_date": "1850-01-02T00:00:00Z"}, ReasonCode.DATE_OUT_OF_RANGE),
    ({"seo_url": ""}, ReasonCode.CONTACT_MISSING),
    ({"seo_url": "https://unstop.com.evil.test/radar"}, ReasonCode.URL_UNOFFICIAL),
    ({"title": ""}, ReasonCode.TITLE_MISSING),
    ({"organisation": {}}, ReasonCode.ORGANIZATION_MISSING),
    ({"title": "x" * 256}, ReasonCode.VALIDATION_FAILED),
])
def test_failing_records_stay_unpublished_with_reason_codes(engine, changes, expected):
    assert expected in codes_for(opportunity(**changes))
    with Session(engine) as db:
        assert counts(db) == (0, 0)


def test_all_failing_reasons_are_reported_not_just_the_first():
    codes = codes_for(opportunity(seo_url="", start_date=None, end_date=None))
    assert {ReasonCode.CONTACT_MISSING, ReasonCode.START_DATE_MISSING} <= set(codes)


def test_non_object_items_get_a_reason_code():
    result = normalize_unstop_collection(envelope([None, []]), now=NOW)
    assert [r.reason_codes for r in result.rejections] == [(ReasonCode.NOT_AN_OBJECT,)] * 2


def test_missing_contact_and_dates_at_record_level():
    base = {"title": "T", "organization": "Org", "source": "Unstop",
            "scraped_at": "2026-10-12T04:30:00Z", "url": "https://unstop.com/hackathons/x",
            "start_date": "2026-10-12T04:30:00Z"}
    assert evaluate_quality_gate(base).passed
    no_contact = evaluate_quality_gate({**base, "url": None})
    assert ReasonCode.CONTACT_MISSING in no_contact.reason_codes and not no_contact.passed
    no_start = evaluate_quality_gate({**base, "start_date": None})
    assert no_start.reason_codes == (ReasonCode.START_DATE_MISSING,)
    bad_contact = evaluate_quality_gate({**base, "registration_url": "ftp://x.test/a"})
    assert bad_contact.reason_codes == (ReasonCode.CONTACT_INVALID,)
    late = evaluate_quality_gate({**base, "end_date": "2026-10-13T00:00:00Z",
                                  "registration_deadline": "2026-11-01T00:00:00Z"})
    assert late.reason_codes == (ReasonCode.DEADLINE_AFTER_END,)


@pytest.mark.parametrize("changes, expected", [
    ({"source": "Other"}, ReasonCode.SOURCE_UNSUPPORTED),
    ({"organization_id": 5}, ReasonCode.ORGANIZATION_ID_UNTRUSTED),
    ({"organization": "  "}, ReasonCode.ORGANIZATION_MISSING),
    ({"url": "http://unstop.com/hackathons/x"}, ReasonCode.URL_UNOFFICIAL),
    ({"scraped_at": None}, ReasonCode.SCRAPED_AT_MISSING),
    ({"url": None, "registration_url": "https://apply.test/x"}, ReasonCode.URL_MISSING),
])
def test_record_level_credibility_and_schema_codes(changes, expected):
    base = {"title": "T", "organization": "Org", "source": "Unstop",
            "scraped_at": "2026-10-12T04:30:00Z", "url": "https://unstop.com/hackathons/x",
            "start_date": "2026-10-12T04:30:00Z"}
    decision = evaluate_quality_gate({**base, **changes})
    assert expected in decision.reason_codes and decision.event is None


def test_non_dict_record_is_rejected_not_raised():
    assert evaluate_quality_gate("nope").reason_codes == (ReasonCode.NOT_AN_OBJECT,)


# ---------------------------------------------------------------- mixed batch + duplicate gate
def test_mixed_batch_publishes_valid_and_reports_the_rest(engine):
    items = [opportunity(),
             opportunity(seo_url="", title="No contact"),
             opportunity(start_date=None, title="No date", seo_url="https://unstop.com/hackathons/radar-3"),
             opportunity(title="Same url again")]               # duplicate of index 0
    normalized = normalize_unstop_collection(envelope(items), now=NOW)
    with Session(engine) as db:
        outcome = publish_qualified(db, normalized)
        db.commit()
    assert (outcome.inserted, outcome.duplicates, outcome.rejected) == (1, 1, 2)
    by_index = {r.index: r.reason_codes for r in outcome.unpublished}
    assert ReasonCode.CONTACT_MISSING in by_index[1]
    assert ReasonCode.START_DATE_MISSING in by_index[2]
    assert by_index[3] == (ReasonCode.DUPLICATE_IN_BATCH,)
    assert outcome.published[0].index == 0
    with Session(engine) as db:
        assert counts(db) == (1, 1)
    # Second run: the previously published URL is now an existing duplicate.
    with Session(engine) as db:
        again = publish_qualified(db, normalize_unstop_collection(envelope([opportunity()]), now=NOW))
        assert again.inserted == 0 and again.unpublished[0].reason_codes == (ReasonCode.DUPLICATE_EXISTING,)
        db.rollback()


def test_unpublished_reports_never_echo_untrusted_urls():
    result = normalize_unstop_collection(
        envelope([opportunity(seo_url="https://evil.test/steal?token=1")]), now=NOW)
    assert result.rejections[0].url is None


def test_caller_rollback_discards_published_records(engine):
    normalized = normalize_unstop_collection(envelope([opportunity()]), now=NOW)
    with Session(engine) as db:
        assert publish_qualified(db, normalized).inserted == 1
        db.rollback()
    with Session(engine) as db:
        assert counts(db) == (0, 0)


# ---------------------------------------------------------------- worker run log
def test_worker_writes_run_log_with_provenance_and_reason_codes(engine, tmp_path, monkeypatch, capsys):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "modules" / "2.2-collector" / "src"))
    from collector_engine.models import CollectionResult
    from collector_engine.storage.local_storage import LocalRawStorage
    from workers.ingest_collection import main

    monkeypatch.setattr("app.core.database.SessionLocal", lambda: Session(engine))
    items = [opportunity(), opportunity(seo_url="", title="No contact"),
             opportunity(start_date=None, title="No date", seo_url="https://unstop.com/hackathons/radar-3")]
    storage = LocalRawStorage(tmp_path / "raw")
    location = storage.save(CollectionResult(
        "unstop", API_URL, "static", status="success", fetched_at="2026-10-13T10:00:00Z",
        http_status=200, final_url=API_URL, content_type="application/json",
        raw_content=json.dumps({"data": {"data": items}})))
    log_path = tmp_path / "logs" / "run.json"
    args = ["--storage-root", str(tmp_path / "raw"), "--location", location, "--run-log", str(log_path)]

    assert main(args) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["inserted"] == 1 and summary["unpublished"] == 2
    assert summary["verification_method"] == VERIFICATION_METHOD
    log = json.loads(log_path.read_text(encoding="utf-8"))
    assert log["evidence_url"] == API_URL and log["verified_at"] and log["collected_at"]
    assert log["published"][0]["verification_method"] == VERIFICATION_METHOD
    assert log["published"][0]["hackathon_id"] >= 1
    assert log["reason_code_counts"] == {ReasonCode.CONTACT_MISSING: 1, ReasonCode.START_DATE_MISSING: 1}
    assert {tuple(r["reason_codes"]) for r in log["unpublished"]} == {
        (ReasonCode.CONTACT_MISSING,), (ReasonCode.START_DATE_MISSING,)}
    assert str(tmp_path) not in log_path.read_text(encoding="utf-8")   # no local paths leak

    # Unwritable run log: DB work is already committed, exit code says so.
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a directory")
    assert main([*args[:4], "--run-log", str(blocked / "run.json")]) == 2
    capsys.readouterr()
    with Session(engine) as db:
        assert counts(db) == (1, 1)


# ---------------------------------------------------------------- v4.1 columns on the event row
def rows(engine):
    with Session(engine) as db:
        return {r.title: r for r in db.scalars(select(Hackathon))}


def test_published_rows_store_provenance_columns(engine):
    normalized = normalize_unstop_collection(envelope([opportunity()]), now=NOW)
    with Session(engine) as db:
        publish_qualified(db, normalized)
        db.commit()
    row = rows(engine)["Build a radar"]
    assert row.is_published is True and row.unpublished_reason is None
    assert row.evidence_url == API_URL
    assert row.verification_method == VERIFICATION_METHOD
    assert row.verified_at == datetime(2026, 12, 1, 8, 0)      # naive UTC like other event columns


def test_failing_records_are_not_stored_by_default(engine):
    items = [opportunity(), opportunity(start_date=None, title="No date",
                                         seo_url="https://unstop.com/hackathons/radar-3")]
    with Session(engine) as db:
        outcome = publish_qualified(db, normalize_unstop_collection(envelope(items), now=NOW))
        db.commit()
    assert outcome.unpublished_stored == 0 and set(rows(engine)) == {"Build a radar"}


def test_persist_unpublished_stores_reason_code_and_never_leaks_into_published(engine):
    items = [opportunity(),
             opportunity(start_date=None, title="No date", seo_url="https://unstop.com/hackathons/radar-3"),
             opportunity(seo_url="", title="No contact"),                              # no identity: log only
             opportunity(start_date=None, title="Same url, invalid")]                  # url of published row
    normalized = normalize_unstop_collection(envelope(items), now=NOW)
    with Session(engine) as db:
        outcome = publish_qualified(db, normalized, persist_unpublished=True)
        db.commit()
    assert (outcome.inserted, outcome.unpublished_stored) == (1, 1)
    stored = rows(engine)
    assert set(stored) == {"Build a radar", "No date"}
    draft = stored["No date"]
    assert draft.is_published is False and draft.unpublished_reason == ReasonCode.START_DATE_MISSING
    assert draft.organization_id is None and draft.evidence_url == API_URL
    assert stored["Build a radar"].is_published is True               # not overwritten by the invalid twin
    with Session(engine) as db:
        assert counts(db) == (2, 1)                                   # no organization invented for the draft


def test_stored_unpublished_record_is_promoted_once_it_qualifies(engine):
    bad = envelope([opportunity(start_date=None)])
    good = envelope([opportunity(title="Now complete")])
    with Session(engine) as db:
        publish_qualified(db, normalize_unstop_collection(bad, now=NOW), persist_unpublished=True)
        db.commit()
    assert rows(engine)["Build a radar"].is_published is False
    with Session(engine) as db:
        outcome = publish_qualified(db, normalize_unstop_collection(good, now=NOW))
        db.commit()
    assert (outcome.inserted, outcome.promoted, outcome.duplicates) == (0, 1, 0)
    assert outcome.published[0].title == "Now complete"
    row = rows(engine)["Now complete"]
    assert row.is_published is True and row.unpublished_reason is None and row.organization_id
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Hackathon)) == 1
    # A second identical run must not overwrite a published row.
    with Session(engine) as db:
        again = publish_qualified(db, normalize_unstop_collection(
            envelope([opportunity(title="Tampered")]), now=NOW))
        assert (again.inserted, again.promoted, again.duplicates) == (0, 0, 1)
        db.rollback()


# ---------------------------------------------------------------- contact gate modes
def test_default_contact_gate_accepts_official_event_page():
    assert normalize_unstop_collection(envelope([opportunity()]), now=NOW).events


def test_strict_mode_requires_organizer_contact_or_registration_link(monkeypatch):
    monkeypatch.setattr("app.services.scraper_ingestion.REQUIRE_ORGANIZER_CONTACT", True)
    assert ReasonCode.CONTACT_MISSING in codes_for(opportunity())
    with_email = normalize_unstop_collection(
        envelope([opportunity(contactEmail="host@example.com")]), now=NOW)
    assert len(with_email.events) == 1 and with_email.rejected == 0
    with_phone = normalize_unstop_collection(
        envelope([opportunity(organizerPhone="+91 98765 43210")]), now=NOW)
    assert len(with_phone.events) == 1
    placeholder = opportunity(contactEmail="N/A")
    assert ReasonCode.CONTACT_MISSING in codes_for(placeholder)
    base = {"title": "T", "organization": "Org", "source": "Unstop", "scraped_at": "2026-10-12T04:30:00Z",
            "url": "https://unstop.com/hackathons/x", "start_date": "2026-10-12T04:30:00Z"}
    assert evaluate_quality_gate({**base, "registration_url": "https://apply.test/x"}).passed
    assert not evaluate_quality_gate(base).passed


# ---------------------------------------------------------------- worker flag
def test_worker_persist_unpublished_flag(engine, tmp_path, monkeypatch, capsys):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "modules" / "2.2-collector" / "src"))
    from collector_engine.models import CollectionResult
    from collector_engine.storage.local_storage import LocalRawStorage
    from workers.ingest_collection import main

    monkeypatch.setattr("app.core.database.SessionLocal", lambda: Session(engine))
    items = [opportunity(), opportunity(start_date=None, title="No date",
                                        seo_url="https://unstop.com/hackathons/radar-3")]
    storage = LocalRawStorage(tmp_path / "raw")
    location = storage.save(CollectionResult(
        "unstop", API_URL, "static", status="success", fetched_at="2026-10-13T10:00:00Z",
        http_status=200, final_url=API_URL, content_type="application/json",
        raw_content=json.dumps({"data": {"data": items}})))
    args = ["--storage-root", str(tmp_path / "raw"), "--location", location]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["unpublished_stored"] == 0
    assert set(rows(engine)) == {"Build a radar"}
    assert main([*args, "--persist-unpublished"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["unpublished_stored"] == 1 and summary["duplicates"] == 1
    assert rows(engine)["No date"].unpublished_reason == ReasonCode.START_DATE_MISSING
