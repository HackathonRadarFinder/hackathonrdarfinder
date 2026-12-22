"""Explicit, offline normalization and ingestion. Never opens or commits a database.

v4.1 automated quality gate (DAT-01 / HAC-03)
---------------------------------------------
Every scraped record passes five automated gates -- credibility, schema
completeness, contact availability, date validity and duplicates. Records that
pass are published automatically (inserted into ``hackathons``) with provenance;
there is NO manual approval stage. Records that fail are never written and are
reported with explicit, machine-readable reason codes (see ``ReasonCode``).

Run ingestion with one writer per source: the existing event table has no unique
URL constraint. Duplicates are skipped, never used to overwrite curated events.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.hackathon import Hackathon
from app.models.organization import Organization
from app.schemas.event import EventCreate
from scraper.unstop.scraper import BASE_URL, SOURCE, normalise

VERIFICATION_METHOD = "automated_quality_gate_v4.1"
# Date fields that MUST be present. end_date / registration_deadline are optional
# (collector items legitimately omit them) but are validated whenever supplied.
REQUIRED_DATE_FIELDS = ("start_date",)
MIN_YEAR, MAX_YEAR = 2000, 2100
# False: a registration link or the official event page counts as a contact channel.
# True: the source must expose an organizer email/phone (develop's
# ``organizer_contacts``) or a registration link; the event page alone is not enough.
REQUIRE_ORGANIZER_CONTACT = False
REASON_TEXT_LIMIT = 120


class ReasonCode:
    """Stable machine-readable reasons a record stays unpublished. Do not rename."""

    # credibility gate
    SOURCE_UNSUPPORTED = "CREDIBILITY_SOURCE_UNSUPPORTED"
    URL_UNOFFICIAL = "CREDIBILITY_URL_UNOFFICIAL"
    ORGANIZATION_MISSING = "CREDIBILITY_ORGANIZATION_MISSING"
    ORGANIZATION_ID_UNTRUSTED = "CREDIBILITY_ORGANIZATION_ID_UNTRUSTED"
    # schema completeness gate
    NOT_AN_OBJECT = "SCHEMA_NOT_AN_OBJECT"
    TITLE_MISSING = "SCHEMA_TITLE_MISSING"
    URL_MISSING = "SCHEMA_URL_MISSING"
    SCRAPED_AT_MISSING = "SCHEMA_SCRAPED_AT_MISSING"
    VALIDATION_FAILED = "SCHEMA_VALIDATION_FAILED"
    # contact availability gate
    CONTACT_MISSING = "CONTACT_MISSING"
    CONTACT_INVALID = "CONTACT_INVALID"
    # date validity gate
    START_DATE_MISSING = "DATE_START_MISSING"
    END_DATE_MISSING = "DATE_END_MISSING"
    DEADLINE_MISSING = "DATE_REGISTRATION_DEADLINE_MISSING"
    DATE_INVALID = "DATE_INVALID"
    DATE_OUT_OF_RANGE = "DATE_OUT_OF_RANGE"
    DATE_ORDER_INVALID = "DATE_ORDER_INVALID"
    DEADLINE_AFTER_END = "DATE_DEADLINE_AFTER_END"
    # duplicate gate
    DUPLICATE_IN_BATCH = "DUPLICATE_IN_BATCH"
    DUPLICATE_EXISTING = "DUPLICATE_EXISTING"


_MISSING_DATE_CODE = {
    "start_date": ReasonCode.START_DATE_MISSING,
    "end_date": ReasonCode.END_DATE_MISSING,
    "registration_deadline": ReasonCode.DEADLINE_MISSING,
}


@dataclass(frozen=True)
class Provenance:
    """Where a published record came from and how it was verified."""

    source: str
    evidence_url: str          # collector API URL the record was extracted from
    collected_at: str          # collector fetch time (UTC, ISO-8601)
    verification_method: str   # always the automated gate; never a human approval
    verified_at: str           # when the gate ran (UTC, ISO-8601)


@dataclass
class Rejection:
    """A record that stayed unpublished, with machine-readable reasons."""

    index: int | None
    reason_codes: tuple[str, ...]
    title: str | None = None
    url: str | None = None
    # Normalised record kept only so it can optionally be stored as unpublished.
    # Never serialised into reports or run logs.
    candidate: dict | None = field(default=None, repr=False, compare=False)


@dataclass
class GateDecision:
    event: EventCreate | None
    reason_codes: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return self.event is not None and not self.reason_codes


@dataclass
class NormalizationResult:
    events: list[EventCreate]
    rejected: int = 0
    rejections: list[Rejection] = field(default_factory=list)
    source_indexes: list[int] = field(default_factory=list)  # parallel to ``events``
    provenance: Provenance | None = None


@dataclass
class IngestionResult:
    inserted: int = 0
    duplicates: int = 0
    organizations_created: int = 0
    promoted: int = 0  # previously unpublished rows that now qualify (gated path only)


@dataclass
class PublishedRecord:
    index: int
    hackathon_id: int
    title: str
    url: str
    provenance: Provenance


@dataclass
class GatedIngestionResult:
    inserted: int = 0
    duplicates: int = 0
    organizations_created: int = 0
    rejected: int = 0
    promoted: int = 0
    unpublished_stored: int = 0  # unpublished rows written to the table (opt-in)
    published: list[PublishedRecord] = field(default_factory=list)
    unpublished: list[Rejection] = field(default_factory=list)
    provenance: Provenance | None = None

    def reason_code_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for rejection in self.unpublished:
            for code in rejection.reason_codes:
                counts[code] = counts.get(code, 0) + 1
        return dict(sorted(counts.items()))


def _unstop_url(value: str, *, api: bool = False) -> str:
    if not isinstance(value, str) or any(ord(c) < 33 or ord(c) == 127 for c in value):
        raise ValueError("Expected an HTTPS Unstop URL without whitespace or controls")
    parts = urlsplit(value)
    if (parts.scheme != "https" or parts.hostname != "unstop.com"
            or parts.username is not None or parts.password is not None
            or parts.port is not None or not parts.path.startswith("/")):
        raise ValueError("Expected an HTTPS Unstop URL without credentials or port")
    if api and parts.path != "/api/public/opportunity/search-result":
        raise ValueError("Unexpected raw collection URL")
    return urlunsplit(("https", "unstop.com", parts.path, parts.query, ""))


def _event(value: EventCreate | dict) -> EventCreate:
    if not isinstance(value, (EventCreate, dict)):
        raise ValueError("Expected an event object")
    data = value.model_dump(mode="json") if isinstance(value, EventCreate) else dict(value)
    if data.get("source") != "Unstop":
        raise ValueError("This adapter accepts Unstop records only")
    # A record must have a real organization name; do not invent a fallback or
    # trust an external integer as an internal organization identifier.
    if data.get("organization_id") is not None or not data.get("organization"):
        raise ValueError("A scraped organization name is required")
    data["url"] = _unstop_url(data.get("url") or "")
    return EventCreate.model_validate(data)


# --------------------------------------------------------------------------- quality gate
def _present(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _naive_utc(value) -> tuple[datetime | None, str | None]:
    """Return (datetime, None) | (None, 'missing') | (None, 'invalid'); aware -> naive UTC."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "missing"
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None, "invalid"
    else:
        return None, "invalid"
    if parsed.tzinfo is not None:
        try:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        except (OverflowError, ValueError):
            return None, "invalid"
    return parsed, None


