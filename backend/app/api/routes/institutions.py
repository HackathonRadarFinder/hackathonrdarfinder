"""Bounded directory/coverage reads and audited review/import operations."""
from datetime import datetime
from typing import Annotated, Literal
import json
import threading
import time
import uuid
import weakref
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.api.deps import require_admin, require_source_manager, require_reviewer
from app.core.database import get_db
from app.models.core import AuditLog
from app.models.institution import Institution, Announcement
from app.models.hackathon import Hackathon
from app.schemas.event import EventCreate
from app.schemas.institution import DirectoryImport
from app.services.database import database_operation
from app.services.institution_service import import_directory, coverage, verified_event_coverage
from app.services.announcement_review import review
from app.services.institution_publication import public_institution_filters, public_source_url
from app.services.private_college_directory import private_college_page

v1_colleges_router = APIRouter()
v1_ingestion_router = APIRouter()
router = APIRouter(tags=['Institution discovery'])

_CACHE_TTL_SECONDS = 600
_cache_lock = threading.Lock()
_facets_cache: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_total_count_cache: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _cache_engine(db: Session):
    bind = db.get_bind()
    return getattr(bind, 'engine', bind)


def clear_institution_cache() -> None:
    with _cache_lock:
        _facets_cache.clear()
        _total_count_cache.clear()


@v1_colleges_router.get('/coverage')
def public_event_coverage(db: Session = Depends(get_db)):
    with database_operation(db):
        return verified_event_coverage(db)


@v1_colleges_router.get('/facets')
def institution_facets(state: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
                       db: Session = Depends(get_db)):
    """Public, bounded filter choices from the same published rows as /colleges."""
    engine = _cache_engine(db)
    cache_key = (state or '').strip().lower()
    now = time.monotonic()
    with _cache_lock:
        cached = _facets_cache.get(engine, {}).get(cache_key)
        if cached and cached[0] > now:
            return cached[1]

    filters = list(public_institution_filters())
    with database_operation(db):
        states = db.scalars(select(Institution.state).where(*filters)
            .distinct().order_by(Institution.state)).all()
        districts = []
        if state:
            districts = db.scalars(select(Institution.district).where(
                *filters, func.lower(Institution.state) == state.lower(),
                Institution.district.is_not(None), Institution.district != ''
            ).distinct().order_by(Institution.district)).all()
        payload = {'states': states, 'districts': districts}

    with _cache_lock:
        _facets_cache.setdefault(engine, {})[cache_key] = (now + _CACHE_TTL_SECONDS, payload)
    return payload


@v1_colleges_router.get('')
def institutions(q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
                 state: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
                 district: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
                 university: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
                 institution_type: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
                 country: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
                 external_id: Annotated[str | None, Query(min_length=1, max_length=120)] = None,
                 page: Annotated[int, Query(ge=1, le=2147483647)] = 1,
                 page_size: Annotated[int, Query(ge=1, le=100)] = 100,
                 db: Session = Depends(get_db)):
    filters = list(public_institution_filters())
    has_extra_filter = False

    if state:
        filters.append(func.lower(Institution.state) == state.lower())
        has_extra_filter = True
    if district:
        filters.append(func.lower(Institution.district) == district.lower())
        has_extra_filter = True
    if university:
        filters.append(func.lower(Institution.university) == university.lower())
        has_extra_filter = True
    if institution_type:
        category = func.lower(func.trim(Institution.category))
        requested = institution_type.strip().lower()
        if requested == "college":
            filters.append(or_(category == "college", category.like("% college"), category.like("college %")))
        else:
            filters.append(category == requested)
        has_extra_filter = True
    if country:
        filters.append(func.lower(Institution.country) == country.lower())
        has_extra_filter = True
    if external_id:
        filters.append(Institution.external_id == external_id)
        has_extra_filter = True
    if q:
        filters.append(or_(
            Institution.name.icontains(q, autoescape=True),
            Institution.city.icontains(q, autoescape=True),
            Institution.district.icontains(q, autoescape=True),
            Institution.university.icontains(q, autoescape=True),
            Institution.identifier.icontains(q, autoescape=True),
        ))
        has_extra_filter = True

    count_cache_key = (
        (q or '').lower(),
        (state or '').lower(),
        (district or '').lower(),
        (university or '').lower(),
        (institution_type or '').lower(),
        (country or '').lower(),
        external_id or '',
    )
    return institution_page(
        db, filters, page, page_size, count_cache_key=count_cache_key
    )


