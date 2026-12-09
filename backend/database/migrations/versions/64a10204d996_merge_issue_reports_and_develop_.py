"""merge issue reports and develop migrations

Revision ID: 64a10204d996
Revises: d0e1f2a3b4c5, d2e3f4a5b6c7
Create Date: 2026-12-08 18:08:24.608487

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '64a10204d996'
down_revision: Union[str, Sequence[str], None] = ('b1c2d3e4f5a6', 'd2e3f4a5b6c7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
