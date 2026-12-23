"""Fresher-focused job/internship discovery with the 14-day visibility window (JOB-01..JOB-03).

Reads the INT-01 ``jobs``/``employers`` tables. Visibility is evaluated at query time, so a listing
leaves the active results at its limit even when no background worker has archived it yet.
A listing is active while it is not archived, was first published at most 14 days ago, and its
closing date (when known) has not passed. Everything else is the archive, served only by the
archive queries. Both boundaries are inclusive: exactly 14 days after first publication is still active.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import Text, and_, cast, func, not_, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.job import Employer, Job
from app.schemas.job import JobListParams, JobResponse

DISPLAY_WINDOW = timedelta(days=14)
FRESHER_MAX_EXPERIENCE_YEARS = 1
SENIOR_LEVELS = ("senior", "lead", "principal", "executive")
ENTRY_LEVELS = ("entry", "intern", "junior")
SENIOR_TITLE_MARKERS = ("senior", "sr.", "principal", "director", "vice president", "head of", "vp ",
                        "10+ yrs", "8+ years")
# /jobs serves everything except internships; /internships serves internships only.
KIND_TYPES = {"jobs": ("job", "apprenticeship"), "internships": ("internship",)}
KIND_LABEL = {"jobs": "Job", "internships": "Internship"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def visible_until(job: Job) -> datetime:
    limit = job.first_published_at + DISPLAY_WINDOW
    return min(limit, job.closes_at) if job.closes_at is not None else limit


def archive_reason(job: Job, now: datetime) -> str | None:
    if job.archived_at is not None:
        return "archived"
    if job.closes_at is not None and job.closes_at < now:
        return "closed"
    return "expired" if job.first_published_at < now - DISPLAY_WINDOW else None


def _active_clause(now: datetime):
    return and_(Job.archived_at.is_(None), Job.first_published_at >= now - DISPLAY_WINDOW,
                or_(Job.closes_at.is_(None), Job.closes_at >= now))


def _archive_clause(now: datetime, reason: str | None):
    closed = and_(Job.archived_at.is_(None), Job.closes_at.is_not(None), Job.closes_at < now)
    expired = and_(Job.archived_at.is_(None), Job.first_published_at < now - DISPLAY_WINDOW,
                   or_(Job.closes_at.is_(None), Job.closes_at >= now))
    by_reason = {"archived": Job.archived_at.is_not(None), "closed": closed, "expired": expired}
    return by_reason[reason] if reason else not_(_active_clause(now))


def _fresher_clause():
    """Exclude senior-only roles: senior level, more than 1 year required, or a senior title.

    Internships and apprenticeships, and roles explicitly levelled entry/intern/junior, are not
    excluded by a senior-sounding title.
    """
    not_senior_level = or_(Job.seniority.is_(None), Job.seniority.not_in(SENIOR_LEVELS))
    experience_ok = or_(Job.experience_min_years.is_(None),
                        Job.experience_min_years <= FRESHER_MAX_EXPERIENCE_YEARS)
    title_ok = not_(or_(*(Job.title.icontains(marker, autoescape=True) for marker in SENIOR_TITLE_MARKERS)))
    explicitly_fresher = or_(Job.job_type.in_(("internship", "apprenticeship")), Job.seniority.in_(ENTRY_LEVELS))
    return and_(not_senior_level, experience_ok, or_(explicitly_fresher, title_ok))


def _skill_clause(params: JobListParams):
    # Skills are a JSON array of strings. Matching the quoted element in the JSON text is exact,
    # case-insensitive and identical on SQLite and PostgreSQL (skill filters accept ASCII only).
    skills_text = cast(Job.skills, Text)
    matches = [skills_text.icontains(f'"{skill}"', autoescape=True) for skill in params.skills]
    return and_(*matches) if params.skills_match == "all" else or_(*matches)


def list_listings(db: Session, kind: str, params: JobListParams, *, archive: bool = False,
                  now: datetime | None = None) -> tuple[list[JobResponse], int]:
    now = now or utcnow()
    job_type = getattr(params, "job_type", None)
    posted = func.coalesce(Job.posted_at, Job.first_published_at)
    clauses = [Job.job_type.in_((job_type,) if job_type else KIND_TYPES[kind]),
               _archive_clause(now, getattr(params, "reason", None)) if archive else _active_clause(now)]
    if params.fresher_only and params.experience not in ("1-3", "3-5", "5+", "5"):
        clauses.append(_fresher_clause())
    if params.role:
        clauses.append(Job.title.icontains(params.role, autoescape=True))
    if params.remote_mode:
        clauses.append(Job.remote_mode == params.remote_mode)
    if params.experience:
        exp = params.experience.strip().lower()
        if exp == "fresher":
            clauses.append(or_(Job.experience_min_years.is_(None), Job.experience_min_years == 0))
        elif exp == "0-1":
            clauses.append(and_(Job.experience_min_years.is_not(None), Job.experience_min_years <= 1))
        elif exp == "1-3":
            clauses.append(and_(Job.experience_min_years.is_not(None), Job.experience_min_years >= 1, Job.experience_min_years <= 3))
        elif exp == "3-5":
            clauses.append(and_(Job.experience_min_years.is_not(None), Job.experience_min_years >= 3, Job.experience_min_years <= 5))
        elif exp in ("5+", "5"):
            clauses.append(and_(Job.experience_min_years.is_not(None), Job.experience_min_years >= 5))
    if params.location:
        clauses.append(or_(*(column.icontains(params.location, autoescape=True)
                             for column in (Job.location_text, Job.city, Job.country))))
    if params.country:
        clauses.append(func.lower(Job.country) == params.country.casefold())
    if params.employer:
        clauses.append(Employer.name.icontains(params.employer, autoescape=True))
    if params.employer_id:
        clauses.append(Job.employer_id == params.employer_id)
    if params.posted_after:
        clauses.append(posted >= datetime.combine(params.posted_after, datetime.min.time()))
    if params.posted_within_days:
        clauses.append(posted >= now - timedelta(days=params.posted_within_days))
    if params.skills:
        clauses.append(_skill_clause(params))
    order = {
        "posted_desc": (posted.desc(),), "posted_asc": (posted.asc(),),
        "title": (func.lower(Job.title), posted.desc()),
    }[params.sort]
    joined = Job.employer_id == Employer.id
    total = db.scalar(select(func.count()).select_from(Job).join(Employer, joined).where(*clauses))
    rows = db.execute(select(Job, Employer).join(Employer, joined).where(*clauses)
                      .order_by(*order, Job.id)
                      .offset((params.page - 1) * params.page_size).limit(params.page_size)).all()
    return [to_response(job, employer, now) for job, employer in rows], total or 0


def get_listing(db: Session, kind: str, job_id, *, archive: bool = False,
                now: datetime | None = None) -> JobResponse:
    now = now or utcnow()
    clause = _archive_clause(now, None) if archive else _active_clause(now)
    row = db.execute(select(Job, Employer).join(Employer, Job.employer_id == Employer.id).where(
        Job.id == job_id, Job.job_type.in_(KIND_TYPES[kind]), clause)).first()
    if row is None:
        raise AppException("job_not_found", f"{KIND_LABEL[kind]} not found", status_code=404)
    return to_response(row[0], row[1], now)


def to_response(job: Job, employer: Employer, now: datetime) -> JobResponse:
    location = job.location_text or ", ".join(part for part in (job.city, job.country) if part) or None
    return JobResponse(
        id=job.id, title=job.title, employer=employer.name, employer_id=job.employer_id,
        job_type=job.job_type, seniority=job.seniority, location=location, city=job.city,
        country=job.country, remote_mode=job.remote_mode, compensation=job.compensation_text,
        skills=[skill for skill in (job.skills or []) if isinstance(skill, str)],
        eligibility=job.eligibility, experience_min_years=job.experience_min_years,
        experience_max_years=job.experience_max_years, apply_url=job.apply_url,
        canonical_url=job.canonical_url, source=job.source, source_url=job.source_url,
        external_id=job.external_id, posted_at=job.posted_at,
        first_published_at=job.first_published_at, closes_at=job.closes_at,
        visible_until=visible_until(job), last_checked_at=job.last_checked_at,
        updated_at=job.last_checked_at, archive_reason=archive_reason(job, now))
