"""Offline collector handoff with the v4.1 automated quality gate.

One writer per source; never fetches a website. Qualifying records are published
automatically (no manual approval). Failing records stay unpublished and are
reported with machine-readable reason codes. Published rows store their evidence
URL, verification method and verification timestamp; ``--run-log`` additionally
keeps a durable JSON run log. ``--persist-unpublished`` also stores failing
records as is_published=False rows with unpublished_reason (off by default until
public event readers filter on is_published).
"""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import tempfile

RUN_LOG_FAILED_EXIT = 2  # database committed, but the requested run log was not written


def build_run_log(normalized, outcome) -> dict:
    """Machine-readable record of one ingestion run. Never contains raw content or paths."""
    provenance = asdict(outcome.provenance) if outcome.provenance else {}
    return {
        "source": provenance.get("source"),
        "evidence_url": provenance.get("evidence_url"),
        "collected_at": provenance.get("collected_at"),
        "verification_method": provenance.get("verification_method"),
        "verified_at": provenance.get("verified_at"),
        "counts": {
            "inserted": outcome.inserted,
            "duplicates": outcome.duplicates,
            "organizations_created": outcome.organizations_created,
            "promoted": outcome.promoted,
            "rejected": outcome.rejected,
            "unpublished": len(outcome.unpublished),
            "unpublished_stored": outcome.unpublished_stored,
        },
        "reason_code_counts": outcome.reason_code_counts(),
        "published": [
            {"index": r.index, "hackathon_id": r.hackathon_id, "title": r.title, "url": r.url,
             "evidence_url": r.provenance.evidence_url,
             "verification_method": r.provenance.verification_method,
             "verified_at": r.provenance.verified_at}
            for r in outcome.published
        ],
        "unpublished": [
            {"index": r.index, "reason_codes": list(r.reason_codes), "title": r.title, "url": r.url}
            for r in outcome.unpublished
        ],
    }


def write_run_log(path: str, log: dict) -> None:
    """Atomically write the run log so a crash never leaves a half-written file."""
    target = Path(path)
    if target.is_dir():
        raise ValueError("Run log path must be a file")
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".run-log-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(log, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage-root", required=True)
    parser.add_argument("--location", required=True, help="Relative collector .meta.json location")
    parser.add_argument("--run-log", help="Optional path for a JSON run log (evidence URL, method, timestamp, reason codes)")
    parser.add_argument("--persist-unpublished", action="store_true",
                        help="Also store failing records as is_published=False rows with unpublished_reason")
    args = parser.parse_args(argv)
    collector = Path(__file__).resolve().parents[1] / "modules" / "2.2-collector" / "src"
    sys.path.insert(0, str(collector))
    from collector_engine.storage.local_storage import LocalRawStorage
    from app.services.scraper_ingestion import normalize_unstop_collection, publish_qualified
    from app.core.database import SessionLocal
    try:
        record = LocalRawStorage(args.storage_root).load(args.location)
        normalized = normalize_unstop_collection(record)
        with SessionLocal() as db:
            outcome = publish_qualified(db, normalized, persist_unpublished=args.persist_unpublished)
            db.commit()
    except Exception:
        # No paths, source content, SQL or connection strings in operational output.
        print("Collection ingestion failed; database transaction rolled back.", file=sys.stderr)
        return 1
    log = build_run_log(normalized, outcome)
    summary = {
        "inserted": outcome.inserted, "duplicates": outcome.duplicates,
        "organizations_created": outcome.organizations_created, "rejected": outcome.rejected,
        "promoted": outcome.promoted, "unpublished": len(outcome.unpublished),
        "unpublished_stored": outcome.unpublished_stored, "reason_code_counts": log["reason_code_counts"],
        "evidence_url": log["evidence_url"], "verification_method": log["verification_method"],
        "verified_at": log["verified_at"],
    }
    if args.run_log:
        try:
            write_run_log(args.run_log, log)
        except Exception:
            print("Ingestion committed, but the run log could not be written.", file=sys.stderr)
            print(json.dumps(summary))
            return RUN_LOG_FAILED_EXIT
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
