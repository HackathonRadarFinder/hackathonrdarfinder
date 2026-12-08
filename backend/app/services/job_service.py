"""Job/internship ingestion, fresher eligibility, 14-day visibility and discovery queries.

Visibility is evaluated at query time (``status = 'open' AND visible_until > now``), so a
listing leaves the active results at its limit even if no background sweeper has run.
Anything not currently active is the archive and is served only by the archive queries.
"""
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import HTTPException
from sqlalchemy import and_, distinct, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.job import Employer, Job, JobSkill
from app.schemas.job import JobCreate, JobListParams, JobResponse

DISPLAY_WINDOW_DAYS = 14  # JOB-02: never display longer than 14 days after first publication
FRESHER_MAX_EXPERIENCE_YEARS = 1  # minimum experience above this is not a fresher role
SENIOR_LEVELS = frozenset({"senior", "lead", "executive"})
SENIOR_TITLE = re.compile(r"\b(senior|sr\.?|principal|director|vice president|vp|head of)\b", re.IGNORECASE)
TRACKING_PARAMS = re.compile(r"^(utm_.*|gclid|fbclid|ref|source)$", re.IGNORECASE)

# /jobs serves everything except internships; /internships serves internships only.
KIND_TYPES = {
    "jobs": ("job", "apprenticeship", "entry_level"),
    "internships": ("internship",),
}
KIND_LABEL = {"jobs": "Job", "internships": "Internship"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- normalization ----------

def normalize_name(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s+#]", " ", value.casefold())).strip()


def canonicalize_url(value: str | None) -> str | None:
    """Lower-case host, drop fragments, tracking parameters and trailing slashes."""
    if not value:
        return None
    parts = urlsplit(str(value))
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)))
    path = parts.path.rstrip("/") or ""
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))[:500]


# ---------- eligibility and visibility rules ----------

def is_fresher_eligible(title: str, job_type: str, seniority: str | None,
                        experience_min_years: int | None, exception: bool) -> bool:
    """JOB-01: exclude senior-only roles from fresher results unless marked as an exception."""
    if exception:
        return True
    if seniority in SENIOR_LEVELS:
        return False
    if job_type in ("internship", "apprenticeship"):
        return True
    if experience_min_years is not None and experience_min_years > FRESHER_MAX_EXPERIENCE_YEARS:
        return False
    return not (seniority is None and SENIOR_TITLE.search(title))


def compute_visible_until(first_published_at: datetime, closing_date: datetime | None) -> datetime:
    """JOB-02: 14 days from first verified publication, or the earlier known closing date."""
    limit = first_published_at + timedelta(days=DISPLAY_WINDOW_DAYS)
    return min(limit, closing_date) if closing_date is not None else limit


def archive_reason(job: Job, now: datetime) -> str | None:
    if job.status == "closed":
        return "closed"
    return "expired" if job.visible_until <= now else None


def _active_clause(now: datetime):
    return and_(Job.status == "open", Job.visible_until > now)


def _archive_clause(now: datetime, reason: str | None):
    closed, expired = Job.status == "closed", and_(Job.status == "open", Job.visible_until <= now)
    return {"closed": closed, "expired": expired}.get(reason) if reason else or_(closed, expired)


# ---------- ingestion (idempotent upsert) ----------

def _get_or_create_employer(db: Session, name: str, website: str | None) -> Employer:
    key = normalize_name(name)
    employer = db.scalar(select(Employer).where(Employer.normalized_name == key))
    if employer is None:
        employer = Employer(name=name, normalized_name=key, website=website)
        db.add(employer)
        db.flush()
    elif website and not employer.website:
        employer.website = website
    return employer


def _find_existing(db: Session, employer: Employer, payload: JobCreate, canonical: str | None,
                   now: datetime) -> Job | None:
    """Dedupe by requisition ID, canonical URL, then title/location of a still-active listing.

    The title/location fallback only matches listings that are still active, so an employer
    re-posting a role after the earlier posting expired creates a new listing and window.
    """
    if payload.requisition_id:
        found = db.scalar(select(Job).where(
            Job.employer_id == employer.id, Job.requisition_id == payload.requisition_id))
        if found:
            return found
    if canonical:
        found = db.scalar(select(Job).where(Job.canonical_url == canonical))
        if found:
            return found
    location = normalize_name(payload.location) if payload.location else None
    candidates = db.scalars(select(Job).where(
        Job.employer_id == employer.id, func.lower(Job.title) == payload.title.casefold(),
        _active_clause(now))).all()
    for candidate in candidates:
        existing_location = normalize_name(candidate.location) if candidate.location else None
        if existing_location == location:
            return candidate
    return None


_OPTIONAL_FIELDS = (
    "seniority", "location", "country", "remote_mode", "compensation", "eligibility", "description",
    "experience_min_years", "experience_max_years", "requisition_id", "posted_at", "closing_date",
)


