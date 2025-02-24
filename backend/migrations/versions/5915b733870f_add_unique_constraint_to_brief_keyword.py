"""add_unique_constraint_to_brief_keyword

Revision ID: 5915b733870f
Revises: ff1dae054264
Create Date: 2025-02-24 15:01:21.855377

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5915b733870f'
down_revision: Union[str, None] = 'ff1dae054264'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
