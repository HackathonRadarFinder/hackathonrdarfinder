"""Explicit opt-in discovery worker; no network or database work when disabled."""

import argparse
from datetime import datetime, timezone
import json
import os
import time
import tempfile
from pathlib import Path
from uuid import UUID


def update_issue_report_tracking(db, results):
    """Update issue reports linked to completed discovery runs."""

    from app.models.discovery import DiscoverySource
    from app.models.issue_report import IssueReport
    from app.models.issue_report_source import IssueReportSource

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    for source_key, result in results.items():
        run_id = result.get("run_id")

        # Only process results connected to an actual discovery run.
        if not run_id:
            continue

        source = (
            db.query(DiscoverySource)
            .filter(DiscoverySource.key == source_key)
            .first()
        )

        if source is None:
            continue

        tracking_rows = (
            db.query(IssueReportSource)
            .filter(
                IssueReportSource.source_id == source.source_id,
                IssueReportSource.status == "pending",
            )
            .all()
        )

        for tracking in tracking_rows:
            tracking.discovery_run_id = UUID(str(run_id))
            tracking.status = result.get("status", "failed")
            tracking.processing_result = (
                f"Discovery run completed with status: "
                f"{tracking.status}"
            )
            tracking.processed_at = now

            report = (
                db.query(IssueReport)
                .filter(IssueReport.id == tracking.issue_report_id)
                .first()
            )

            if report is None:
                continue

            report.processing_attempts += 1
            report.processed_at = now

            if tracking.status == "failed":
                report.last_error = tracking.processing_result

            all_tracking = (
                db.query(IssueReportSource)
                .filter(
                    IssueReportSource.issue_report_id == report.id
                )
                .all()
            )

            pending_exists = any(
                row.status == "pending" for row in all_tracking
            )

            if pending_exists:
                report.status = "queued"
            else:
                failed_exists = any(
                    row.status == "failed" for row in all_tracking
                )

                if failed_exists:
                    report.status = "re_evaluation_failed"
                else:
                    report.status = "re_evaluated"

    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--watch",
        action="store_true",
        help="Poll due schedules until Ctrl+C",
    )

    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=30,
        choices=range(5, 61),
    )

    parser.add_argument(
        "--allow-live",
        action="store_true",
        help="Still requires recorded source permission and robots approval",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        choices=range(1, 101),
        help="Maximum due sources per pass; collection concurrency remains bounded at one",
    )

    args = parser.parse_args()

    if os.environ.get("DISCOVERY_ENABLED", "").lower() != "true":
        print(json.dumps({"enabled": False, "executed": False}))
        return 0

    from app.core.database import SessionLocal
    from app.services.discovery_service import run_due, run_source

    try:
        while True:
            try:
                with SessionLocal() as db:
                    now = datetime.now(timezone.utc)

                    # Recover abandoned discovery runs.
                    run_source(db, None, now)

                    # Execute due discovery sources.
                    results = run_due(
                        db,
                        now,
                        allow_live=args.allow_live,
                        limit=args.batch_size,
                    )

                    # Update linked issue reports.
                    update_issue_report_tracking(db, results)

                heartbeat = os.environ.get(
                    "COLLECTOR_HEARTBEAT",
                    str(
                        Path(tempfile.gettempdir())
                        / "collector-heartbeat"
                    ),
                )

                Path(heartbeat).write_text(str(time.time()))

            except Exception:
                results = {
                    "worker": {
                        "status": "failed",
                        "error_code": "database_or_worker_unavailable",
                    }
                }

            print(json.dumps(results), flush=True)

            if not args.watch:
                return (
                    1
                    if any(
                        row["status"] == "failed"
                        for row in results.values()
                    )
                    else 0
                )

            time.sleep(args.poll_seconds)

    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())