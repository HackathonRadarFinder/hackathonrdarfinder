import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.services.job_ingestion import run_job_ingestion_cycle

INTERVAL_SECONDS = 3600  # Every 60 minutes


def _load_source_feeds() -> list[dict[str, str]] | None:
    raw = os.getenv("JOB_FEEDS_JSON", "").strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, list):
        raise ValueError("JOB_FEEDS_JSON must be a JSON list of {'name': ..., 'url': ...} objects")
    feeds: list[dict[str, str]] = []
    for item in parsed:
        if not isinstance(item, dict) or not item.get("url"):
            raise ValueError("Each feed in JOB_FEEDS_JSON must be an object with a 'url' field")
        feeds.append({
            "name": str(item.get("name") or item["url"]),
            "url": str(item["url"]),
        })
    return feeds


def execute_once() -> int:
    try:
        source_feeds = _load_source_feeds()
        with SessionLocal() as db:
            summary = run_job_ingestion_cycle(db, source_feeds=source_feeds)
            db.commit()
            print(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), **summary}))
        return 0
    except Exception as exc:
        print(f"Job ingestion failed; transaction rolled back: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hourly fresher jobs and internships ingestion worker."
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
        return execute_once()

    while True:
        execute_once()
        time.sleep(max(1, args.interval_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