def _date_codes(data: dict) -> list[str]:
    """Date-validity gate: required dates present, parseable, plausible and ordered."""
    codes: list[str] = []
    parsed: dict[str, datetime | None] = {}
    for name in ("start_date", "end_date", "registration_deadline"):
        value, problem = _naive_utc(data.get(name))
        parsed[name] = value
        if problem == "missing" and name in REQUIRED_DATE_FIELDS:
            codes.append(_MISSING_DATE_CODE[name])
        elif problem == "invalid":
            codes.append(ReasonCode.DATE_INVALID)
        elif value is not None and not MIN_YEAR <= value.year <= MAX_YEAR:
            codes.append(ReasonCode.DATE_OUT_OF_RANGE)
    start, end, deadline = parsed["start_date"], parsed["end_date"], parsed["registration_deadline"]
    if start and end and end < start:
        codes.append(ReasonCode.DATE_ORDER_INVALID)
    if deadline and end and deadline > end:
        codes.append(ReasonCode.DEADLINE_AFTER_END)
    return codes


def _organizer_contact_found(data: dict) -> bool:
    """True when the source explicitly exposed an organizer email or phone."""
    contacts = data.get("organizer_contacts")
    if not isinstance(contacts, dict):
        return False
    for name in ("contact_email", "contact_phone"):
        entry = contacts.get(name)
        if (isinstance(entry, dict) and entry.get("method") != "not_found"
                and _present(entry.get("value")) and entry["value"].strip().lower() != "unknown"):
            return True
    return False


