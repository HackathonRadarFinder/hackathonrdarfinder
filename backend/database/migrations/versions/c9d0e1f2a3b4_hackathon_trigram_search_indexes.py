"""Add trigram indexes for case-insensitive hackathon text search."""

from alembic import op

revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = depends_on = None


def upgrade() -> None:
    # pg_trgm and GIN operator classes are PostgreSQL-specific. Keep this
    # migration a no-op on SQLite so the project's SQLite test suite can
    # upgrade and downgrade the full Alembic history.
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute("""
        CREATE INDEX ix_hackathons_title_trgm
        ON hackathons USING gin (title gin_trgm_ops)
    """)

    op.execute("""
        CREATE INDEX ix_hackathons_description_trgm
        ON hackathons USING gin (description gin_trgm_ops)
    """)

    op.execute("""
        CREATE INDEX ix_hackathons_location_trgm
        ON hackathons USING gin (location gin_trgm_ops)
    """)

    op.execute("""
        CREATE INDEX ix_hackathons_mode_trgm
        ON hackathons USING gin (mode gin_trgm_ops)
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("DROP INDEX IF EXISTS ix_hackathons_mode_trgm")
    op.execute("DROP INDEX IF EXISTS ix_hackathons_location_trgm")
    op.execute("DROP INDEX IF EXISTS ix_hackathons_description_trgm")
    op.execute("DROP INDEX IF EXISTS ix_hackathons_title_trgm")
