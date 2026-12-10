"""Persist scheduler passes even when no source is due."""
from alembic import op
import sqlalchemy as sa

revision = 'f2c3d4e5f6a7'
down_revision = 'b1c2d3e4f5a6'
branch_labels = depends_on = None


def upgrade():
    op.create_table('worker_heartbeats',
        sa.Column('worker_name', sa.String(100), primary_key=True),
        sa.Column('status', sa.String(32), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('error_code', sa.String(64)))


def downgrade():
    op.drop_table('worker_heartbeats')