def _contact_codes(data: dict) -> list[str]:
    """Contact-availability gate (see REQUIRE_ORGANIZER_CONTACT for the strict mode)."""
    registration, event_url = data.get("registration_url"), data.get("url")
    channel_missing = not _present(registration) and (
        REQUIRE_ORGANIZER_CONTACT or not _present(event_url))
    if channel_missing and not (REQUIRE_ORGANIZER_CONTACT and _organizer_contact_found(data)):
        return [ReasonCode.CONTACT_MISSING]
    if _present(registration):
        parts = urlsplit(registration.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return [ReasonCode.CONTACT_INVALID]
    return []


def evaluate_quality_gate(value: EventCreate | dict) -> GateDecision:
    """Run every record-level gate and report ALL failing reasons, not just the first.

    Never raises for bad data and never touches a database; duplicate checks need
    the database and run during staging (``publish_qualified``).
    """
    if not isinstance(value, (EventCreate, dict)):
        return GateDecision(None, (ReasonCode.NOT_AN_OBJECT,))
    data = value.model_dump(mode="json") if isinstance(value, EventCreate) else dict(value)
    codes: list[str] = []
    # 1. credibility: only the governed Unstop source, official HTTPS URL, a real organizer
    if data.get("source") != SOURCE:
        codes.append(ReasonCode.SOURCE_UNSUPPORTED)
    if data.get("organization_id") is not None:
        codes.append(ReasonCode.ORGANIZATION_ID_UNTRUSTED)
    if not _present(data.get("organization")):
        codes.append(ReasonCode.ORGANIZATION_MISSING)
    url = data.get("url")
    if _present(url):
        try:
            _unstop_url(url)
        except ValueError:
            codes.append(ReasonCode.URL_UNOFFICIAL)
    elif url not in (None, ""):
        codes.append(ReasonCode.URL_UNOFFICIAL)
    # 2. schema completeness
    if not _present(data.get("title")):
        codes.append(ReasonCode.TITLE_MISSING)
    if not data.get("scraped_at"):
        codes.append(ReasonCode.SCRAPED_AT_MISSING)
    if not _present(url) and _present(data.get("registration_url")):
        codes.append(ReasonCode.URL_MISSING)  # url is the duplicate key; it cannot be omitted
    # 3. contact availability, 4. date validity
    codes += _contact_codes(data)
    codes += _date_codes(data)
    codes = list(dict.fromkeys(codes))
    if codes:
        return GateDecision(None, tuple(codes))
    try:
        return GateDecision(_event(data))
    except (ValidationError, ValueError, TypeError, OverflowError):
        return GateDecision(None, (ReasonCode.VALIDATION_FAILED,))


def _short(value, limit: int = REASON_TEXT_LIMIT) -> str | None:
    return value.strip()[:limit] if _present(value) else None


def _safe_url(value) -> str | None:
    """Only echo official Unstop URLs into reports; never arbitrary scraped links."""
    try:
        return _unstop_url(value)
    except (ValueError, TypeError):
        return None


def _rejection(index: int, codes, item, *, candidate: dict | None = None) -> Rejection:
    title = item.get("title") if isinstance(item, dict) else None
    url = item.get("url") or item.get("seo_url") if isinstance(item, dict) else None
    return Rejection(index, tuple(codes), _short(title), _safe_url(url), candidate)


def _raw_item_codes(item) -> list[str]:
    """Reasons for an item the Unstop normaliser could not even map to a record."""
    if not isinstance(item, dict):
        return [ReasonCode.NOT_AN_OBJECT]
    codes: list[str] = []
    if not _present(item.get("title")):
        codes.append(ReasonCode.TITLE_MISSING)
    # Mirror normalise(): seo_url wins; public_url is only used (and trusted) when it is absent.
    if _present(item.get("seo_url")):
        if not item["seo_url"].strip().startswith(BASE_URL):
            codes.append(ReasonCode.URL_UNOFFICIAL)
    elif not _present(item.get("public_url")):
        codes.append(ReasonCode.CONTACT_MISSING)
    codes += _date_codes({
        "start_date": item.get("start_date"), "end_date": item.get("end_date"),
        "registration_deadline": (item.get("regnRequirements") or {}).get("end_regn_dt")
        if isinstance(item.get("regnRequirements"), dict) else None,
    })
    return list(dict.fromkeys(codes)) or [ReasonCode.VALIDATION_FAILED]


def normalize_unstop_collection(record: dict, *, now: datetime | None = None) -> NormalizationResult:
    """Convert a successful raw collector API page into gated, validated event inputs.

    Invalid individual opportunities are counted, omitted and listed in
    ``rejections`` with reason codes. Invalid collection envelopes fail as a whole
    so callers cannot mistake a failed fetch for data.
    """
    if not isinstance(record, dict) or record.get("http_status") != 200:
        raise ValueError("Expected a successful Unstop API collection")
    if record.get("status", "success") != "success":
        raise ValueError("Cannot normalize an unsuccessful collection")
    _unstop_url(record.get("url") or "", api=True)
    evidence_url = _unstop_url(record.get("final_url") or record["url"], api=True)
    timestamp = record.get("fetched_at")
    if not isinstance(timestamp, str):
        raise ValueError("Collection timestamp must be an ISO-8601 string")
    fetched_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if fetched_at.tzinfo is None:
        raise ValueError("Collection timestamp must include its timezone")
    scraped_at = fetched_at.astimezone(timezone.utc).isoformat()
    raw = record.get("raw_content")
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 5_000_000:
        raise ValueError("Raw collection must be JSON text within the size limit")
    payload = json.loads(raw)
    block = payload.get("data") if isinstance(payload, dict) else None
    items = block.get("data") if isinstance(block, dict) else None
    if not isinstance(items, list) or len(items) > 1000:
        raise ValueError("Unexpected Unstop API record list")
    verified_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    result = NormalizationResult([], provenance=Provenance(
        SOURCE, evidence_url, scraped_at, VERIFICATION_METHOD, verified_at))
    for index, item in enumerate(items):
        try:
            normalized = normalise(item, scraped_at)
        except (ValueError, TypeError, OverflowError):
            normalized = None
        if normalized is None:
            result.rejected += 1
            result.rejections.append(_rejection(index, _raw_item_codes(item), item))
            continue
        decision = evaluate_quality_gate(normalized)
        if decision.passed:
            result.events.append(decision.event)
            result.source_indexes.append(index)
        else:
            result.rejected += 1
            result.rejections.append(_rejection(
                index, decision.reason_codes, normalized, candidate=normalized))
    return result


# --------------------------------------------------------------------------- staging
def _derive_lifecycle_state(start_date, end_date, registration_deadline):
    now = datetime.utcnow()
    if end_date is not None and end_date < now:
        return "completed"
    if start_date is not None:
        if start_date > now:
            return "upcoming"
        if end_date is None or end_date >= now:
            return "active"
    if registration_deadline is not None and registration_deadline >= now:
        return "upcoming"
    return None

def _as_datetime(value) -> datetime | None:
    """Parse to a naive UTC datetime; anything unusable or implausible becomes None."""
    parsed, problem = _naive_utc(value)
    if problem or parsed is None or not MIN_YEAR <= parsed.year <= MAX_YEAR:
        return None
    return parsed


def _provenance_columns(provenance: Provenance | None) -> dict:
    """Row columns that record where a published event came from and how it was verified."""
    if provenance is None:
        return {}
    return {
        "evidence_url": provenance.evidence_url,
        "verification_method": provenance.verification_method,
        "verified_at": _as_datetime(provenance.verified_at),
        "is_published": True,
        "unpublished_reason": None,
    }


def _organization_for(db: Session, name: str, result: IngestionResult) -> Organization:
    organization = db.scalar(select(Organization).where(Organization.name == name))
    if organization is None:
        organization = Organization(name=name)
        db.add(organization)
        db.flush()
        result.organizations_created += 1
    return organization


def _stage(
    db: Session, events: list[EventCreate], provenance: Provenance | None = None,
) -> tuple[IngestionResult, list[tuple[str, int | None]]]:
    """Insert ``events`` in a SAVEPOINT; return counts and a per-event outcome.

    Outcome is ('inserted', id), ('promoted', id), ('duplicate_in_batch', None) or
    ('duplicate_existing', None), aligned with ``events``. With ``provenance`` the
    rows are written as published with evidence URL / method / timestamp, and a row
    previously stored as unpublished is promoted instead of being skipped.
    Published rows are never overwritten.
    """
    if db.new or db.dirty or db.deleted:
        raise ValueError("Use a clean session for scraper ingestion")
    result = IngestionResult()
    outcomes: list[tuple[str, int | None]] = []
    seen = set()
    extra = _provenance_columns(provenance)
    try:
        # Explicitly begin SQLite's real outer transaction before SAVEPOINT.
        # Legacy sqlite3 transaction mode otherwise releases a top-level
        # SAVEPOINT as a commit, defeating caller rollback.
        connection = db.connection()
        if connection.dialect.name == "sqlite":
            driver = connection.connection.driver_connection
            if not driver.in_transaction:
                connection.exec_driver_sql("BEGIN")
        with db.begin_nested():
            for event in events:
                url = str(event.url)
                key = (event.source, url)
                if key in seen:
                    result.duplicates += 1
                    outcomes.append(("duplicate_in_batch", None))
                    continue
                existing = db.scalar(select(Hackathon).where(
                    Hackathon.source == event.source, Hackathon.url == url,
                ).limit(1))
                values = event.model_dump(exclude={"organization", "organization_id"})
                if existing is not None:
                    if provenance is not None and existing.is_published is False:
                        organization = _organization_for(db, event.organization, result)
                        values.update(url=url, organization_id=organization.id, **extra)
                        for column, value in values.items():
                            setattr(existing, column, value)
                        db.flush()
                        seen.add(key)
                        result.promoted += 1
                        outcomes.append(("promoted", existing.id))
                    else:
                        result.duplicates += 1
                        outcomes.append(("duplicate_existing", None))
                    continue
                seen.add(key)
                organization = _organization_for(db, event.organization, result)
                values.update(url=url, organization_id=organization.id, **extra)
                row = Hackathon(**values)
                db.add(row)
                db.flush()
                result.inserted += 1
                outcomes.append(("inserted", row.id))
    except SQLAlchemyError:
        raise AppException(
            code="DATABASE_ERROR", message="Unable to stage scraped events.", status_code=503,
        ) from None
    return result, outcomes


def ingest_events(db: Session, records: list[EventCreate | dict]) -> IngestionResult:
    """Stage a validated batch in a SAVEPOINT; the caller decides commit/rollback.

    Validation happens before writes. A failed batch rolls back its own changes
    without committing or discarding unrelated caller work. The caller must use
    a single ingestion writer until a separately reviewed uniqueness migration.
    """
    if not isinstance(records, list):
        raise ValueError("Ingestion batch must be a list")
    if len(records) > 1000:
        raise ValueError("Ingestion batch exceeds 1000 events")
    events = [_event(record) for record in records]
    return _stage(db, events)[0]


def _store_unpublished(db: Session, rejections: list[Rejection], provenance: Provenance | None) -> int:
    """Persist failing records as ``is_published=False`` with ``unpublished_reason``.

    Only records that still have an identity (title + official URL) can be stored;
    anything else stays in the run log. An existing row for the same source+URL is
    never touched. The first reason code goes in the column (it holds one code);
    every code is kept in the run log.
    """
    stored = 0
    try:
        with db.begin_nested():
            for rejection in rejections:
                candidate = rejection.candidate
                if not isinstance(candidate, dict) or candidate.get("source") != SOURCE:
                    continue
                title, url = _short(candidate.get("title"), 255), _safe_url(candidate.get("url"))
                if title is None or url is None or len(url) > 500:
                    continue
                if db.scalar(select(Hackathon.id).where(
                        Hackathon.source == SOURCE, Hackathon.url == url).limit(1)) is not None:
                    continue
                db.add(Hackathon(
                    title=title, url=url, source=SOURCE, organization_id=None,
                    scraped_at=_as_datetime(candidate.get("scraped_at")),
                    start_date=_as_datetime(candidate.get("start_date")),
                    end_date=_as_datetime(candidate.get("end_date")),
                    registration_deadline=_as_datetime(candidate.get("registration_deadline")),
                    lifecycle_state=_derive_lifecycle_state(
                        _as_datetime(candidate.get("start_date")),
                        _as_datetime(candidate.get("end_date")),
                        _as_datetime(candidate.get("registration_deadline")),
                    ),
                    category=_short(candidate.get("category"), 50),
                    location=_short(candidate.get("location"), 255),
                    mode=_short(candidate.get("mode"), 50),
                    prize=_short(candidate.get("prize"), 255),
                    description=candidate.get("description") or None,
                    **{**_provenance_columns(provenance), "is_published": False,
                       "unpublished_reason": rejection.reason_codes[0]},
                ))
                db.flush()
                stored += 1
    except SQLAlchemyError:
        raise AppException(
            code="DATABASE_ERROR", message="Unable to stage unpublished events.", status_code=503,
        ) from None
    return stored


def publish_qualified(
    db: Session, normalized: NormalizationResult, *, persist_unpublished: bool = False,
) -> GatedIngestionResult:
    """Auto-publish every record that passed the gate; no manual approval stage (HAC-03).

    Published rows carry ``evidence_url``, ``verification_method`` and ``verified_at``.
    Records rejected during normalization stay unpublished with their reason codes;
    duplicates found while staging are added as DUPLICATE_* rejections. As with
    ``ingest_events`` the caller decides commit/rollback.

    ``persist_unpublished`` additionally stores failing records as
    ``is_published=False`` rows. It is OFF by default because public event readers
    do not filter on ``is_published`` yet; enable it only once they do.
    """
    if len(normalized.events) > 1000:
        raise ValueError("Ingestion batch exceeds 1000 events")
    staged, outcomes = _stage(db, normalized.events, normalized.provenance)
    result = GatedIngestionResult(
        inserted=staged.inserted, duplicates=staged.duplicates, promoted=staged.promoted,
        organizations_created=staged.organizations_created, rejected=normalized.rejected,
        unpublished=list(normalized.rejections), provenance=normalized.provenance,
    )
    for position, (event, (status, hackathon_id)) in enumerate(zip(normalized.events, outcomes)):
        index = normalized.source_indexes[position] if position < len(normalized.source_indexes) else position
        if status in ("inserted", "promoted"):
            result.published.append(PublishedRecord(
                index, hackathon_id, event.title, str(event.url), normalized.provenance))
        else:
            code = (ReasonCode.DUPLICATE_IN_BATCH if status == "duplicate_in_batch"
                    else ReasonCode.DUPLICATE_EXISTING)
            result.unpublished.append(Rejection(index, (code,), _short(event.title), _safe_url(str(event.url))))
    if persist_unpublished:
        result.unpublished_stored = _store_unpublished(db, normalized.rejections, normalized.provenance)
    result.unpublished.sort(key=lambda r: (r.index is None, r.index))
    return result

