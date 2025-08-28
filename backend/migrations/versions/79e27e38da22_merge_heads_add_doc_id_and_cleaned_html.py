"""merge heads: add doc id and cleaned html

Revision ID: 79e27e38da22
Revises: 031c350217e1, 16f15b313f26
Create Date: 2025-08-28 08:36:00.872691

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '79e27e38da22'
down_revision: Union[str, None] = ('031c350217e1', '16f15b313f26')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass