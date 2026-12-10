"""Add issue report source tracking."""

from alembic import op
import sqlalchemy as sa


revision = "d2e3f4a5b6c7"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "issue_report_sources",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "issue_report_id",
            sa.Integer(),
            sa.ForeignKey("issue_reports.id"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("discovery_sources.source_id"),
            nullable=False,
        ),
        sa.Column(
            "discovery_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("discovery_runs.id"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("processing_result", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "issue_report_id",
            "source_id",
            name="uq_issue_report_source",
        ),
    )

    op.create_index(
        "ix_issue_report_sources_id",
        "issue_report_sources",
        ["id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_issue_report_sources_id",
        table_name="issue_report_sources",
    )
    op.drop_table("issue_report_sources")