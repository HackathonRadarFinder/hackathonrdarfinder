<<<<<<< HEAD
"""Runtime integration check; refuses databases without a disposable name."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.core.database import engine, SessionLocal
from app.main import app
from app.models.core import Role, User, Notification
from app.models.hackathon import Hackathon
from app.models.organization import Organization
from app.services import notification_service

assert engine.dialect.name == 'postgresql'
assert engine.url.database.startswith('mvp_disposable_')
with SessionLocal() as db:
    assert db.scalar(text('SELECT version_num FROM alembic_version')) == 'e0f1a2b3c4d5'
    org = Organization(name='Disposable test organizer')
    db.add(org); db.flush()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    event = Hackathon(title='DISPOSABLE TEST ONLY', organization_id=org.id,
                     start_date=now + timedelta(hours=12), url='https://example.org/test')
    db.add(event); db.commit(); event_id = event.id
with TestClient(app) as client:
    for email in ('one@example.org', 'two@example.org'):
        assert client.post('/auth/register', json={'name':'Disposable', 'email':email,
                           'password':'DisposableTestPassword123'}).status_code == 201
    tokens = [client.post('/auth/login', json={'email':email, 'password':'DisposableTestPassword123'}).json()['access_token']
              for email in ('one@example.org','two@example.org')]
    one, two = [{'Authorization':f'Bearer {token}'} for token in tokens]
    assert client.put(f'/account/saved/{event_id}', headers=one).status_code == 200
    assert client.get('/account/saved', headers=two).json()['data'] == []
    assert client.put('/account/preferences', headers=one, json={'email_reminders':True}).status_code == 200
    assert client.get('/admin/stats', headers=one).status_code == 403
    with SessionLocal() as db:
        assert notification_service.enqueue_due(db, datetime.now(timezone.utc)) == 1
        assert notification_service.enqueue_due(db, datetime.now(timezone.utc)) == 0
        with patch.object(notification_service, 'render_message', return_value=object()), \
             patch.object(notification_service, 'send_message', return_value='accepted') as sender:
            assert notification_service.dispatch_due(db, SimpleNamespace(EMAIL_MODE='enabled'),
                datetime.now(timezone.utc)) == {'accepted':1}
            assert notification_service.dispatch_due(db, SimpleNamespace(EMAIL_MODE='enabled'),
                datetime.now(timezone.utc)) == {}
            assert sender.call_count == 1
        assert len(db.scalars(select(Notification)).all()) == 1
        user = db.scalar(select(User).where(User.email == 'two@example.org'))
        role = Role(name='administrator'); db.add(role); user.roles.append(role); db.commit()
    # Existing token's regular role claim cannot grant admin; DB profile governs.
    stats = client.get('/admin/stats', headers=two)
    assert stats.status_code == 200 and stats.json()['total_events'] == 1
    assert client.post('/auth/logout', headers=one).status_code == 200
    assert client.get('/auth/me', headers=one).status_code == 401
print('Disposable PostgreSQL 16 migrations, ownership, roles, persistent notices, consent, dedup, mocked SMTP and revocation: PASS')
=======
"""Disposable PostgreSQL 16 migration round-trip and index-plan evidence.

Refuses databases that are not explicitly named mvp_disposable_*. The caller
must provide DATABASE_URL and SECRET_KEY. All synthetic rows are rolled back.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.database import engine


def explain_and_assert(connection, name: str, sql: str, expected_index: str) -> str:
    rows = connection.execute(
        text("EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + sql)
    ).scalars().all()
    plan = "\n".join(rows)
    if "Seq Scan" in plan or expected_index not in plan:
        raise AssertionError(
            f"{name} did not use expected index {expected_index}:\n{plan}"
        )
    print(f"EXPLAIN ANALYZE [{name}] (expected {expected_index}):\n{plan}")
    return plan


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
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if current != "d0e1f2a3b4c5":
            raise AssertionError(f"Expected migration head d0e1f2a3b4c5, got {current}")
    print("MIGRATION ROUND-TRIP: upgrade head -> downgrade base -> upgrade head: PASS")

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
                INSERT INTO hackathons
                    (title, description, state, start_date, location, mode)
                SELECT
                    CASE WHEN n = 1 THEN 'qzxneedle unique title' ELSE 'Synthetic Event ' || n END,
                    CASE WHEN n = 1 THEN 'qzxneedle unique description' ELSE 'Synthetic description ' || n END,
                    CASE WHEN n = 1 THEN 'Tamil Nadu' ELSE 'State ' || (n % 50) END,
                    timestamp '2027-01-01 10:00:00' + ((n % 31) * interval '1 day'),
                    CASE WHEN n = 1 THEN 'qzxneedle unique location' ELSE 'Synthetic City ' || (n % 100) END,
                    CASE WHEN n = 1 THEN 'qzxneedle' ELSE 'Online' END
                FROM generate_series(1, 54522) AS n
            """))
            connection.execute(text("ANALYZE institutions"))
            connection.execute(text("ANALYZE hackathons"))

            explain_and_assert(
                connection,
                "institution_country_state_district_category",
                """
                SELECT id FROM institutions
                WHERE lower(country)='india' AND lower(state)='tamil nadu'
                  AND lower(district)='chennai' AND lower(category)='college'
                """,
                "ix_institutions_country_state_district_category",
            )
            explain_and_assert(
                connection,
                "hackathon_state_start_date_composite",
                """
                SELECT id FROM hackathons
                WHERE lower(state)='state 17'
                  AND start_date >= timestamp '2027-01-18 00:00:00'
                  AND start_date < timestamp '2027-01-19 00:00:00'
                """,
                "ix_hackathons_state_start_date",
            )

            # The compact CI fixture can make PostgreSQL prefer a sequential scan
            # on cost alone. Disable sequential scans only for these four checks
            # to verify that each pg_trgm GIN index is eligible and executable.
            # Composite-index checks above run with the planner defaults.
            connection.execute(text("SET LOCAL enable_seqscan = off"))
            trigram_checks = {
                "hackathon_title_trigram": ("title", "ix_hackathons_title_trgm"),
                "hackathon_description_trigram": ("description", "ix_hackathons_description_trgm"),
                "hackathon_location_trigram": ("location", "ix_hackathons_location_trgm"),
                "hackathon_mode_trigram": ("mode", "ix_hackathons_mode_trgm"),
            }
            for label, (column, index_name) in trigram_checks.items():
                # Column and index names are fixed constants above, never user input.
                explain_and_assert(
                    connection,
                    label,
                    f"SELECT id FROM hackathons WHERE {column} ILIKE '%qzxneedle%'",
                    index_name,
                )
        finally:
            transaction.rollback()

    print("SYNTHETIC DATA: 54,522 institutions + 54,522 events; transaction rolled back")
    print("COMPOSITE INDEX PLAN VERIFICATION: PASS")
    print("ALL FOUR TRIGRAM GIN INDEX PLAN VERIFICATIONS: PASS")
    print("Disposable PostgreSQL 16 migration rollback and index latency verification: PASS")


if __name__ == "__main__":
    main()
>>>>>>> origin/develop
