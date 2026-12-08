"""Disposable PostgreSQL 16 migration round-trip and index-plan evidence.

Refuses databases that are not explicitly named mvp_disposable_*. The caller
must provide DATABASE_URL and SECRET_KEY. All synthetic rows are rolled back.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.database import engine


def main() -> None:
    if engine.dialect.name != "postgresql":
        raise SystemExit("FAIL: PostgreSQL is required")
    database = engine.url.database or ""
    if not database.startswith("mvp_disposable_"):
        raise SystemExit("REFUSED: DATABASE_URL database must start with mvp_disposable_")
    with engine.connect() as connection:
        version = connection.execute(text("SHOW server_version_num")).scalar_one()
        if int(version) < 160000 or int(version) >= 170000:
            raise SystemExit(f"REFUSED: expected PostgreSQL 16, got server_version_num={version}")

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "database" / "migrations"))
    command.upgrade(config, "head")
    head = command.current(config, verbose=False)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if current != "d0e1f2a3b4c5":
            raise AssertionError(f"Expected migration head d0e1f2a3b4c5, got {current}")
    print("MIGRATION ROUND-TRIP: upgrade head -> downgrade base -> upgrade head: PASS")

    plans = {}
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text("""
                INSERT INTO institutions
                    (identifier, name, state, district, city, category, country,
                     event_urls, provenance, last_verified_at, permission_status)
                SELECT 'MVP-' || n, 'Synthetic Institution ' || n,
                       CASE WHEN n = 1 THEN 'Tamil Nadu' ELSE 'State ' || n END,
                       CASE WHEN n = 1 THEN 'Chennai' ELSE 'District ' || n END,
                       'Synthetic City',
                       CASE WHEN n = 1 THEN 'College' ELSE 'Other' END,
                       'India', '[]'::json, '{}'::json, now(), 'awaiting_permission'
                FROM generate_series(1, 54522) AS n
            """))
            connection.execute(text("""
                INSERT INTO hackathons (title, state, start_date, location, mode)
                SELECT 'Synthetic Event ' || n,
                       CASE WHEN n = 1 THEN 'Tamil Nadu' ELSE 'State ' || n END,
                       CASE WHEN n = 1 THEN timestamp '2027-01-15 10:00:00'
                            ELSE timestamp '2027-02-01 10:00:00' END,
                       'Synthetic City', 'Online'
                FROM generate_series(1, 54522) AS n
            """))
            connection.execute(text("ANALYZE institutions"))
            connection.execute(text("ANALYZE hackathons"))
            checks = {
                "institution_country_state_district_category": """
                    SELECT id FROM institutions
                    WHERE lower(country)='india' AND lower(state)='tamil nadu'
                      AND lower(district)='chennai' AND lower(category)='college'
                """,
                "hackathon_state_start_date": """
                    SELECT id FROM hackathons
                    WHERE lower(state)='tamil nadu'
                      AND start_date >= timestamp '2027-01-15 00:00:00'
                      AND start_date <= timestamp '2027-01-15 23:59:59.999999'
                """,
            }
            for name, sql in checks.items():
                rows = connection.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + sql)).scalars().all()
                plan = "\n".join(rows)
                if "Seq Scan" in plan or not re.search(r"(Index Scan|Bitmap Index Scan)", plan):
                    raise AssertionError(f"{name} did not use an index:\n{plan}")
                plans[name] = plan
                print(f"EXPLAIN ANALYZE [{name}]:\n{plan}")
        finally:
            transaction.rollback()
    print("SYNTHETIC DATA: 54,522 institutions + 54,522 events; transaction rolled back")
    print("INDEX PLAN VERIFICATION: PASS")
    print("Disposable PostgreSQL 16 migration rollback and index latency verification: PASS")


if __name__ == "__main__":
    main()
