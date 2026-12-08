<<<<<<< HEAD
from datetime import datetime, time, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, or_
from sqlalchemy.orm import Session
=======
from datetime import date, datetime, time, timezone
from difflib import SequenceMatcher
import importlib.util
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlparse

from fastapi import HTTPException
from sqlalchemy import Text, cast, func, select, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
>>>>>>> origin/develop

from app.models.core import EventVersion, Prediction, SavedItem
from app.models.hackathon import Hackathon
from app.models.email_delivery import EmailDelivery
from app.models.discovery import DiscoveryEvent, DiscoveryEvidence
from app.models.organization import Organization
from app.models.institution import Institution, Announcement
from app.schemas.event import EventCreate, EventListParams
from app.services.database import database_operation
<<<<<<< HEAD
=======
from app.services.duplicate_review import merged_alias_id


class _FallbackDedup:
    """Self-contained fallback when modules/2.4-dedup/dedup.py is absent from a slim container."""

    UNCERTAIN_DATE_DAYS = 7
    MAX_DATE_DIFF_DAYS = 2
    ORG_MIN_SIM = 60
    DUP_THRESHOLD = 80
    UNCERTAIN_THRESHOLD = 65
    TITLE_ALIASES = {
        "sih": "smart india hackathon",
        "htf": "hack the future",
        "oss": "open source summit",
        "wit": "women in tech",
        "expo": "exhibition",
    }
    LOCATION_ALIASES = {
        "delhi": "new delhi",
        "new delhi": "new delhi",
        "dilli": "new delhi",
        "iit delhi": "new delhi",
        "iit d": "new delhi",
        "iitd": "new delhi",
        "bangalore": "bengaluru",
        "bengaluru": "bengaluru",
        "bangaluru": "bengaluru",
        "hyd": "hyderabad",
        "hyderabad": "hyderabad",
        "online": "online",
        "virtual": "online",
    }
    TITLE_GENERIC_WORDS = {
        "event", "hackathon", "hackathons", "workshop", "workshops", "contest",
        "competition", "challenge", "summit", "conference", "meetup", "meet",
        "bootcamp", "series", "online", "national", "international", "annual",
        "the", "and", "for", "of", "in",
    }
    LOCATION_STOPWORDS = {
        "india", "nit", "iit", "iiit", "iim", "university", "college", "campus",
        "institute", "of", "technology", "the", "and",
    }
    ORG_STOPWORDS = {
        "organizer", "organiser", "host", "college", "university", "institute",
        "institution", "club", "organization", "organisation", "org", "team",
        "society", "association", "department", "dept", "chapter", "foundation",
        "group", "the", "of", "and",
    }
    DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"]

    @classmethod
    def to_iso(cls, value):
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = (str(value) if value is not None else "").strip()
        if not text:
            return ""
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            pass
        for fmt in cls.DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                pass
        return ""

    @classmethod
    def parse_date(cls, value):
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        iso = cls.to_iso(value)
        if not iso:
            return None
        try:
            return datetime.strptime(iso, "%Y-%m-%d").date()
        except ValueError:
            return None

    @staticmethod
    def normalize_link(url):
        if not url:
            return ""
        raw = str(url).strip()
        if not raw:
            return ""
        p = urlparse(raw if "://" in raw else "https://" + raw)
        host = (p.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        try:
            port = p.port
        except ValueError:
            port = None
        if port and not ((p.scheme.lower() == "https" and port == 443) or (p.scheme.lower() == "http" and port == 80)):
            host = f"{host}:{port}"
        query = sorted(
            (k, v)
            for k, v in parse_qsl(p.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "ref", "source"}
        )
        path = re.sub(r"/+", "/", p.path or "").rstrip("/")
        q = ("?" + urlencode(query)) if query else ""
        return f"{host}{path}{q}"

    @staticmethod
    def trailing_id(norm_link):
        m = re.search(r"(\d{6,})$", (norm_link or "").split("?")[0])
        return m.group(1) if m else ""

    @staticmethod
    def edition_markers(title):
        raw = (title or "").lower()
        years = set(re.findall(r"\b((?:19|20)\d{2})\b", raw))
        versions = set(re.findall(r"\b(\d+\.\d+)\b", raw))
        for m in re.findall(r"\bv(?:ersion)?\s*(\d+(?:\.\d+)?)\b", raw):
            versions.add(m if "." in m else f"{m}.0")
        for m in re.findall(r"\b(\d+)(?:st|nd|rd|th)\b", raw):
            versions.add(f"{m}.0")
        for m in re.findall(r"\b(?:edition|ed|season|phase|round|vol|volume|part|chapter)\s*(\d+)\b", raw):
            versions.add(f"{m}.0")
        seasons = {
            {"autumn": "fall"}.get(s, s)
            for s in re.findall(r"\b(spring|summer|fall|autumn|winter|monsoon)\b", raw)
        }
        markers = {}
        if years:
            markers["years"] = years
        if versions:
            markers["versions"] = versions
        if seasons:
            markers["seasons"] = seasons
        return markers

    @classmethod
    def has_edition_conflict(cls, a, b):
        ma = cls.edition_markers(a.get("title", ""))
        mb = cls.edition_markers(b.get("title", ""))
        for key in ("years", "versions", "seasons"):
            va, vb = ma.get(key), mb.get(key)
            if va and vb and va != vb:
                return True
        da = cls.parse_date(a.get("start_date", ""))
        db = cls.parse_date(b.get("start_date", ""))
        if da and db and abs((da - db).days) > cls.UNCERTAIN_DATE_DAYS:
            return True
        for dt, years in ((da if not db else None, mb.get("years")), (db if not da else None, ma.get("years"))):
            if dt and years and str(dt.year) not in years:
                if not ((dt.month == 12 and str(dt.year + 1) in years) or (dt.month == 1 and str(dt.year - 1) in years)):
                    return True
        return False

    @staticmethod
    def _token_sort_ratio(a, b):
        ta = " ".join(sorted((a or "").split()))
        tb = " ".join(sorted((b or "").split()))
        if not ta and not tb:
            return 100.0
        return SequenceMatcher(None, ta, tb).ratio() * 100.0

    @classmethod
    def title_similarity(cls, a, b):
        def norm(t):
            s = re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())
            s = re.sub(r"\b(19|20)\d{2}\b", " ", s)
            s = re.sub(r"\bmachine learning\b", "ml", s)
            words = list(dict.fromkeys(" ".join(cls.TITLE_ALIASES.get(w, w) for w in s.split()).split()))
            return " ".join(words)

        na, nb = norm(a), norm(b)
        if not na or not nb:
            return 0
        if na == nb:
            return 100
        ia = {w for w in na.split() if w not in cls.TITLE_GENERIC_WORDS}
        ib = {w for w in nb.split() if w not in cls.TITLE_GENERIC_WORDS}
        if ia and ib and not (ia & ib):
            return 0
        return cls._token_sort_ratio(na, nb)

    @classmethod
    def same_location(cls, a, b):
        def norm_loc(loc):
            s = re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", (loc or "").lower())).strip()
            return cls.LOCATION_ALIASES.get(s, s)

        na, nb = norm_loc(a), norm_loc(b)
        if not na or not nb:
            return False
        if na == nb:
            return True
        ta = {w for w in na.split() if w not in cls.LOCATION_STOPWORDS}
        tb = {w for w in nb.split() if w not in cls.LOCATION_STOPWORDS}
        return bool(ta and tb and ta & tb)

    @classmethod
    def compare(cls, a, b, title_threshold=DUP_THRESHOLD):
        if cls.has_edition_conflict(a, b):
            return "not_duplicate", "conflicting edition dates or years", 0
        url_a = cls.normalize_link(a.get("url") or a.get("source_url") or "")
        url_b = cls.normalize_link(b.get("url") or b.get("source_url") or "")
        reg_a = cls.normalize_link(a.get("registration_url") or a.get("registration_link") or "")
        reg_b = cls.normalize_link(b.get("registration_url") or b.get("registration_link") or "")
        if url_a and url_b and url_a == url_b:
            return "duplicate", "L1 exact canonical url", 100
        if reg_a and reg_b and reg_a == reg_b:
            return "duplicate", "L1 exact registration_link", 100
        if (url_a and reg_b and url_a == reg_b) or (reg_a and url_b and reg_a == url_b):
            return "duplicate", "L1 exact url/registration_link", 100
        host_of = lambda lnk: (lnk or "").split("/", 1)[0].split("?", 1)[0]
        src_a = (a.get("source") or a.get("source_name") or "").strip().lower()
        src_b = (b.get("source") or b.get("source_name") or "").strip().lower()
        sid_a = str(a.get("source_id") or "").strip()
        sid_b = str(b.get("source_id") or "").strip()
        if src_a and src_a != "unknown" and src_a == src_b and sid_a and sid_a == sid_b and not sid_a.startswith(f"{src_a}_row_"):
            hua, hub = host_of(url_a), host_of(url_b)
            hra, hrb = host_of(reg_a), host_of(reg_b)
            if not ((hua and hub and hua != hub) or (not (hua and hub) and hra and hrb and hra != hrb)):
                return "duplicate", "L1a exact (source, source_id)", 100
        title_a, title_b = a.get("title") or "", b.get("title") or ""
        for la, lb in ((url_a, url_b), (reg_a, reg_b)):
            ida, idb = cls.trailing_id(la), cls.trailing_id(lb)
            if ida and ida == idb and host_of(la) == host_of(lb) and cls.title_similarity(title_a, title_b) >= 60:
                return "duplicate", "L1b same source ID in URL", 100
        score = cls.title_similarity(title_a, title_b)
        da, db = cls.parse_date(a.get("start_date", "")), cls.parse_date(b.get("start_date", ""))
        date_ok = da is not None and db is not None and abs((da - db).days) <= cls.MAX_DATE_DIFF_DAYS
        loc_a = a.get("location") or (a.get("mode") if str(a.get("mode") or "").strip().lower() in {"online", "virtual"} else "")
        loc_b = b.get("location") or (b.get("mode") if str(b.get("mode") or "").strip().lower() in {"online", "virtual"} else "")
        loc_ok = cls.same_location(loc_a, loc_b)
        oa = " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", (a.get("organizer") or a.get("organization") or "").lower()).split() if w not in cls.ORG_STOPWORDS)
        ob = " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", (b.get("organizer") or b.get("organization") or "").lower()).split() if w not in cls.ORG_STOPWORDS)
        if oa and ob and cls._token_sort_ratio(oa, ob) < cls.ORG_MIN_SIM:
            return "not_duplicate", "organizer mismatch", score
        date_close = da is not None and db is not None and abs((da - db).days) <= cls.UNCERTAIN_DATE_DAYS
        if score >= title_threshold and date_ok and loc_ok:
            return "duplicate", f"L2 title={score:.0f} date_ok loc_ok", score
        if score >= cls.UNCERTAIN_THRESHOLD and date_close:
            return "uncertain", f"title={score:.0f} date_ok={date_ok} loc_ok={loc_ok}", score
        return "not_duplicate", f"title={score:.0f} date_ok={date_ok} loc_ok={loc_ok}", score