def ingest_listing(db: Session, payload: JobCreate, now: datetime | None = None) -> tuple[Job, bool]:
    """Create or update one listing and return (job, created).

    Re-collecting a listing refreshes ``last_checked_at`` and any newly published values but never
    restarts the 14-day window. Values the source omitted do not erase previously known data.
    """
    now = now or utcnow()
    employer = _get_or_create_employer(
        db, payload.employer, str(payload.employer_website) if payload.employer_website else None)
    canonical = canonicalize_url(payload.canonical_url or payload.application_url)
    job = _find_existing(db, employer, payload, canonical, now)
    created = job is None
    if created:
        job = Job(employer_id=employer.id, first_published_at=now, status="open", created_at=now)
        db.add(job)
    job.title = payload.title
    job.job_type = payload.job_type
    job.application_url = str(payload.application_url)
    job.source = payload.source
    job.source_url = str(payload.source_url) if payload.source_url else job.source_url
    job.canonical_url = canonical
    job.fresher_exception = payload.fresher_exception or (job.fresher_exception or False)
    for field in _OPTIONAL_FIELDS:
        value = getattr(payload, field)
        if value is not None:
            setattr(job, field, value)
    if payload.skills:
        job.skill_rows = [JobSkill(skill=skill) for skill in payload.skills]
    job.fresher_eligible = is_fresher_eligible(
        job.title, job.job_type, job.seniority, job.experience_min_years, job.fresher_exception)
    job.visible_until = compute_visible_until(job.first_published_at, job.closing_date)
    job.last_checked_at = now
    job.updated_at = now
    db.commit()
    db.refresh(job)
    return job, created


def close_listing(db: Session, job_id: int, now: datetime | None = None) -> Job:
    """Mark a listing closed at the source; it moves to the archive immediately. Idempotent."""
    now = now or utcnow()
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != "closed":
        job.status, job.closed_at, job.updated_at = "closed", now, now
        db.commit()
        db.refresh(job)
    return job


# ---------- discovery queries ----------

def _filters(kind: str, params: JobListParams, extra_type: str | None):
    types = (extra_type,) if extra_type else KIND_TYPES[kind]
    clauses = [Job.job_type.in_(types)]
    if params.fresher_only:
        clauses.append(Job.fresher_eligible.is_(True))
    if params.role:
        clauses.append(Job.title.icontains(params.role, autoescape=True))
    if params.remote_mode:
        clauses.append(Job.remote_mode == params.remote_mode)
    if params.location:
        clauses.append(or_(Job.location.icontains(params.location, autoescape=True),
                           Job.country.icontains(params.location, autoescape=True)))
    if params.country:
        clauses.append(func.lower(Job.country) == params.country.casefold())
    if params.employer:
        clauses.append(Employer.name.icontains(params.employer, autoescape=True))
    if params.employer_id:
        clauses.append(Job.employer_id == params.employer_id)
    posted = func.coalesce(Job.posted_at, Job.first_published_at)
    if params.posted_after:
        clauses.append(posted >= datetime.combine(params.posted_after, datetime.min.time()))
    return clauses, posted


def _skill_clause(params: JobListParams):
    if not params.skills:
        return None
    matching = select(JobSkill.job_id).where(JobSkill.skill.in_(params.skills))
    if params.skills_match == "all":
        matching = matching.group_by(JobSkill.job_id).having(
            func.count(distinct(JobSkill.skill)) == len(params.skills))
    return Job.id.in_(matching)


def list_listings(db: Session, kind: str, params: JobListParams, *, archive: bool = False,
                  now: datetime | None = None) -> tuple[list[JobResponse], int]:
    now = now or utcnow()
    clauses, posted = _filters(kind, params, getattr(params, "job_type", None))
    clauses.append(_archive_clause(now, getattr(params, "reason", None)) if archive else _active_clause(now))
    if params.posted_within_days:
        clauses.append(posted >= now - timedelta(days=params.posted_within_days))
    skills = _skill_clause(params)
    if skills is not None:
        clauses.append(skills)
    order = {
        "posted_desc": (posted.desc(),), "posted_asc": (posted.asc(),),
        "expiring_soon": (Job.visible_until.asc(),), "title": (func.lower(Job.title), posted.desc()),
    }[params.sort]
    base = select(Job).join(Employer, Job.employer_id == Employer.id)
    total = db.scalar(select(func.count()).select_from(Job).join(Employer, Job.employer_id == Employer.id)
                      .where(*clauses))
    rows = db.scalars(base.where(*clauses).options(joinedload(Job.employer))
                      .order_by(*order, Job.id.desc())
                      .offset((params.page - 1) * params.page_size).limit(params.page_size)).unique().all()
    return [to_response(job, now) for job in rows], total or 0


def get_listing(db: Session, kind: str, job_id: int, *, archive: bool = False,
                now: datetime | None = None) -> JobResponse:
    now = now or utcnow()
    clause = _archive_clause(now, None) if archive else _active_clause(now)
    job = db.scalar(select(Job).where(Job.id == job_id, Job.job_type.in_(KIND_TYPES[kind]), clause)
                    .options(joinedload(Job.employer)))
    if job is None:
        raise HTTPException(status_code=404, detail=f"{KIND_LABEL[kind]} not found")
    return to_response(job, now)


def to_response(job: Job, now: datetime) -> JobResponse:
    return JobResponse.model_validate(job).model_copy(update={"archive_reason": archive_reason(job, now)})
