import json
from datetime import datetime, time, timezone

from fastapi import HTTPException
from sqlalchemy import Text, cast, func, select, or_
from sqlalchemy.orm import Session

from app.models.core import EventVersion, Prediction, SavedItem
from app.models.hackathon import Hackathon
from app.models.email_delivery import EmailDelivery
from app.models.discovery import DiscoveryEvent, DiscoveryEvidence
from app.models.organization import Organization
from app.models.institution import Institution, Announcement
from app.schemas.event import EventCreate, EventListParams
from app.services.database import database_operation


def _find_event(db: Session, event_id: int) -> Hackathon:
    event = db.get(Hackathon, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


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
    """Read API provenance from existing version history in one batch query."""
    if not records:
        return records
    by_id = {record.id: record for record in records}
    for record in records:
        record.acquisition = None
    versions = db.scalars(select(EventVersion).where(
        EventVersion.hackathon_id.in_(by_id)).order_by(EventVersion.version_number.desc())).all()
    for version in versions:
        record = by_id[version.hackathon_id]
        evidence = (version.changes or {}).get('acquisition')
        if record.acquisition is None and evidence:
            # Raw API payload and internal review attestations remain in version history.
            record.acquisition = {key: value for key, value in evidence.items()
                                  if key not in {'raw_record', 'verified_fields'}}
    return with_contacts(db, records)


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