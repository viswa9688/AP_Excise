"""Review status and an append-only correction log.

Revision ID: 0003_review
Revises: 0002_document_steps
Create Date: 2026-10-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_review"
down_revision: str | None = "0002_document_steps"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("review_status", sa.Text(), nullable=False, server_default="open"),
    )
    op.add_column(
        "documents",
        sa.Column("review_revision", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "documents",
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_documents_reviewed_by",
        "documents",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_documents_review_status",
        "documents",
        "review_status IN ('open', 'in_review', 'reviewed')",
    )
    op.create_table(
        "field_corrections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("source_start", sa.Integer(), nullable=True),
        sa.Column("source_end", sa.Integer(), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('correct', 'confirm', 'revert', 'add', 'remove')",
            name="ck_field_corrections_kind",
        ),
    )
    op.create_index("ix_field_corrections_document", "field_corrections", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_field_corrections_document", table_name="field_corrections")
    op.drop_table("field_corrections")
    op.drop_constraint("ck_documents_review_status", "documents", type_="check")
    op.drop_constraint("fk_documents_reviewed_by", "documents", type_="foreignkey")
    op.drop_column("documents", "reviewed_at")
    op.drop_column("documents", "reviewed_by")
    op.drop_column("documents", "review_revision")
    op.drop_column("documents", "review_status")
