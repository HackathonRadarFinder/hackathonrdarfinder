from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.services.job_ingestion import run_job_ingestion

INTERVAL_SECONDS = int(os.getenv("JOB_INGEST_INTERVAL_SECONDS", "3600"))


def fetch_candidate_jobs() -> list[dict[str, Any]]:
    """Return candidate job records for ingestion. Override or patch in tests/collectors."""
    return []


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