def institution_page(db, filters, page, page_size, *, private=False, count_cache_key=None):
    engine = _cache_engine(db)
    use_cache = count_cache_key is not None and not private and engine.dialect.name == 'postgresql'
    with database_operation(db):
        rows = db.scalars(select(Institution).where(*filters).order_by(Institution.name, Institution.id)
            .offset((page - 1) * page_size).limit(page_size)).all()
        data = [dict(id=row.id, identifier=row.identifier, name=row.name, state=row.state,
            district=row.district, city=row.city, category=row.category, website=row.website,
            university=row.university,
            country=row.country,
            external_id=row.external_id,
            last_verified_at=row.last_verified_at,
            source_url=public_source_url(row.provenance), hackathons=[]) for row in rows]
        institution_ids = [row.id for row in rows]
        data_by_id = {item['id']: item for item in data}
        linked = db.execute(
            select(Hackathon.id, Hackathon.title, Hackathon.institution_id).join(
                Announcement,
                (Announcement.hackathon_id == Hackathon.id) &
                (Announcement.institution_id == Hackathon.institution_id)
            ).join(
                Institution, Institution.id == Hackathon.institution_id
            ).where(
                Announcement.status == 'approved',
                Hackathon.institution_id.in_(institution_ids),
                *public_institution_filters()
            ).distinct()
        ).all()

        for hackathon_id, hackathon_title, institution_id in linked:
            data_by_id[institution_id]['hackathons'].append({'id': hackathon_id, 'title': hackathon_title})
        if private:
            for item, row in zip(data, rows):
                item['permission_status'] = row.permission_status
                item['provenance'] = row.provenance

        total = None

        if use_cache:
            now = time.monotonic()
            with _cache_lock:
                engine_cache = _total_count_cache.setdefault(engine, {})
                cached = engine_cache.get(count_cache_key)
                total = cached[1] if cached and cached[0] > now else None
            if total is None:
                total = db.scalar(
                    select(func.count()).select_from(Institution).where(*filters)
                )
                with _cache_lock:
                    _total_count_cache.setdefault(engine, {})[count_cache_key] = (
                        now + _CACHE_TTL_SECONDS, total
                    )
        else:
            total = db.scalar(
                select(func.count()).select_from(Institution).where(*filters)
            )

        return dict(data=data, total=total, page=page, page_size=page_size)


@v1_ingestion_router.get('/institutions', dependencies=[Depends(require_admin)])
def private_institutions(response: Response,
                         q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
                         state: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
                         district: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
                         page: Annotated[int, Query(ge=1, le=2147483647)] = 1,
                         page_size: Annotated[int, Query(ge=1, le=100)] = 100,
                         db: Session = Depends(get_db)):
    """Authenticated review only; never changes permission or publication status."""
    response.headers['Cache-Control'] = 'no-store'
    with database_operation(db):
        return private_college_page(db, q=q, state=state, district=district, page=page, page_size=page_size)


@v1_ingestion_router.put('/institutions')
def directory_import(body: DirectoryImport, actor=Depends(require_source_manager), db: Session = Depends(get_db)):
    with database_operation(db):
        try:
            result = import_directory(db, body)
        except ValueError:
            db.rollback()
            raise HTTPException(422, 'Directory update conflicts with verified facts') from None
        db.add(AuditLog(user_id=uuid.UUID(actor.sub), action='institution_directory_imported', entity_type='directory',
            details=json.dumps(dict(provider=body.provider, source_url=body.source_url, counts=result))))
        db.commit()
        clear_institution_cache()
        return result


@v1_ingestion_router.get('/coverage', dependencies=[Depends(require_source_manager)])
def discovery_coverage(db: Session = Depends(get_db)):
    with database_operation(db):
        return coverage(db)


@v1_ingestion_router.get('/announcements', dependencies=[Depends(require_reviewer)])
def announcements(status: Literal['pending', 'approved', 'rejected'] = 'pending',
                  page: Annotated[int, Query(ge=1, le=2147483647)] = 1,
                  db: Session = Depends(get_db)):
    with database_operation(db):
        query = select(Announcement).where(Announcement.status == status)
        rows = db.scalars(query.order_by(Announcement.observed_at.desc(), Announcement.id).offset((page-1)*50).limit(50)).all()
        return dict(data=[dict(id=row.id, institution_id=row.institution_id, status=row.status,
            payload=row.payload, evidence=row.evidence, observed_at=row.observed_at,
            last_seen_at=row.last_seen_at, review_note=row.review_note) for row in rows], page=page,
            total=db.scalar(select(func.count()).select_from(Announcement).where(Announcement.status == status)))


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['approved', 'rejected']
    note: str = Field(min_length=10, max_length=2000)
    event: EventCreate | None = None

    @model_validator(mode='before')
    @classmethod
    def verified_dates(cls, value):
        if value.get('decision') == 'approved':
            event = value.get('event') or {}
            if isinstance(event, dict):
                for field in ('start_date', 'end_date', 'registration_deadline'):
                    raw = event.get(field)
                    if raw:
                        parsed = datetime.fromisoformat(raw.replace('Z', '+00:00')) if isinstance(raw, str) else raw
                        if not isinstance(parsed, datetime) or parsed.tzinfo is None:
                            raise ValueError('Review dates require an explicit timezone; do not invent missing times')
        return value


@v1_ingestion_router.post('/announcements/{candidate_id}/review')
def review_announcement(candidate_id: uuid.UUID, body: ReviewDecision,
                        actor=Depends(require_reviewer), db: Session = Depends(get_db)):
    with database_operation(db):
        return review(db, candidate_id, body, actor)


router.include_router(v1_colleges_router, prefix='/institutions')
router.include_router(v1_colleges_router, prefix='/colleges')
router.add_api_route('/institutions/filters', institution_facets, methods=['GET'], include_in_schema=False)
router.include_router(v1_ingestion_router, prefix='/admin/discovery')