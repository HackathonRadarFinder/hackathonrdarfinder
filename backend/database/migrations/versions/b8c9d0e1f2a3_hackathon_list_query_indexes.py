"""Add list-query indexes on hackathons for organization, start_date, and registration_deadline."""
from alembic import op

revision = "b8c9d0e1f2a3"
down_revision = "a2b3c4d5e6f7"
branch_labels = depends_on = None


def upgrade() -> None:
    op.create_index(op.f("ix_hackathons_organization_id"), "hackathons", ["organization_id"], unique=False)
    op.create_index(op.f("ix_hackathons_start_date"), "hackathons", ["start_date"], unique=False)
    op.create_index(op.f("ix_hackathons_registration_deadline"), "hackathons", ["registration_deadline"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_hackathons_registration_deadline"), table_name="hackathons")
    op.drop_index(op.f("ix_hackathons_start_date"), table_name="hackathons")
    op.drop_index(op.f("ix_hackathons_organization_id"), table_name="hackathons")
