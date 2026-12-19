"""Add composite indexes for institution geography and event date filters."""

from alembic import op

revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = depends_on = None


def upgrade() -> None:
    # These expression indexes match the case-insensitive predicates used by
    # the public institution and event directory endpoints.
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_institutions_country_state_district_category
        ON institutions (lower(country), lower(state), lower(district), lower(category))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_institutions_state_district
        ON institutions (lower(state), lower(district))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_hackathons_state_start_date
        ON hackathons (lower(state), start_date)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_hackathons_institution_start_date
        ON hackathons (institution_id, start_date)
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("DROP INDEX IF EXISTS ix_hackathons_institution_start_date")
    op.execute("DROP INDEX IF EXISTS ix_hackathons_state_start_date")
    op.execute("DROP INDEX IF EXISTS ix_institutions_state_district")
    op.execute("DROP INDEX IF EXISTS ix_institutions_country_state_district_category")
