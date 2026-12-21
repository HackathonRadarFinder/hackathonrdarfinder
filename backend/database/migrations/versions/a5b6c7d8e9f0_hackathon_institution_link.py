
"""DAT-05: institution matching metadata on hackathons."""

from alembic import op
import sqlalchemy as sa

revision = "a5b6c7d8e9f0"
down_revision = "d2e3f4a5b6c7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("hackathons") as batch:
        batch.add_column(sa.Column("external_institution_id", sa.String(120), nullable=True))
        batch.add_column(sa.Column("institution_country", sa.String(100), nullable=True))
        batch.add_column(sa.Column("institution_match_score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("institution_match_status", sa.String(30), nullable=True))
        batch.create_index(
            "ix_hackathons_external_institution_id",
            ["external_institution_id"]
        )


def downgrade():
    with op.batch_alter_table("hackathons") as batch:
        batch.drop_index("ix_hackathons_external_institution_id")
        batch.drop_column("institution_match_status")
        batch.drop_column("institution_match_score")
        batch.drop_column("institution_country")
        batch.drop_column("external_institution_id")
