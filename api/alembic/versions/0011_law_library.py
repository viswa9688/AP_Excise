"""Law library passages with full-text and trigram search.

Revision ID: 0011_law_library
Revises: 0010_register_records
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_law_library"
down_revision: str | None = "0010_register_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TSV = (
    "setweight(to_tsvector('english', coalesce(label, '') || ' ' || coalesce(heading, '')), 'A')"
    " || setweight(to_tsvector('english', coalesce(body, '')), 'B')"
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "library_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("short_name", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("dated", sa.Date(), nullable=True),
        sa.Column("file", sa.Text(), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("keywords", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("loaded_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('act', 'go')", name="ck_library_documents_kind"),
    )
    op.create_table(
        "library_passages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("library_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False, server_default=""),
        sa.Column("section_key", sa.Text(), nullable=False, server_default=""),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False, server_default=""),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tsv", postgresql.TSVECTOR(), sa.Computed(TSV, persisted=True)),
    )
    op.create_index("ix_library_passages_tsv", "library_passages", ["tsv"], postgresql_using="gin")
    op.create_index(
        "ix_library_passages_heading_trgm",
        "library_passages",
        ["heading"],
        postgresql_using="gin",
        postgresql_ops={"heading": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_library_passages_section", "library_passages", ["document_id", "section_key"]
    )


def downgrade() -> None:
    op.drop_index("ix_library_passages_section", table_name="library_passages")
    op.drop_index("ix_library_passages_heading_trgm", table_name="library_passages")
    op.drop_index("ix_library_passages_tsv", table_name="library_passages")
    op.drop_table("library_passages")
    op.drop_table("library_documents")
