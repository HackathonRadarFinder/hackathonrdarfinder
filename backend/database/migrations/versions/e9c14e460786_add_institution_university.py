"""add institution university

Revision ID: e9c14e460786
Revises: f1a2b3c4d5e6
Create Date: 2026-11-29 19:46:23.632242

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9c14e460786'
down_revision: Union[str, Sequence[str], None] = 'f1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.add_column('institutions', sa.Column('university', sa.String(255), nullable=True))
    op.add_column('institutions', sa.Column('country', sa.String(100), nullable=False, server_default='India'))
    op.add_column('institutions', sa.Column('external_id', sa.String(120), nullable=True))
    op.create_index('ix_institutions_external_id', 'institutions', ['external_id'], unique=False)

def downgrade():
    op.drop_index('ix_institutions_external_id', table_name='institutions')
    op.drop_column('institutions', 'external_id')
    op.drop_column('institutions', 'country')
    op.drop_column('institutions', 'university')