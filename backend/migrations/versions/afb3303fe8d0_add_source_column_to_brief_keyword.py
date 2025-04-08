"""add_source_column_to_brief_keyword

Revision ID: afb3303fe8d0
Revises: 918eff8fc722
Create Date: 2025-03-21 19:40:12.537318

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'afb3303fe8d0'
down_revision: Union[str, None] = '918eff8fc722'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add source column to brief_keyword table
    op.add_column('brief_keyword', sa.Column('source', sa.String(50), nullable=True))


def downgrade() -> None:
    # Remove source column from brief_keyword table
    op.drop_column('brief_keyword', 'source')
