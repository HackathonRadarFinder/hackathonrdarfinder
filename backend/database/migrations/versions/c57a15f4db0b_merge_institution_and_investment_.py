"""merge institution and investment migrations

Revision ID: c57a15f4db0b
Revises: a2b3c4d5e6f7, e9c14e460786
Create Date: 2026-12-06 00:16:27.891903

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c57a15f4db0b'
down_revision: Union[str, Sequence[str], None] = ('a2b3c4d5e6f7', 'e9c14e460786')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
