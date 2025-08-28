"""Create Document and ContentOptimization table.

Revision ID: fe8068987e90
Revises: 6977989f1ee3
Create Date: 2025-07-29 13:02:36.087702
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fe8068987e90"
down_revision: str | None = "6977989f1ee3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --------------------------------------------------------------------------- #
# UPGRADE                                                                     #
# --------------------------------------------------------------------------- #
def upgrade() -> None:
    # 1) parent table ----------------------------------------------------------
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "type",
            sa.Enum("BRIEF", "CONTENT_OPTIMIZATION", name="document_type"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
    )
    op.create_index(op.f("ix_documents_created_by_id"), "documents", ["created_by_id"])
    op.create_index(op.f("ix_documents_updated_by_id"), "documents", ["updated_by_id"])
    op.create_index(op.f("ix_documents_tenant_id"), "documents", ["tenant_id"])

    # 2) seed parent rows for existing briefs ----------------------------------
    op.execute(
        """
        INSERT INTO documents (id, type, tenant_id, created_by_id, updated_by_id,
                               created_at, updated_at, is_deleted)
        SELECT id,
               'BRIEF',
               tenant_id,
               created_by_id,
               updated_by_id,
               created_at,
               updated_at,
               is_deleted
        FROM brief;
        """
    )

    op.execute("""
        SELECT setval(
            pg_get_serial_sequence('documents', 'id'),
            (SELECT COALESCE(MAX(id), 1) FROM documents)
        );
    """)

    # 3) content_optimization child table --------------------------------------
    op.create_table(
        "content_optimization",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("brief_id", sa.Integer(), nullable=True, index=True),
        sa.Column("page_snapshot_id", sa.Integer(), nullable=False, index=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.ForeignKeyConstraint(["id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["brief_id"], ["brief.id"]),
        sa.ForeignKeyConstraint(["page_snapshot_id"], ["page_snapshot.id"]),
    )
    op.create_index(op.f("ix_content_optimization_id"), "content_optimization", ["id"], unique=False)

    # 4) swap audit columns on BRIEF -------------------------------------------
    op.drop_index("ix_brief_created_by_id", table_name="brief")
    op.drop_index("ix_brief_updated_by_id", table_name="brief")
    op.drop_index("ix_brief_tenant_id", table_name="brief")
    op.drop_constraint("brief_created_by_id_fkey", "brief", type_="foreignkey")
    op.drop_constraint("brief_updated_by_id_fkey", "brief", type_="foreignkey")
    op.drop_constraint("brief_tenant_id_fkey", "brief", type_="foreignkey")

    op.create_foreign_key(
        "fk_brief_documents_id",  # ← named FK
        "brief",
        "documents",
        ["id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_column("brief", "tenant_id")  # no longer needed
    op.drop_column("brief", "created_by_id")
    op.drop_column("brief", "updated_by_id")
    op.drop_column("brief", "created_at")
    op.drop_column("brief", "updated_at")
    op.drop_column("brief", "is_deleted")

    # 5) Unrelated cleanup ---------------------------------------------------
    op.alter_column("competitor_snapshot_keywords", "is_deleted", existing_type=sa.BOOLEAN(), nullable=False)
    op.alter_column("competitor_snapshots", "is_deleted", existing_type=sa.BOOLEAN(), nullable=False)
    op.alter_column("tenant_users", "is_deleted", existing_type=sa.BOOLEAN(), nullable=False)
    op.alter_column("tenants", "is_deleted", existing_type=sa.BOOLEAN(), nullable=False)


# --------------------------------------------------------------------------- #
# DOWNGRADE                                                                   #
# --------------------------------------------------------------------------- #
def downgrade() -> None:
    # ------------------------------------------------------------------ #
    # 1)  add columns as nullable (or with a temp default)               #
    # ------------------------------------------------------------------ #
    op.add_column(
        "brief",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            nullable=True,  # <-- allow NULL for now
            server_default=sa.text("false"),
        ),
    )  # temp default

    op.add_column("brief", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("brief", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("brief", sa.Column("updated_by_id", sa.Integer(), nullable=True))

    op.add_column("brief", sa.Column("created_by_id", sa.Integer(), nullable=True))

    op.add_column("brief", sa.Column("tenant_id", sa.Integer(), nullable=True))

    # ------------------------------------------------------------------ #
    # 2)  repopulate from documents BEFORE dropping the FK               #
    # ------------------------------------------------------------------ #
    op.execute(
        """
        UPDATE brief AS b
        SET    tenant_id     = d.tenant_id,
               created_by_id = d.created_by_id,
               updated_by_id = d.updated_by_id,
               created_at    = d.created_at,
               updated_at    = d.updated_at,
               is_deleted    = d.is_deleted
        FROM   documents AS d
        WHERE  d.id = b.id AND d.type = 'BRIEF';
        """
    )

    # ------------------------------------------------------------------ #
    # 3)  restore original NOT‑NULL + FKs + indexes                      #
    # ------------------------------------------------------------------ #
    # 3a) tighten the NULLability back to the old contract
    op.alter_column("brief", "is_deleted", nullable=False)
    op.alter_column("brief", "created_at", nullable=False)
    op.alter_column("brief", "updated_at", nullable=False)
    op.alter_column("brief", "created_by_id", nullable=False)
    # updated_by_id stays nullable by design

    # 3b) clean up the temporary default
    op.alter_column("brief", "is_deleted", server_default=None)

    # 3c) drop the FK to documents and restore user‑based FKs / indexes
    op.drop_constraint("fk_brief_documents_id", "brief", type_="foreignkey")

    op.create_foreign_key("brief_created_by_id_fkey", "brief", "users", ["created_by_id"], ["id"])
    op.create_foreign_key("brief_updated_by_id_fkey", "brief", "users", ["updated_by_id"], ["id"])
    op.create_foreign_key("brief_tenant_id_fkey", "brief", "tenants", ["tenant_id"], ["id"])

    op.create_index("ix_brief_created_by_id", "brief", ["created_by_id"])
    op.create_index("ix_brief_updated_by_id", "brief", ["updated_by_id"])
    op.create_index("ix_brief_tenant_id", "brief", ["tenant_id"])

    # ------------------------------------------------------------------ #
    # 4)  now safe to drop child & parent tables                         #
    # ------------------------------------------------------------------ #
    op.drop_table("content_optimization")

    op.drop_index(op.f("ix_documents_updated_by_id"), table_name="documents")
    op.drop_index(op.f("ix_documents_created_by_id"), table_name="documents")
    op.drop_table("documents")
    op.execute("DROP TYPE document_type;")

    # ------------------------------------------------------------------ #
    # 5)  Unrelated cleanup                                               #
    # ------------------------------------------------------------------ #
    op.alter_column("tenants", "is_deleted", existing_type=sa.BOOLEAN(), nullable=True)
    op.alter_column("tenant_users", "is_deleted", existing_type=sa.BOOLEAN(), nullable=True)
    op.alter_column("competitor_snapshots", "is_deleted", existing_type=sa.BOOLEAN(), nullable=True)
    op.alter_column("competitor_snapshot_keywords", "is_deleted", existing_type=sa.BOOLEAN(), nullable=True)
