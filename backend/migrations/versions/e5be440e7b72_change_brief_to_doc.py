"""Change brief to doc.

Revision ID: e5be440e7b72
Revises: 79e27e38da22
Create Date: 2025-09-01 07:58:13.270707

This migration:
- Changes various tables to use document_id instead of brief_id
- Fixes ambiguous foreign key relationships between Brief and ContentOptimization
  (Note: ContentOptimization table was created in fe8068987e90, no schema changes needed here)
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e5be440e7b72'
down_revision: str | None = "031c350217e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1) Backfill document_id from brief_id while both columns exist
    #    (guard with join to brief to ensure we only copy real Briefs)
    op.execute(
        """
        UPDATE brief_competitors bc
        SET document_id = bc.brief_id
        FROM brief b
        WHERE b.id = bc.brief_id
          AND (bc.document_id IS DISTINCT FROM bc.brief_id)
    """
    )
    op.execute(
        """
        UPDATE brief_keyword bk
        SET document_id = bk.brief_id
        FROM brief b
        WHERE b.id = bk.brief_id
          AND (bk.document_id IS DISTINCT FROM bk.brief_id)
    """
    )
    op.execute(
        """
        UPDATE brief_sections bs
        SET document_id = bs.brief_id
        FROM brief b
        WHERE b.id = bs.brief_id
          AND (bs.document_id IS DISTINCT FROM bs.brief_id)
    """
    )
    op.execute(
        """
        UPDATE serp_query sq
        SET document_id = sq.brief_id
        FROM brief b
        WHERE b.id = sq.brief_id
          AND (sq.document_id IS DISTINCT FROM sq.brief_id)
    """
    )
    op.execute(
        """
        UPDATE tracked_pages tp
        SET document_id = tp.brief_id
        FROM brief b
        WHERE b.id = tp.brief_id
          AND (tp.document_id IS DISTINCT FROM tp.brief_id)
    """
    )

    # 2) Now apply the schema changes

    # --- brief_competitors ---
    op.alter_column(
        "brief_competitors", "document_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.drop_constraint(op.f('uq_brief_competitor'), 'brief_competitors', type_='unique')
    op.create_unique_constraint('uq_document_competitor', 'brief_competitors', ['document_id', 'competitor_page_id'])
    op.drop_constraint(op.f('brief_competitors_brief_id_fkey'), 'brief_competitors', type_='foreignkey')
    op.drop_column('brief_competitors', 'brief_id')

    # --- brief_keyword ---
    op.alter_column(
        "brief_keyword", "document_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.drop_index(op.f('ix_brief_keyword_brief_id'), table_name='brief_keyword')
    op.drop_constraint(op.f('uq_brief_keyword'), 'brief_keyword', type_='unique')
    op.create_unique_constraint('uq_document_keyword', 'brief_keyword', ['document_id', 'keyword_id'])
    op.drop_constraint(op.f('brief_keyword_brief_id_fkey'), 'brief_keyword', type_='foreignkey')
    op.drop_column('brief_keyword', 'brief_id')

    # --- brief_sections ---
    op.alter_column(
        "brief_sections", "document_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.drop_index(op.f('ix_brief_sections_brief_id'), table_name='brief_sections')
    op.drop_constraint(op.f('brief_sections_brief_id_fkey'), 'brief_sections', type_='foreignkey')
    op.drop_column('brief_sections', 'brief_id')

    # --- page_content ---
    # target_type and target_id columns already exist in page_content - skipping

    # --- serp_query ---
    op.alter_column(
        "serp_query", "document_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.drop_constraint(op.f('serp_query_brief_id_fkey'), 'serp_query', type_='foreignkey')
    op.drop_column('serp_query', 'brief_id')

    # --- tracked_pages ---
    # tracked_pages.brief_id was nullable historically; we keep document_id's nullability as-is unless you want to harden it.
    op.drop_constraint(op.f('tracked_pages_brief_id_fkey'), 'tracked_pages', type_='foreignkey')
    op.drop_column("tracked_pages", "brief_id")


def downgrade() -> None:
    # --- tracked_pages ---
    op.add_column(
        "tracked_pages",
        sa.Column("brief_id", sa.INTEGER(), nullable=True),
    )
    # backfill from document_id where document is a Brief
    op.execute(
        """
        UPDATE tracked_pages tp
        SET brief_id = tp.document_id
        FROM brief b
        WHERE b.id = tp.document_id
    """
    )
    op.create_foreign_key(
        op.f("tracked_pages_brief_id_fkey"),
        "tracked_pages",
        "brief",
        ["brief_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # (tracked_pages.brief_id was nullable before; keep it nullable)
    # no change to tracked_pages.document_id here

    # --- serp_query ---
    op.add_column(
        "serp_query",
        sa.Column("brief_id", sa.INTEGER(), nullable=True),
    )
    op.execute(
        """
        UPDATE serp_query sq
        SET brief_id = sq.document_id
        FROM brief b
        WHERE b.id = sq.document_id
    """
    )
    op.alter_column(
        "serp_query", "brief_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.create_foreign_key(
        op.f("serp_query_brief_id_fkey"),
        "serp_query",
        "brief",
        ["brief_id"],
        ["id"],
    )
    # allow document_id to be nullable again (pre-change state)
    op.alter_column(
        "serp_query", "document_id", existing_type=sa.INTEGER(), nullable=True
    )

    # --- brief_sections ---
    op.add_column(
        "brief_sections",
        sa.Column("brief_id", sa.Integer(), nullable=True),
    )
    op.execute(
        """
        UPDATE brief_sections bs
        SET brief_id = bs.document_id
        FROM brief b
        WHERE b.id = bs.document_id
    """
    )
    op.alter_column(
        "brief_sections", "brief_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.create_foreign_key(
        op.f("brief_sections_brief_id_fkey"),
        "brief_sections",
        "brief",
        ["brief_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_brief_sections_brief_id"),
        "brief_sections",
        ["brief_id"],
        unique=False,
    )
    op.alter_column(
        "brief_sections", "document_id", existing_type=sa.INTEGER(), nullable=True
    )

    # --- brief_keyword ---
    op.add_column(
        "brief_keyword",
        sa.Column("brief_id", sa.Integer(), nullable=True),
    )
    # drop the document-based unique before we repopulate/replace
    op.drop_constraint("uq_document_keyword", "brief_keyword", type_="unique")
    op.execute(
        """
        UPDATE brief_keyword bk
        SET brief_id = bk.document_id
        FROM brief b
        WHERE b.id = bk.document_id
    """
    )
    op.alter_column(
        "brief_keyword", "brief_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.create_foreign_key(
        op.f("brief_keyword_brief_id_fkey"),
        "brief_keyword",
        "brief",
        ["brief_id"],
        ["id"],
    )
    op.create_unique_constraint(
        op.f("uq_brief_keyword"),
        "brief_keyword",
        ["brief_id", "keyword_id"],
        postgresql_nulls_not_distinct=False,
    )
    op.create_index(
        op.f("ix_brief_keyword_brief_id"),
        "brief_keyword",
        ["brief_id"],
        unique=False,
    )
    op.alter_column(
        "brief_keyword", "document_id", existing_type=sa.INTEGER(), nullable=True
    )

    # --- brief_competitors ---
    op.add_column(
        "brief_competitors",
        sa.Column("brief_id", sa.Integer(), nullable=True),
    )
    # drop the document-based unique before switching back
    op.drop_constraint("uq_document_competitor", "brief_competitors", type_="unique")
    op.execute(
        """
        UPDATE brief_competitors bc
        SET brief_id = bc.document_id
        FROM brief b
        WHERE b.id = bc.document_id
    """
    )
    op.alter_column(
        "brief_competitors", "brief_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.create_foreign_key(
        op.f("brief_competitors_brief_id_fkey"),
        "brief_competitors",
        "brief",
        ["brief_id"],
        ["id"],
    )
    op.create_unique_constraint(
        op.f("uq_brief_competitor"),
        "brief_competitors",
        ["brief_id", "competitor_page_id"],
        postgresql_nulls_not_distinct=False,
    )
    op.alter_column(
        "brief_competitors", "document_id", existing_type=sa.INTEGER(), nullable=True
    )
