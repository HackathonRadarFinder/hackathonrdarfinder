"""add institution perf indexes

Revision ID: b6c7d8e9f0a1
Revises: a5b6c7d8e9f0
Create Date: 2026-12-18 15:15:00.000000
"""

from alembic import op

revision = "b6c7d8e9f0a1"
down_revision = "a5b6c7d8e9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_name_id "
        "ON institutions (name, id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_lower_university "
        "ON institutions (lower(university))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_name_trgm "
        "ON institutions USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_university_trgm "
        "ON institutions USING gin (university gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_city_trgm "
        "ON institutions USING gin (city gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_state_trgm "
        "ON institutions USING gin (state gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_institutions_district_trgm "
        "ON institutions USING gin (district gin_trgm_ops)"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP INDEX IF EXISTS ix_institutions_district_trgm")
    op.execute("DROP INDEX IF EXISTS ix_institutions_state_trgm")
    op.execute("DROP INDEX IF EXISTS ix_institutions_city_trgm")
    op.execute("DROP INDEX IF EXISTS ix_institutions_university_trgm")
    op.execute("DROP INDEX IF EXISTS ix_institutions_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_institutions_lower_university")
    op.execute("DROP INDEX IF EXISTS ix_institutions_name_id")