def _load_dedup_module():
    dedup_path = Path(__file__).resolve().parents[2] / "modules" / "2.4-dedup" / "dedup.py"
    if not dedup_path.is_file():
        return _FallbackDedup
    try:
        spec = importlib.util.spec_from_file_location("module_2_4_dedup", dedup_path)
        if spec is None or spec.loader is None:
            return _FallbackDedup
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return _FallbackDedup


_dedup = _load_dedup_module()

_TERMINAL_STATUSES = {"cancelled", "canceled", "ended", "expired", "completed", "archived"}
_MATERIAL_FIELDS = (
    "title",
    "organization_id",
    "start_date",
    "end_date",
    "registration_deadline",
    "location",
    "mode",
    "prize",
    "description",
    "registration_url",
    "state",
    "institution_id",
    "eligibility",
)
>>>>>>> origin/develop


def _find_event(db: Session, event_id: int) -> Hackathon:
    event = db.get(Hackathon, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


<<<<<<< HEAD
def with_attribution(db, records):
    """Read API provenance from existing version history in one batch query."""
=======
CONTACT_FIELDS = ("name", "designation", "email", "phone")


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _field_provenance(entry, contact):
    """Source URL and verification time of one contact field, if recorded."""
    source_url = verified_at = None
    if isinstance(entry, dict):
        source_url = entry.get("source_url") or entry.get("url")
        verified_at = entry.get("verified_at")
    elif isinstance(entry, str):
        source_url = entry
    verified_at = verified_at or contact.verified_at
    if source_url is None and verified_at is None:
        return None
    return {"source_url": source_url, "verified_at": _iso(verified_at)}


def _contact_payload(contact):
    """Organizer contact fields with provenance; missing values stay "unknown", never guessed."""
    provenance = contact.field_provenance if isinstance(contact.field_provenance, dict) else {}
    payload = {}
    for field in CONTACT_FIELDS:
        value = getattr(contact, field, None)
        known = isinstance(value, str) and value.strip() != ""
        payload[field] = {
            "value": value.strip() if known else "unknown",
            "provenance": _field_provenance(provenance.get(field), contact) if known else None,
        }
    return payload


def with_contacts(db, records):
    """Attach the public organizer contact (HAC-02) to each event in one batch query."""
    for record in records:
        record.organizer_contact = None
    try:
        from app.models.contact import Contact  # added by INT-01; absent until it is merged
    except ImportError:
        return records
    by_id = {record.id: record for record in records}
    rows = db.scalars(
        select(Contact)
        .where(Contact.hackathon_id.in_(list(by_id)), Contact.visibility == "public")
        .order_by(Contact.verified_at.desc().nulls_last(), Contact.created_at.desc())
    ).all()
    for contact in rows:
        record = by_id[contact.hackathon_id]
        if record.organizer_contact is None:
            record.organizer_contact = _contact_payload(contact)
    return records


def with_attribution(db, records):
    """Read API provenance and lifecycle metadata from existing version history in one batch query."""
>>>>>>> origin/develop
    if not records:
        return records
    by_id = {record.id: record for record in records}
    for record in records:
        record.acquisition = None
<<<<<<< HEAD
    versions = db.scalars(select(EventVersion).where(
        EventVersion.hackathon_id.in_(by_id)).order_by(EventVersion.version_number.desc())).all()
=======
        if not hasattr(record, "lifecycle_state"):
            record.lifecycle_state = None
        record.first_seen = None
        record.last_seen = None
        record.source_id = None
    seen_snapshot: set[int] = set()
    versions = db.scalars(
        select(EventVersion)
        .where(EventVersion.hackathon_id.in_(by_id))
        .order_by(EventVersion.version_number.desc(), EventVersion.created_at.desc())
    ).all()
>>>>>>> origin/develop
    for version in versions:
        record = by_id[version.hackathon_id]
        evidence = (version.changes or {}).get('acquisition')
        if record.acquisition is None and evidence:
            # Raw API payload and internal review attestations remain in version history.
            record.acquisition = {key: value for key, value in evidence.items()
                                  if key not in {'raw_record', 'verified_fields'}}
<<<<<<< HEAD
    return records
=======
        if version.hackathon_id not in seen_snapshot:
            seen_snapshot.add(version.hackathon_id)
            snap = version.snapshot if isinstance(version.snapshot, dict) else {}
            if snap:
                if "lifecycle_state" in snap and snap["lifecycle_state"] is not None:
                    record.lifecycle_state = snap["lifecycle_state"]
                record.first_seen = snap.get("first_seen")
                record.last_seen = snap.get("last_seen")
                record.source_id = snap.get("source_id")
    return with_contacts(db, records)
>>>>>>> origin/develop


def _event_values(db: Session, event: EventCreate) -> dict:
    if event.organization_id is not None:
        organization = db.get(Organization, event.organization_id)
    else:
        organization = db.scalar(select(Organization).where(Organization.name == event.organization))
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found. Create the organization first.")
    if event.institution_id is not None and db.get(Institution, event.institution_id) is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    values = event.model_dump(exclude={"organization", "organization_id"})
    values["organization_id"] = organization.id
    values["url"] = str(event.url) if event.url is not None else None
    values["registration_url"] = str(event.registration_url) if event.registration_url is not None else None
    return values


def get_events(db: Session):
    with database_operation(db):
        return with_attribution(db, db.scalars(select(Hackathon).order_by(Hackathon.id)).all())


def get_event_page(db: Session, query: EventListParams):
    """Count the filtered set, then fetch only the requested page in stable ID order."""
    page = query.page if query.page is not None else 1
    page_size = query.page_size if query.page_size is not None else 10
    filters = []
    if query.state is not None:
        filters.append(func.lower(Hackathon.state) == query.state.lower())
    if query.institution_id is not None:
        filters.append(Hackathon.institution_id == query.institution_id)
    if query.q is not None:
        filters.append(or_(Hackathon.title.icontains(query.q, autoescape=True),
                           Hackathon.description.icontains(query.q, autoescape=True)))
    if query.location is not None:
        filters.append(Hackathon.location.icontains(query.location, autoescape=True))
    if query.mode is not None:
        filters.append(Hackathon.mode.icontains(query.mode, autoescape=True))
    if query.organization_id is not None:
        filters.append(Hackathon.organization_id == query.organization_id)
<<<<<<< HEAD
=======

    # --- BAC-02 / HAC-01: v4.1 filters (columns are added by INT-01) ---
    if query.category is not None:
        filters.append(Hackathon.category == query.category)
    if query.lifecycle_state is not None:
        filters.append(Hackathon.lifecycle_state == query.lifecycle_state)
    for tag in query.tags or []:
        # `tags` is a JSON list. Match the quoted tag inside its JSON text; this works
        # on PostgreSQL and SQLite, matches whole tags only and ignores case.
        filters.append(cast(Hackathon.tags, Text).icontains(
            json.dumps(tag, ensure_ascii=False), autoescape=True))
    if query.country is not None:
        filters.append(func.lower(Hackathon.country) == query.country.lower())
    if query.region is not None:
        filters.append(func.lower(Hackathon.state) == query.region.lower())
    if query.city is not None:
        filters.append(func.lower(Hackathon.city) == query.city.lower())

>>>>>>> origin/develop
    # Event datetime columns use UTC-naive storage. Compare complete calendar
    # day boundaries without truncating the column, so its index remains usable.
    # time.max also handles date.max without overflowing to the following day.
    if query.start_from is not None:
        filters.append(Hackathon.start_date >= datetime.combine(query.start_from, time.min))
    if query.start_to is not None:
        filters.append(Hackathon.start_date <= datetime.combine(query.start_to, time.max))

    if query.deadline_from is not None:
        filters.append(Hackathon.registration_deadline >= datetime.combine(query.deadline_from, time.min))
    if query.deadline_to is not None:
        filters.append(Hackathon.registration_deadline <= datetime.combine(query.deadline_to, time.max))
    if query.period is not None:
        boundary = datetime.now(timezone.utc).replace(tzinfo=None)
        event_end = func.coalesce(Hackathon.end_date, Hackathon.start_date)
        filters.append(event_end >= boundary if query.period == 'upcoming' else event_end < boundary)
    column = {'id': Hackathon.id, 'title': Hackathon.title,
              'start_date': Hackathon.start_date, 'deadline': Hackathon.registration_deadline}[query.sort or 'id']
    ordering = [column.asc().nulls_last(), Hackathon.id.asc()] if query.sort != 'id' else [Hackathon.id.asc()]

    # Reuse exactly the same predicates for the count and page. Autoescape treats
    # %, _ and the escape character as literal text, not client-supplied wildcards.
    with database_operation(db):
        total = db.scalar(select(func.count()).select_from(Hackathon).where(*filters))
        items = db.scalars(
            select(Hackathon)
            .where(*filters)
            .order_by(*ordering)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return {"data": with_attribution(db, items), "total": total, "page": page, "page_size": page_size}


def get_event(db: Session, event_id: int):
    with database_operation(db):
        return with_attribution(db, [_find_event(db, event_id)])[0]


def create_event(db: Session, event: EventCreate):
    with database_operation(db):
        record = Hackathon(**_event_values(db, event))
        db.add(record)
        db.commit()
        db.refresh(record)
        return record


def update_event(db: Session, event_id: int, event: EventCreate):
    with database_operation(db):
        record = _find_event(db, event_id)
        for key, value in _event_values(db, event).items():
            setattr(record, key, value)
        db.commit()
        db.refresh(record)
        return record


def delete_event(db: Session, event_id: int):
    with database_operation(db, "Event has related records and cannot be deleted"):
        record = _find_event(db, event_id)
        for model in (EventVersion, Prediction, SavedItem, EmailDelivery, DiscoveryEvent, DiscoveryEvidence, Announcement):
            if db.scalar(select(model.id).where(model.hackathon_id == event_id).limit(1)) is not None:
                raise HTTPException(status_code=409, detail="Event has related records and cannot be deleted")
        db.delete(record)
        db.commit()
        return True
<<<<<<< HEAD
=======


def _normalize_dt(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    except ValueError:
        iso = _dedup.to_iso(text)
        if iso:
            return datetime.combine(date.fromisoformat(iso), time.min)
        raise ValueError(f"Invalid date/datetime value: {value}") from None


def _serialize_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _link_host(norm_link: str) -> str:
    return (norm_link or "").split("/", 1)[0].split("?", 1)[0]


def _resolve_organization(db: Session, org_name: str | None, org_id: int | None):
    if org_id is not None:
        organization = db.get(Organization, org_id)
        if organization is None:
            raise HTTPException(status_code=404, detail="Organization not found. Create the organization first.")
        return organization.id, organization.name
    cleaned = (org_name or "").strip()
    if not cleaned:
        return None, ""
    organization = db.scalar(select(Organization).where(Organization.name == cleaned))
    if organization is None:
        organization = Organization(name=cleaned)
        db.add(organization)
        db.flush()
    return organization.id, organization.name


def _normalize_incoming(db: Session, event: EventCreate | dict) -> dict:
    if isinstance(event, EventCreate):
        raw = event.model_dump()
        raw["url"] = str(event.url) if event.url is not None else None
        raw["registration_url"] = str(event.registration_url) if event.registration_url is not None else None
        raw["source_id"] = getattr(event, "source_id", None)
        raw["status"] = getattr(event, "status", None)
    elif isinstance(event, dict):
        raw = dict(event)
    else:
        raise ValueError("Incoming event must be an EventCreate instance or dict")

    title = str(raw.get("title") or "").strip()
    if not title:
        raise ValueError("Incoming event title is required")

    org_id = raw.get("organization_id")
    org_name = raw.get("organization") or raw.get("organizer")
    resolved_org_id, resolved_org_name = _resolve_organization(db, org_name, org_id)

    institution_id = raw.get("institution_id")
    if institution_id is not None and db.get(Institution, institution_id) is None:
        raise HTTPException(status_code=404, detail="Institution not found")

    start_date = _normalize_dt(raw.get("start_date"))
    end_date = _normalize_dt(raw.get("end_date"))
    if start_date and end_date and end_date < start_date:
        raise ValueError("end_date must not precede start_date")

    url_val = raw.get("url") or raw.get("source_url")
    reg_val = raw.get("registration_url") or raw.get("registration_link")
    source_val = raw.get("source") or raw.get("source_name")
    source_id_val = raw.get("source_id")
    status_val = raw.get("status")

    fields = {
        "title": title,
        "organization_id": resolved_org_id,
        "start_date": start_date,
        "end_date": end_date,
        "registration_deadline": _normalize_dt(raw.get("registration_deadline")),
        "location": str(raw["location"]).strip() if raw.get("location") is not None else None,
        "mode": str(raw["mode"]).strip() if raw.get("mode") is not None else None,
        "prize": str(raw["prize"]).strip() if raw.get("prize") is not None else None,
        "description": str(raw["description"]).strip() if raw.get("description") is not None else None,
        "url": str(url_val).strip() if url_val is not None and str(url_val).strip() else None,
        "registration_url": str(reg_val).strip() if reg_val is not None and str(reg_val).strip() else None,
        "source": str(source_val).strip() if source_val is not None and str(source_val).strip() else None,
        "scraped_at": _normalize_dt(raw.get("scraped_at")),
        "state": str(raw["state"]).strip() if raw.get("state") is not None else None,
        "institution_id": institution_id,
        "eligibility": str(raw["eligibility"]).strip() if raw.get("eligibility") is not None else None,
    }
    return {
        "fields": fields,
        "organization_name": resolved_org_name,
        "source_id": str(source_id_val).strip() if source_id_val is not None and str(source_id_val).strip() else "",
        "status": str(status_val).strip() if status_val is not None and str(status_val).strip() else "",
        "first_seen": _normalize_dt(raw.get("first_seen")),
        "last_seen": _normalize_dt(raw.get("last_seen")),
    }


def _collect_source_ids(existing: list | None, source: str | None, source_id: str | None) -> list[str]:
    result = list(dict.fromkeys(str(item) for item in (existing or []) if item))
    sid = (source_id or "").strip()
    src = (source or "").strip().lower()
    if sid:
        key = f"{src}:{sid}" if src else sid
        if key not in result:
            result.append(key)
    return result


def _extract_source_pairs(meta: dict, fallback_source: str | None) -> set[tuple[str, str]]:
    pairs = set()
    for entry in meta.get("source_ids") or []:
        if isinstance(entry, dict):
            src = str(entry.get("source") or "").strip().lower()
            sid = str(entry.get("source_id") or "").strip()
            if src and sid:
                pairs.add((src, sid))
        elif isinstance(entry, str) and ":" in entry:
            src, sid = entry.split(":", 1)
            if src.strip() and sid.strip():
                pairs.add((src.strip().lower(), sid.strip()))
    snap_src = str(meta.get("source") or fallback_source or "").strip().lower()
    snap_sid = str(meta.get("source_id") or "").strip()
    if snap_src and snap_sid:
        pairs.add((snap_src, snap_sid))
    return pairs


def _collect_canonical_urls(existing: list | None, *urls: str | None) -> list[str]:
    result = []
    seen = set()
    for item in list(existing or []) + list(urls):
        norm = _dedup.normalize_link(item or "")
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def _latest_versions_map(db: Session, hackathon_ids: list[int] | None = None) -> dict[int, EventVersion]:
    stmt = select(EventVersion).order_by(
        EventVersion.hackathon_id.asc(),
        EventVersion.version_number.desc(),
        EventVersion.created_at.desc(),
    )
    if hackathon_ids is not None:
        if not hackathon_ids:
            return {}
        stmt = stmt.where(EventVersion.hackathon_id.in_(hackathon_ids))
    latest: dict[int, EventVersion] = {}
    for version in db.scalars(stmt):
        if version.hackathon_id not in latest:
            latest[version.hackathon_id] = version
    return latest


def _hackathon_to_dedup_record(row: Hackathon, meta: dict | None = None) -> dict:
    info = meta or {}
    org_name = row.organization.name if row.organization is not None else info.get("organization") or ""
    return {
        "title": row.title or "",
        "organizer": org_name,
        "organization": org_name,
        "start_date": row.start_date.date().isoformat() if row.start_date else "",
        "end_date": row.end_date.date().isoformat() if row.end_date else "",
        "location": row.location or "",
        "mode": row.mode or "",
        "url": row.url or "",
        "source_url": row.url or "",
        "registration_url": row.registration_url or "",
        "registration_link": row.registration_url or "",
        "source": row.source or "",
        "source_id": info.get("source_id") or "",
    }


def _incoming_to_dedup_record(norm: dict) -> dict:
    fields = norm["fields"]
    return {
        "title": fields["title"],
        "organizer": norm["organization_name"],
        "organization": norm["organization_name"],
        "start_date": fields["start_date"].date().isoformat() if fields["start_date"] else "",
        "end_date": fields["end_date"].date().isoformat() if fields["end_date"] else "",
        "location": fields["location"] or "",
        "mode": fields["mode"] or "",
        "url": fields["url"] or "",
        "source_url": fields["url"] or "",
        "registration_url": fields["registration_url"] or "",
        "registration_link": fields["registration_url"] or "",
        "source": fields["source"] or "",
        "source_id": norm["source_id"],
    }


def _build_snapshot(
    record: Hackathon,
    *,
    org_name: str,
    source_id: str,
    status: str,
    first_seen: datetime,
    last_seen: datetime,
    source_ids: list[str],
    canonical_urls: list[str],
    lifecycle_state: str,
) -> dict:
    snap = {
        column.name: _serialize_value(getattr(record, column.name))
        for column in Hackathon.__table__.columns
    }
    snap.update(
        {
            "organization": org_name or None,
            "source_id": source_id or None,
            "status": status or None,
            "first_seen": first_seen.isoformat(),
            "last_seen": last_seen.isoformat(),
            "source_ids": list(source_ids),
            "canonical_urls": list(canonical_urls),
            "lifecycle_state": lifecycle_state,
        }
    )
    return snap


def _find_matching_hackathon(
    db: Session,
    norm: dict,
    inc_rec: dict,
    existing_rows: list[Hackathon],
    latest_versions: dict[int, EventVersion],
) -> tuple[Hackathon | None, str]:
    fields = norm["fields"]
    for candidate_url in (fields["url"], fields["registration_url"]):
        if not candidate_url:
            continue
        alias_id = merged_alias_id(db, candidate_url)
        if alias_id is not None:
            retained = db.get(Hackathon, alias_id)
            if retained is not None:
                retained_ver = latest_versions.get(retained.id)
                retained_rec = _hackathon_to_dedup_record(
                    retained, retained_ver.snapshot if retained_ver else None
                )
                if not _dedup.has_edition_conflict(retained_rec, inc_rec):
                    return retained, "merged_alias_id"

    inc_urls = {
        u
        for u in (
            _dedup.normalize_link(fields["url"] or ""),
            _dedup.normalize_link(fields["registration_url"] or ""),
        )
        if u
    }
    inc_src = (fields["source"] or "").strip().lower()
    inc_sid = norm["source_id"]
    inc_url_host = _link_host(_dedup.normalize_link(fields["url"] or ""))
    inc_reg_host = _link_host(_dedup.normalize_link(fields["registration_url"] or ""))

    best_fuzzy: tuple[float, Hackathon, str] | None = None
    for row in existing_rows:
        ver = latest_versions.get(row.id)
        meta = dict(ver.snapshot or {}) if ver and isinstance(ver.snapshot, dict) else {}
        row_rec = _hackathon_to_dedup_record(row, meta)

        # Edition boundary guards always run before URL, source_id, or fuzzy matching.
        if _dedup.has_edition_conflict(row_rec, inc_rec):
            continue

        row_urls = {
            u
            for u in (
                [_dedup.normalize_link(row.url or ""), _dedup.normalize_link(row.registration_url or "")]
                + [_dedup.normalize_link(c) for c in (meta.get("canonical_urls") or [])]
            )
            if u
        }
        if inc_urls and (inc_urls & row_urls):
            return row, "canonical_url"

        if inc_src and inc_sid and (inc_src, inc_sid) in _extract_source_pairs(meta, row.source):
            row_url_host = _link_host(_dedup.normalize_link(row.url or ""))
            row_reg_host = _link_host(_dedup.normalize_link(row.registration_url or ""))
            hosts_conflict = bool(
                (inc_url_host and row_url_host and inc_url_host != row_url_host)
                or (
                    not (inc_url_host and row_url_host)
                    and inc_reg_host
                    and row_reg_host
                    and inc_reg_host != row_reg_host
                )
            )
            if not hosts_conflict:
                return row, "source_id"

        label, reason, score = _dedup.compare(row_rec, inc_rec)
        if label == "duplicate":
            if best_fuzzy is None or score > best_fuzzy[0]:
                best_fuzzy = (score, row, reason)

    if best_fuzzy is not None:
        return best_fuzzy[1], best_fuzzy[2]
    return None, "new"


def _ingest_single(
    db: Session,
    event: EventCreate | dict,
    *,
    now: datetime | None,
    existing_rows: list[Hackathon],
    latest_versions: dict[int, EventVersion],
) -> dict:
    norm = _normalize_incoming(db, event)
    fields = norm["fields"]
    inc_rec = _incoming_to_dedup_record(norm)
    reference_now = _normalize_dt(now) if now is not None else datetime.now(timezone.utc).replace(tzinfo=None)
    observed = _normalize_dt(now) if now is not None else (fields["scraped_at"] or reference_now)

    match, matched_by = _find_matching_hackathon(db, norm, inc_rec, existing_rows, latest_versions)
    if match is None:
        record = Hackathon(**fields)
        db.add(record)
        db.flush()

        first_seen = norm["first_seen"] or observed
        last_seen = norm["last_seen"] or observed
        boundary = record.end_date or record.start_date
        is_ended = (
            (boundary is not None and boundary < reference_now)
            or (norm["status"].lower() in _TERMINAL_STATUSES)
        )
        lifecycle_state = "archived" if is_ended else "active"
        source_ids = _collect_source_ids([], fields["source"], norm["source_id"])
        canonical_urls = _collect_canonical_urls([], fields["url"], fields["registration_url"])
        snap = _build_snapshot(
            record,
            org_name=norm["organization_name"],
            source_id=norm["source_id"],
            status=norm["status"],
            first_seen=first_seen,
            last_seen=last_seen,
            source_ids=source_ids,
            canonical_urls=canonical_urls,
            lifecycle_state=lifecycle_state,
        )
        diff = {
            field: {"before": None, "after": snap[field]}
            for field in _MATERIAL_FIELDS
            if snap.get(field) is not None
        }
        version = EventVersion(
            hackathon_id=record.id,
            version_number=1,
            title=record.title,
            description=(record.description or "")[:1000],
            snapshot=snap,
            changes={
                "action": "created",
                "changed_fields": list(diff.keys()),
                "diff": diff,
                "matched_by": "new",
            },
            created_at=observed,
        )
        db.add(version)
        db.flush()
        existing_rows.append(record)
        latest_versions[record.id] = version
        return {
            "action": "inserted",
            "outcome": "inserted",
            "event": record,
            "event_id": record.id,
            "changed_fields": list(diff.keys()),
            "diff": diff,
            "reason": "new",
            "lifecycle_state": lifecycle_state,
            "version_number": 1,
        }

    latest_ver = latest_versions.get(match.id)
    meta = dict(latest_ver.snapshot or {}) if latest_ver and isinstance(latest_ver.snapshot, dict) else {}
    existing_first_seen = _normalize_dt(meta.get("first_seen")) or match.scraped_at or observed
    existing_last_seen = _normalize_dt(meta.get("last_seen")) or existing_first_seen
    existing_lifecycle = meta.get("lifecycle_state") or "active"
    existing_status = str(meta.get("status") or "").strip()
    existing_source_ids = list(meta.get("source_ids") or _collect_source_ids([], match.source, meta.get("source_id")))
    existing_canonical_urls = list(
        meta.get("canonical_urls") or _collect_canonical_urls([], match.url, match.registration_url)
    )

    inc_scraped = fields["scraped_at"]
    if inc_scraped is not None and match.scraped_at is not None and inc_scraped < match.scraped_at:
        if now is not None and observed > existing_last_seen and latest_ver is not None:
            meta["last_seen"] = observed.isoformat()
            latest_ver.snapshot = meta
            flag_modified(latest_ver, "snapshot")
            db.flush()
        return {
            "action": "unchanged",
            "outcome": "unchanged",
            "event": match,
            "event_id": match.id,
            "changed_fields": [],
            "diff": {},
            "reason": "stale_observation",
            "lifecycle_state": existing_lifecycle,
            "version_number": latest_ver.version_number if latest_ver else 0,
        }

    diff: dict[str, dict] = {}
    for field in _MATERIAL_FIELDS:
        new_val = fields[field]
        old_val = getattr(match, field)
        if new_val is not None and (not isinstance(new_val, str) or new_val != "") and new_val != old_val:
            if field == "registration_url" and old_val and _dedup.normalize_link(new_val) == _dedup.normalize_link(old_val):
                continue
            diff[field] = {
                "before": _serialize_value(old_val),
                "after": _serialize_value(new_val),
            }
            setattr(match, field, new_val)

    # Update primary source/url only when filling absent values or refreshed by the same source;
    # secondary sources are tracked via source_ids and canonical_urls without flip-flopping.
    same_or_empty_source = (
        not match.source
        or not fields["source"]
        or match.source.strip().lower() == fields["source"].strip().lower()
    )
    if fields["source"] and not match.source:
        diff["source"] = {"before": None, "after": fields["source"]}
        match.source = fields["source"]
    if fields["url"] and (
        not match.url
        or (
            same_or_empty_source
            and _dedup.normalize_link(fields["url"]) != _dedup.normalize_link(match.url)
        )
    ):
        diff["url"] = {"before": match.url, "after": fields["url"]}
        match.url = fields["url"]

    new_status = norm["status"] or existing_status
    if norm["status"] and norm["status"] != existing_status:
        diff["status"] = {"before": existing_status or None, "after": norm["status"]}

    if inc_scraped is not None and (match.scraped_at is None or inc_scraped > match.scraped_at):
        match.scraped_at = inc_scraped

    new_last_seen = max(existing_last_seen, norm["last_seen"] or observed)
    new_source_ids = _collect_source_ids(existing_source_ids, fields["source"], norm["source_id"])
    new_canonical_urls = _collect_canonical_urls(
        existing_canonical_urls, fields["url"], fields["registration_url"]
    )
    org_name = norm["organization_name"] or (match.organization.name if match.organization else "")
    source_id_for_snap = norm["source_id"] or str(meta.get("source_id") or "")

    snap = _build_snapshot(
        match,
        org_name=org_name,
        source_id=source_id_for_snap,
        status=new_status,
        first_seen=existing_first_seen,
        last_seen=new_last_seen,
        source_ids=new_source_ids,
        canonical_urls=new_canonical_urls,
        lifecycle_state=existing_lifecycle,
    )

    if diff or latest_ver is None:
        next_ver_num = (latest_ver.version_number if latest_ver else 0) + 1
        version = EventVersion(
            hackathon_id=match.id,
            version_number=next_ver_num,
            title=match.title,
            description=(match.description or "")[:1000],
            snapshot=snap,
            changes={
                "action": "updated" if latest_ver is not None else "created",
                "changed_fields": list(diff.keys()),
                "diff": diff,
                "matched_by": matched_by,
            },
            created_at=observed,
        )
        db.add(version)
        db.flush()
        latest_versions[match.id] = version
        return {
            "action": "updated",
            "outcome": "updated",
            "event": match,
            "event_id": match.id,
            "changed_fields": list(diff.keys()),
            "diff": diff,
            "reason": matched_by,
            "lifecycle_state": existing_lifecycle,
            "version_number": next_ver_num,
        }

    latest_ver.snapshot = snap
    flag_modified(latest_ver, "snapshot")
    db.flush()
    return {
        "action": "unchanged",
        "outcome": "unchanged",
        "event": match,
        "event_id": match.id,
        "changed_fields": [],
        "diff": {},
        "reason": matched_by,
        "lifecycle_state": existing_lifecycle,
        "version_number": latest_ver.version_number,
    }


def ingest_event(
    db: Session,
    event: EventCreate | dict,
    *,
    now: datetime | None = None,
    commit: bool = True,
) -> dict:
    """Ingest a single event using multi-key deduplication and versioned change tracking."""
    with database_operation(db):
        existing_rows = db.scalars(select(Hackathon).order_by(Hackathon.id)).all()
        latest_versions = _latest_versions_map(db, [row.id for row in existing_rows])
        outcome = _ingest_single(
            db,
            event,
            now=now,
            existing_rows=existing_rows,
            latest_versions=latest_versions,
        )
        if commit:
            db.commit()
            db.refresh(outcome["event"])
        with_attribution(db, [outcome["event"]])
        return outcome


def archive_ended_events(
    db: Session,
    now: datetime | None = None,
    *,
    commit: bool = True,
) -> dict:
    """Transition ended or cancelled active events to lifecycle_state='archived'."""
    reference_now = _normalize_dt(now) if now is not None else datetime.now(timezone.utc).replace(tzinfo=None)
    with database_operation(db):
        rows = db.scalars(select(Hackathon).order_by(Hackathon.id)).all()
        latest_versions = _latest_versions_map(db, [row.id for row in rows])
        archived_ids: list[int] = []
        already_archived = 0

        for row in rows:
            latest_ver = latest_versions.get(row.id)
            meta = dict(latest_ver.snapshot or {}) if latest_ver and isinstance(latest_ver.snapshot, dict) else {}
            lifecycle_state = meta.get("lifecycle_state") or "active"
            if lifecycle_state == "archived":
                already_archived += 1
                continue

            status_val = str(meta.get("status") or "").strip().lower()
            boundary = row.end_date or row.start_date
            date_passed = boundary is not None and boundary < reference_now
            status_ended = status_val in _TERMINAL_STATUSES
            if not (date_passed or status_ended):
                continue

            first_seen = _normalize_dt(meta.get("first_seen")) or row.scraped_at or reference_now
            last_seen = _normalize_dt(meta.get("last_seen")) or first_seen
            source_ids = list(meta.get("source_ids") or _collect_source_ids([], row.source, meta.get("source_id")))
            canonical_urls = list(
                meta.get("canonical_urls") or _collect_canonical_urls([], row.url, row.registration_url)
            )
            org_name = row.organization.name if row.organization is not None else str(meta.get("organization") or "")
            snap = _build_snapshot(
                row,
                org_name=org_name,
                source_id=str(meta.get("source_id") or ""),
                status=str(meta.get("status") or ""),
                first_seen=first_seen,
                last_seen=last_seen,
                source_ids=source_ids,
                canonical_urls=canonical_urls,
                lifecycle_state="archived",
            )
            reason = "status_cancelled_or_ended" if status_ended else "end_date_passed"
            next_ver_num = (latest_ver.version_number if latest_ver else 0) + 1
            version = EventVersion(
                hackathon_id=row.id,
                version_number=next_ver_num,
                title=row.title,
                description=(row.description or "")[:1000],
                snapshot=snap,
                changes={
                    "action": "archived",
                    "changed_fields": ["lifecycle_state"],
                    "diff": {"lifecycle_state": {"before": lifecycle_state, "after": "archived"}},
                    "reason": reason,
                    "archived_at": reference_now.isoformat(),
                },
                created_at=reference_now,
            )
            db.add(version)
            archived_ids.append(row.id)

        db.flush()
        if commit:
            db.commit()
        return {
            "archived": len(archived_ids),
            "archived_ids": archived_ids,
            "already_archived": already_archived,
        }


def ingest_events(
    db: Session,
    events: list[EventCreate | dict],
    *,
    now: datetime | None = None,
    auto_archive: bool = True,
    commit: bool = True,
) -> dict:
    """Ingest a batch of events with multi-key deduplication, version diffs, and optional auto-archiving."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    with database_operation(db):
        existing_rows = db.scalars(select(Hackathon).order_by(Hackathon.id)).all()
        latest_versions = _latest_versions_map(db, [row.id for row in existing_rows])

        inserted = 0
        updated = 0
        unchanged = 0
        outcomes = []
        seen_events: dict[int, Hackathon] = {}

        for index, item in enumerate(events):
            outcome = _ingest_single(
                db,
                item,
                now=now,
                existing_rows=existing_rows,
                latest_versions=latest_versions,
            )
            action = outcome["action"]
            if action == "inserted":
                inserted += 1
            elif action == "updated":
                updated += 1
            else:
                unchanged += 1

            record = outcome["event"]
            seen_events[record.id] = record
            outcomes.append(
                {
                    "index": index,
                    "action": action,
                    "outcome": action,
                    "event_id": record.id,
                    "title": record.title,
                    "changed_fields": outcome["changed_fields"],
                    "diff": outcome["diff"],
                    "reason": outcome["reason"],
                    "lifecycle_state": outcome["lifecycle_state"],
                    "version_number": outcome["version_number"],
                }
            )

        if auto_archive:
            archive_ended_events(db, now=now, commit=False)

        result_events = list(seen_events.values())
        if commit:
            db.commit()
            for record in result_events:
                db.refresh(record)
        else:
            db.flush()

        with_attribution(db, result_events)

        return {
            "inserted": inserted,
            "updated": updated,
            "unchanged": unchanged,
            "events": result_events,
            "outcomes": outcomes,
        }


def get_event_history(db: Session, event_id: int) -> dict:
    """Return provenance timestamps, lifecycle state, and ordered version diffs for an event."""
    with database_operation(db):
        event = _find_event(db, event_id)
        versions = db.scalars(
            select(EventVersion)
            .where(EventVersion.hackathon_id == event_id)
            .order_by(EventVersion.version_number.asc(), EventVersion.created_at.asc())
        ).all()

        first_seen = None
        last_seen = None
        lifecycle_state = "active"
        source_ids: list[str] = []
        canonical_urls: list[str] = []
        entries = []

        for ver in versions:
            snap = ver.snapshot if isinstance(ver.snapshot, dict) else {}
            changes = ver.changes if isinstance(ver.changes, dict) else {}

            if first_seen is None:
                first_seen = snap.get("first_seen") or (ver.created_at.isoformat() if ver.created_at else None)
            if snap.get("last_seen"):
                last_seen = snap["last_seen"]
            elif ver.created_at:
                last_seen = ver.created_at.isoformat()
            if snap.get("lifecycle_state"):
                lifecycle_state = snap["lifecycle_state"]
            if snap.get("source_ids") is not None:
                source_ids = list(snap["source_ids"])
            if snap.get("canonical_urls") is not None:
                canonical_urls = list(snap["canonical_urls"])

            changed_fields = list(changes.get("changed_fields") or changes.get("fields") or [])
            diff = dict(changes.get("diff") or {})
            if not diff and isinstance(changes.get("before"), dict) and changed_fields:
                before = changes["before"]
                diff = {
                    field: {"before": before.get(field), "after": snap.get(field)}
                    for field in changed_fields
                }

            entries.append(
                {
                    "version_number": ver.version_number,
                    "action": changes.get("action", "created" if ver.version_number == 1 else "updated"),
                    "changed_fields": changed_fields,
                    "diff": diff,
                    "lifecycle_state": snap.get("lifecycle_state", "active"),
                    "snapshot": ver.snapshot,
                    "created_at": ver.created_at.isoformat() if ver.created_at else None,
                }
            )

        return {
            "event_id": event.id,
            "title": event.title,
            "first_seen": first_seen,
            "last_seen": last_seen,
            "lifecycle_state": lifecycle_state,
            "source_ids": source_ids,
            "canonical_urls": canonical_urls,
            "versions": entries,
        }
>>>>>>> origin/develop
