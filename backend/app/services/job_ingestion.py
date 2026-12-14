from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.job import FresherJob, JobIngestRun

SENIOR_TITLE_PATTERNS = [
    r"\bsenior\b",
    r"\bsr\.?\b",
    r"\blead\b",
    r"\bprincipal\b",
    r"\bstaff\b",
    r"\bmanager\b",
    r"\bdirector\b",
    r"\bhead of\b",
    r"\bvp\b",
    r"\bvice president\b",
    r"\barchitect\b",
]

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


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def canonicalize_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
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


def build_dedup_key(title: str, employer: str, location: str | None) -> str:
    norm_title = re.sub(r"\s+", " ", (title or "").strip().lower())
    norm_emp = re.sub(r"\s+", " ", (employer or "").strip().lower())
    norm_loc = re.sub(r"\s+", " ", (location or "unknown").strip().lower())
    return f"{norm_emp}::{norm_title}::{norm_loc}"


def is_senior_role(
    title: str,
    experience_range: str | None = None,
    allow_exception: bool = False,
) -> bool:
    if allow_exception:
        return False

    text = (title or "").lower()
    if any(re.search(pattern, text) for pattern in SENIOR_TITLE_PATTERNS):
        return True

    if experience_range:
        years = [
            int(m)
            for m in re.findall(
                r"\b(\d+)\s*\+?\s*(?:yrs?|years?)\b", experience_range.lower()
            )
        ]
        if years and min(years) > 2:
            return True

    return False


def fetch_with_backoff(
    url: str,
    max_retries: int = 3,
    base_delay: float = 2.0,
    timeout: float = 15.0,
) -> str:
    headers = {
        "User-Agent": "HackathonRadarJobBot/1.0 (+https://github.com)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < max_retries:
                    sleep_for = base_delay * (2**attempt)
                    time.sleep(sleep_for)
                    continue
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                sleep_for = base_delay * (2**attempt)
                time.sleep(sleep_for)
            else:
                raise

    raise RuntimeError(f"Failed fetching {url}") from last_exc


def parse_jobs_html(html: str, source_name: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, Any]] = []

    for card in soup.select("[data-job-posting], .job-card, article.job"):
        title_el = card.select_one("[data-job-title], .job-title, h2, h3, a")
        emp_el = card.select_one("[data-employer], .company-name, .employer")
        loc_el = card.select_one("[data-location], .job-location, .location")
        link_el = card.select_one("a[href]")
        req_el = card.select_one("[data-req-id]")

        title = title_el.get_text(" ", strip=True) if title_el else ""
        employer = emp_el.get_text(" ", strip=True) if emp_el else "unknown"
        location = loc_el.get_text(" ", strip=True) if loc_el else "unknown"
        href = link_el.get("href", "").strip() if link_el else base_url
        if href.startswith("/"):
            parsed_base = urlparse(base_url)
            href = f"{parsed_base.scheme}://{parsed_base.netloc}{href}"

        if not title or not href:
            continue

        items.append(
            {
                "title": title,
                "employer": employer,
                "requisition_id": req_el.get("data-req-id") if req_el else None,
                "job_type": "fresher",
                "location": location,
                "remote_mode": "unknown",
                "compensation": None,
                "required_skills": [],
                "eligibility": "fresher / entry-level",
                "experience_range": "0-2 years",
                "application_url": href,
                "source": source_name,
                "posted_at": utc_now(),
                "allow_senior_exception": False,
            }
        )

    return items


def _find_existing_job(
    db: Session, payload: dict[str, Any], canonical_url: str, dedup_key: str
) -> FresherJob | None:
    by_url = db.query(FresherJob).filter(FresherJob.canonical_url == canonical_url).first()
    if by_url:
        return by_url

    return db.query(FresherJob).filter(FresherJob.dedup_key == dedup_key).first()


def archive_expired_jobs(db: Session, max_age_days: int = 14) -> int:
    now = utc_now()
    cutoff = now - timedelta(days=max_age_days)

    active_jobs = db.query(FresherJob).filter(FresherJob.is_archived.is_(False)).all()
    archived_count = 0

    for job in active_jobs:
        published_ref = job.posted_at
        if published_ref and published_ref.tzinfo is None:
            published_ref = published_ref.replace(tzinfo=timezone.utc)

        expiry_ref = job.expires_at
        if expiry_ref and expiry_ref.tzinfo is None:
            expiry_ref = expiry_ref.replace(tzinfo=timezone.utc)

        should_archive = False
        if published_ref and published_ref <= cutoff:
            should_archive = True
        elif expiry_ref and expiry_ref <= now:
            should_archive = True

        if should_archive:
            job.is_archived = True
            job.archived_at = now
            archived_count += 1

    return archived_count


def ingest_job_records(db: Session, raw_jobs: list[dict[str, Any]]) -> dict[str, int]:
    now = utc_now()
    stats = {
        "fetched": len(raw_jobs),
        "excluded_senior": 0,
        "inserted": 0,
        "updated": 0,
        "archived": 0,
    }

    for item in raw_jobs:
        if is_senior_role(
            title=item.get("title", ""),
            experience_range=item.get("experience_range"),
            allow_exception=bool(item.get("allow_senior_exception", False)),
        ):
            stats["excluded_senior"] += 1
            continue

        canonical_url = canonicalize_url(item["application_url"])
        company_val = (item.get("employer") or item.get("company") or "").strip()
        dedup_key = build_dedup_key(
            title=item.get("title", ""),
            employer=company_val,
            location=item.get("location", ""),
        )

        existing = _find_existing_job(db, item, canonical_url, dedup_key)
        if existing:
            existing.last_seen_at = now
            existing.title = (item.get("title") or existing.title).strip()
            existing.company = company_val or existing.company
            existing.location = (item.get("location") or existing.location).strip()
            existing.apply_url = (item.get("application_url") or existing.apply_url).strip()
            existing.canonical_url = canonical_url
            existing.is_archived = False
            existing.archived_at = None
            stats["updated"] += 1
        else:
            job = FresherJob(
                title=item["title"].strip(),
                company=company_val,
                location=(item.get("location") or "").strip(),
                apply_url=item["application_url"].strip(),
                canonical_url=canonical_url,
                dedup_key=dedup_key,
                source=(item.get("source") or "scraper").strip(),
                is_senior_override=bool(item.get("allow_senior_exception", False)),
                is_archived=False,
                posted_at=item.get("posted_at") or now,
                expires_at=item.get("closing_at") or item.get("expires_at"),
                last_seen_at=now,
            )
            db.add(job)
            stats["inserted"] += 1

    stats["archived"] = archive_expired_jobs(db, max_age_days=14)
    db.commit()
    return stats


def run_job_ingestion_cycle(
    db: Session, source_feeds: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    run_log = JobIngestRun(started_at=utc_now(), status="running", metrics={})
    db.add(run_log)
    db.flush()

    collected: list[dict[str, Any]] = []
    feeds = source_feeds or []

    try:
        for feed in feeds:
            html = fetch_with_backoff(feed["url"])
            collected.extend(
                parse_jobs_html(html, source_name=feed["name"], base_url=feed["url"])
            )

        stats = ingest_job_records(db, collected)
        run_log.status = "success"
        run_log.finished_at = utc_now()
        run_log.metrics = stats
        db.commit()
        return {"run_id": run_log.id, "status": "success", **stats}
    except Exception as exc:
        run_log.status = "failed"
        run_log.finished_at = utc_now()
        run_log.error_code = type(exc).__name__
        run_log.metrics = {"collected_before_error": len(collected)}
        db.commit()
        raise