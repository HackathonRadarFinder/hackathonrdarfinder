from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.ingest_run import IngestRun
from app.models.job import Employer, Job

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "gh_jid",
}

ALLOWED_JOB_TYPES = {"job", "internship", "apprenticeship"}
ALLOWED_SENIORITIES = {"entry", "mid", "senior"}
ALLOWED_REMOTE_MODES = {"remote", "hybrid", "onsite"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def canonicalize_url(url: str | None) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = re.sub(r"/+$", "", parsed.path or "/") or "/"
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    query = urlencode(sorted(filtered_params))
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_name(value: str | None) -> str:
    cleaned = re.sub(r"\s+", " ", (value or "").strip().lower())
    return cleaned


def build_dedup_key(title: str, employer: str | None, location: str | None) -> str:
    norm_title = normalize_name(title)
    norm_emp = normalize_name(employer)
    norm_loc = normalize_name(location) or "unknown"
    return f"{norm_emp}::{norm_title}::{norm_loc}"


def _normalize_job_type(raw_type: str | None) -> str:
    val = normalize_name(raw_type)
    if val in ALLOWED_JOB_TYPES:
        return val
    if "intern" in val:
        return "internship"
    if "apprent" in val:
        return "apprenticeship"
    return "job"


def _normalize_seniority(raw_seniority: str | None) -> str | None:
    if not raw_seniority:
        return None
    val = normalize_name(raw_seniority)
    if val in ALLOWED_SENIORITIES:
        return val
    if any(k in val for k in ("fresher", "junior", "entry", "grad", "new grad", "0-1")):
        return "entry"
    if any(k in val for k in ("senior", "sr", "lead", "staff", "principal")):
        return "senior"
    if any(k in val for k in ("mid", "intermediate")):
        return "mid"
    return None


def _normalize_remote_mode(raw_mode: str | None, location_text: str | None) -> str | None:
    combined = f"{raw_mode or ''} {location_text or ''}".lower()
    combined = re.sub(r"[-_]+", " ", combined)
    if re.search(r"\bhybrid\b", combined):
        return "hybrid"
    if re.search(r"\b(?:not remote|no remote|non remote)\b", combined):
        return None
    if re.search(r"\b(?:remote|work from home|wfh|telecommute)\b", combined):
        return "remote"
    if any((value or "").strip().lower() == "online" for value in (raw_mode, location_text)):
        return "remote"
    if re.search(r"\b(?:onsite|on site|in office|offline)\b", combined):
        return "onsite"
    return None


def _normalize_skills(raw_skills: Any) -> list[str] | None:
    if raw_skills is None:
        return None
    if isinstance(raw_skills, list):
        items = [str(s).strip() for s in raw_skills if str(s).strip()]
        return items or None
    if isinstance(raw_skills, str):
        items = [s.strip() for s in re.split(r"[,;|]", raw_skills) if s.strip()]
        return items or None
    return None


def get_or_create_employer(
    db: Session,
    *,
    name: str,
    website: str | None = None,
    country: str | None = None,
    source_url: str | None = None,
) -> Employer:
    clean_name = re.sub(r"\s+", " ", (name or "").strip()) or "Unknown Employer"
    norm_name = normalize_name(clean_name) or "unknown employer"

    existing = db.query(Employer).filter(Employer.normalized_name == norm_name).first()
    if existing:
        if website and not existing.website:
            existing.website = website[:500]
        if country and not existing.country:
            existing.country = country[:100]
        if source_url and not existing.source_url:
            existing.source_url = source_url[:500]
        return existing

    employer = Employer(
        name=clean_name[:255],
        normalized_name=norm_name[:255],
        website=(website[:500] if website else None),
        country=(country[:100] if country else None),
        source_url=(source_url[:500] if source_url else None),
    )
    db.add(employer)
    db.flush()
    return employer


def _find_existing_job(
    db: Session,
    *,
    source: str,
    external_id: str | None,
    canonical_url: str | None,
    apply_url: str | None,
) -> Job | None:
    if external_id:
        match = (
            db.query(Job)
            .filter(Job.source == source, Job.external_id == external_id)
            .first()
        )
        if match:
            return match

    for url_candidate in (canonical_url, apply_url):
        if url_candidate:
            match = (
                db.query(Job)
                .filter(
                    (Job.canonical_url == url_candidate) | (Job.apply_url == url_candidate)
                )
                .first()
            )
            if match:
                return match
    return None


def upsert_job_record(db: Session, payload: dict[str, Any], *, now: datetime | None = None) -> tuple[Job, bool]:
    """Insert or update a Job row. Returns (job, is_new)."""
    ts = now or utc_now()

    title = re.sub(r"\s+", " ", str(payload.get("title") or "").strip())
    if not title:
        raise ValueError("Job payload missing required 'title'")

    raw_apply_url = str(payload.get("apply_url") or payload.get("url") or "").strip()
    canonical_url = canonicalize_url(payload.get("canonical_url") or raw_apply_url)
    apply_url = canonicalize_url(raw_apply_url) or canonical_url
    if not apply_url:
        raise ValueError("Job payload missing required 'apply_url'")

    source = str(payload.get("source") or "unknown").strip()[:100] or "unknown"
    raw_ext_id = payload.get("external_id")
    external_id = str(raw_ext_id).strip()[:150] if raw_ext_id else None

    employer_name = (
        payload.get("employer_name")
        or payload.get("company")
        or payload.get("employer")
        or "Unknown Employer"
    )
    location_text = payload.get("location_text") or payload.get("location")
    employer = get_or_create_employer(
        db,
        name=str(employer_name),
        website=payload.get("employer_website"),
        country=payload.get("country"),
        source_url=payload.get("source_url") or apply_url,
    )

    job_type = _normalize_job_type(payload.get("job_type"))
    seniority = _normalize_seniority(payload.get("seniority"))
    remote_mode = _normalize_remote_mode(payload.get("remote_mode"), location_text)
    skills = _normalize_skills(payload.get("skills"))

    posted_at = payload.get("posted_at")
    first_published_at = payload.get("first_published_at") or posted_at or ts
    closes_at = payload.get("closes_at")

    existing = _find_existing_job(
        db,
        source=source,
        external_id=external_id,
        canonical_url=canonical_url,
        apply_url=apply_url,
    )

    if existing:
        existing.employer_id = employer.id
        existing.title = title[:255]
        existing.job_type = job_type
        if seniority is not None:
            existing.seniority = seniority
        if payload.get("country") is not None:
            existing.country = str(payload["country"])[:100]
        if payload.get("city") is not None:
            existing.city = str(payload["city"])[:150]
        if location_text is not None:
            existing.location_text = str(location_text)[:255]
        if remote_mode is not None:
            existing.remote_mode = remote_mode
        if payload.get("compensation_text") is not None:
            existing.compensation_text = str(payload["compensation_text"])[:255]
        if skills is not None:
            existing.skills = skills
        if payload.get("eligibility") is not None:
            existing.eligibility = str(payload["eligibility"])
        if payload.get("experience_min_years") is not None:
            existing.experience_min_years = int(payload["experience_min_years"])
        if payload.get("experience_max_years") is not None:
            existing.experience_max_years = int(payload["experience_max_years"])
        existing.apply_url = apply_url[:500]
        if canonical_url:
            existing.canonical_url = canonical_url[:500]
        existing.source = source
        if payload.get("source_url"):
            existing.source_url = str(payload["source_url"])[:500]
        if external_id:
            existing.external_id = external_id
        if posted_at is not None:
            existing.posted_at = posted_at
        if closes_at is not None:
            existing.closes_at = closes_at
        existing.last_seen_at = ts
        existing.last_checked_at = ts
        db.flush()
        return existing, False

    job = Job(
        employer_id=employer.id,
        title=title[:255],
        job_type=job_type,
        seniority=seniority,
        country=(str(payload["country"])[:100] if payload.get("country") else None),
        city=(str(payload["city"])[:150] if payload.get("city") else None),
        location_text=(str(location_text)[:255] if location_text else None),
        remote_mode=remote_mode,
        compensation_text=(
            str(payload["compensation_text"])[:255]
            if payload.get("compensation_text")
            else None
        ),
        skills=skills,
        eligibility=(str(payload["eligibility"]) if payload.get("eligibility") else None),
        experience_min_years=(
            int(payload["experience_min_years"])
            if payload.get("experience_min_years") is not None
            else None
        ),
        experience_max_years=(
            int(payload["experience_max_years"])
            if payload.get("experience_max_years") is not None
            else None
        ),
        apply_url=apply_url[:500],
        canonical_url=(canonical_url[:500] if canonical_url else None),
        source=source,
        source_url=(str(payload["source_url"])[:500] if payload.get("source_url") else None),
        external_id=external_id,
        posted_at=posted_at,
        first_published_at=first_published_at,
        closes_at=closes_at,
        first_seen_at=ts,
        last_seen_at=ts,
        last_checked_at=ts,
    )
    db.add(job)
    db.flush()
    return job, True


def run_job_ingestion(
    records: Iterable[dict[str, Any]],
    *,
    db: Session | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    owns_session = db is None
    session = db or SessionLocal()
    started_at = utc_now()

    run = IngestRun(
        area="jobs",
        source=(source[:100] if source else None),
        status="running",
        started_at=started_at,
        items_seen=0,
        items_new=0,
        items_updated=0,
        items_failed=0,
        retry_count=0,
    )
    session.add(run)
    session.flush()

    seen = 0
    created = 0
    updated = 0
    failed = 0
    errors: list[str] = []

    try:
        for item in records:
            seen += 1
            payload = dict(item)
            if source and not payload.get("source"):
                payload["source"] = source
            try:
                with session.begin_nested():
                    _, is_new = upsert_job_record(session, payload, now=started_at)
                if is_new:
                    created += 1
                else:
                    updated += 1
            except Exception as exc:
                failed += 1
                errors.append(str(exc))

        finished_at = utc_now()
        run.items_seen = seen
        run.items_new = created
        run.items_updated = updated
        run.items_failed = failed
        run.finished_at = finished_at

        if failed == 0:
            run.status = "success"
        elif created > 0 or updated > 0:
            run.status = "partial"
            run.error_message = "; ".join(errors)[:2000]
        else:
            run.status = "failed"
            run.error_message = "; ".join(errors)[:2000]

        if owns_session:
            session.commit()
        else:
            session.flush()

        return {
            "run_id": str(run.id),
            "status": run.status,
            "items_seen": seen,
            "items_new": created,
            "items_updated": updated,
            "items_failed": failed,
        }
    except Exception as exc:
        if owns_session:
            session.rollback()
        run.status = "failed"
        run.finished_at = utc_now()
        run.items_seen = seen
        run.items_new = created
        run.items_updated = updated
        run.items_failed = max(failed, 1)
        run.error_message = str(exc)[:2000]
        if owns_session:
            session.commit()
        raise
    finally:
        if owns_session:
            session.close()
