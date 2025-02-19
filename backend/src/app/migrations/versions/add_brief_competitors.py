"""add brief competitors table

Revision ID: add_brief_competitors
Revises: # will be set by alembic
Create Date: 2024-02-19 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'add_brief_competitors'
down_revision = None  # will be set by alembic
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create brief_competitors table
    op.create_table(
        'brief_competitors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('brief_id', sa.Integer(), nullable=False),
        sa.Column('competitor_page_id', sa.Integer(), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('source', sa.String(20), nullable=False, server_default='serp'),
        sa.Column('first_seen', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('last_seen', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('latest_rank', sa.Integer(), nullable=True),
        sa.Column('latest_serp_check', sa.DateTime(timezone=True), nullable=True),
        sa.Column('competitor_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['brief_id'], ['brief.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['competitor_page_id'], ['competitor_pages.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('brief_id', 'competitor_page_id', name='uq_brief_competitor')
    )
    
    # Create indices for better query performance
    op.create_index(
        'ix_brief_competitors_brief_id',
        'brief_competitors',
        ['brief_id']
    )
    op.create_index(
        'ix_brief_competitors_competitor_page_id',
        'brief_competitors',
        ['competitor_page_id']
    )
    op.create_index(
        'ix_brief_competitors_is_primary',
        'brief_competitors',
        ['is_primary']
    )
    op.create_index(
        'ix_brief_competitors_latest_rank',
        'brief_competitors',
        ['latest_rank']
    )


def downgrade() -> None:
    # Drop indices first
    op.drop_index('ix_brief_competitors_latest_rank')
    op.drop_index('ix_brief_competitors_is_primary')
    op.drop_index('ix_brief_competitors_competitor_page_id')
    op.drop_index('ix_brief_competitors_brief_id')
    
    # Drop the table
    op.drop_table('brief_competitors') 