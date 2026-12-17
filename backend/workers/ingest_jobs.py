from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.services.job_ingestion import run_job_ingestion

INTERVAL_SECONDS = int(os.getenv("JOB_INGEST_INTERVAL_SECONDS", "3600"))
ENABLE_LIVE_COLLECTORS = os.getenv("ENABLE_LIVE_JOB_COLLECTORS", "false").lower() in {
    "1",
    "true",
    "yes",
}

# Baseline Indian student internships & fresher roles so the portal is never empty
# when live collectors are disabled or temporarily unavailable.
BASELINE_JOBS: list[dict[str, Any]] = [
    {
        "title": "Software Engineering Intern",
        "company": "Razorpay",
        "apply_url": "https://razorpay.com/jobs/",
        "source": "baseline_feed",
        "external_id": "baseline-razorpay-swe-intern",
        "job_type": "internship",
        "seniority": "entry",
        "remote_mode": "hybrid",
        "country": "India",
        "city": "Bengaluru",
        "location_text": "Bengaluru, Karnataka, India (Hybrid)",
        "skills": ["Python", "SQL", "REST APIs", "Git"],
        "eligibility": "B.Tech / B.E. / MCA students graduating in 2026-2027",
    },
    {
        "title": "Backend Developer Intern (Python)",
        "company": "Postman",
        "apply_url": "https://www.postman.com/company/careers/",
        "source": "baseline_feed",
        "external_id": "baseline-postman-backend-intern",
        "job_type": "internship",
        "seniority": "entry",
        "remote_mode": "hybrid",
        "country": "India",
        "city": "Bengaluru",
        "location_text": "Bengaluru, India (Hybrid)",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
        "eligibility": "Final-year CS/IT students and recent graduates",
    },
    {
        "title": "Frontend Developer (Fresher)",
        "company": "Zoho",
        "apply_url": "https://www.zoho.com/careers/",
        "source": "baseline_feed",
        "external_id": "baseline-zoho-fe-fresher",
        "job_type": "job",
        "seniority": "entry",
        "remote_mode": "onsite",
        "country": "India",
        "city": "Chennai",
        "location_text": "Chennai, Tamil Nadu, India",
        "skills": ["HTML", "CSS", "JavaScript", "React"],
        "eligibility": "0-1 years experience; 2025/2026 graduates",
        "experience_min_years": 0,
        "experience_max_years": 1,
    },
    {
        "title": "Data Analyst Intern",
        "company": "Swiggy",
        "apply_url": "https://careers.swiggy.com/",
        "source": "baseline_feed",
        "external_id": "baseline-swiggy-data-intern",
        "job_type": "internship",
        "seniority": "entry",
        "remote_mode": "remote",
        "country": "India",
        "city": None,
        "location_text": "Remote, India",
        "skills": ["Python", "SQL", "Pandas", "Excel"],
        "eligibility": "Undergraduate/Postgraduate students in any quantitative field",
    },
    {
        "title": "Associate Software Engineer (Fresher)",
        "company": "Freshworks",
        "apply_url": "https://www.freshworks.com/company/careers/",
        "source": "baseline_feed",
        "external_id": "baseline-freshworks-ase-fresher",
        "job_type": "job",
        "seniority": "entry",
        "remote_mode": "hybrid",
        "country": "India",
        "city": "Hyderabad",
        "location_text": "Hyderabad, Telangana, India (Hybrid)",
        "skills": ["Java", "Python", "Data Structures", "Algorithms"],
        "eligibility": "B.Tech / B.E. 2026 batch freshers",
        "experience_min_years": 0,
        "experience_max_years": 1,
    },
]


CollectorFn = Callable[[], list[dict[str, Any]]]


def collect_unstop_jobs() -> list[dict[str, Any]]:
    """Plug-in hook for the Data Collection squad: Unstop jobs & internships."""
    return []


def collect_internshala_jobs() -> list[dict[str, Any]]:
    """Plug-in hook for the Data Collection squad: Internshala internships & fresher roles."""
    return []


def collect_company_career_feeds() -> list[dict[str, Any]]:
    """Plug-in hook for the Data Collection squad: ATS/career feeds (Greenhouse, Lever, Ashby)."""
    return []


COLLECTORS: tuple[tuple[str, CollectorFn], ...] = (
    ("unstop", collect_unstop_jobs),
    ("internshala", collect_internshala_jobs),
    ("company_feeds", collect_company_career_feeds),
)


def fetch_candidate_jobs(*, enable_live: bool | None = None) -> list[dict[str, Any]]:
    """Return candidate job records from live collectors with baseline fallback.

    Individual collector failures are isolated and logged so one broken source
    never crashes the ingestion run.
    """
    use_live = ENABLE_LIVE_COLLECTORS if enable_live is None else enable_live
    collected: list[dict[str, Any]] = []

    if use_live:
        for source_name, collector in COLLECTORS:
            try:
                items = collector() or []
                for item in items:
                    record = dict(item)
                    record.setdefault("source", source_name)
                    collected.append(record)
                print(f"[collector:{source_name}] fetched={len(items)}")
            except Exception as exc:
                print(
                    f"[collector:{source_name}] failed (continuing): {exc}",
                    file=sys.stderr,
                )

    if not collected:
        print(
            f"[collector:baseline_feed] using baseline fallback ({len(BASELINE_JOBS)} jobs)"
        )
        return [dict(job) for job in BASELINE_JOBS]

    return collected


def execute_once(
    db: Session | None = None,
    records: list[dict[str, Any]] | None = None,
) -> int:
    """Run a single job ingestion pass and return exit code (0 = ok, 1 = failed)."""
    payloads = fetch_candidate_jobs() if records is None else records
    try:
        result = run_job_ingestion(payloads, db=db, source="worker")
        if result["status"] == "failed" and result["items_seen"] > 0:
            print(
                f"Job ingestion failed ({result['items_failed']} errors)",
                file=sys.stderr,
            )
            return 1
        print(
            f"Job ingestion {result['status']}: seen={result['items_seen']} "
            f"new={result['items_new']} updated={result['items_updated']} "
            f"failed={result['items_failed']}"
        )
        return 0
    except Exception as exc:
        print(f"Job ingestion failed; transaction rolled back: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Jobs and internships ingestion worker."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single ingestion cycle and exit.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=INTERVAL_SECONDS,
        help="Sleep interval between ingestion cycles in loop mode.",
    )
    args = parser.parse_args(argv)

    if args.once:
        return execute_once(db=SessionLocal())

    while True:
        execute_once(db=SessionLocal())
        time.sleep(max(1, args.interval_seconds))


if __name__ == "__main__":
    raise SystemExit(main())