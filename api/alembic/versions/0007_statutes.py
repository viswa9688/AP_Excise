"""Append-only statute corpora and section suggestions.

Revision ID: 0007_statutes
Revises: 0006_case_summaries
Create Date: 2026-10-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_statutes"
down_revision: str | None = "0006_case_summaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "statute_corpora",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("loaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_dir", sa.Text(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column(
            "loaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["loaded_by"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_table(
        "statute_acts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("corpus_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("short_name", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("commencement", sa.Date(), nullable=False),
        sa.Column("repeal", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.Text(), nullable=False, server_default="en"),
        sa.Column("synonyms", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.ForeignKeyConstraint(["corpus_id"], ["statute_corpora.id"], ondelete="RESTRICT"),
    )
    op.create_table(
        "statute_provisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("act_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("subsection", sa.Text(), nullable=False, server_default=""),
        sa.Column("heading", sa.Text(), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_file", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["act_id"], ["statute_acts.id"], ondelete="RESTRICT"),
    )
    op.create_table(
        "section_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("corpus_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("input_hash", sa.Text(), nullable=False),
        sa.Column("input_facts", postgresql.JSONB(), nullable=False),
        sa.Column("notices", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("suggestions", postgresql.JSONB(), nullable=False),
        sa.Column("dropped", postgresql.JSONB(), nullable=False),
        sa.Column("translations", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("translation_failed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False, server_default=""),
        sa.Column("prompt_version", sa.Text(), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("model_output", sa.Text(), nullable=False, server_default=""),
        sa.Column("usage", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generated_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["corpus_id"], ["statute_corpora.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["generated_by"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_table(
        "section_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("set_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("suggestion_id", sa.Text(), nullable=False),
        sa.Column("corpus_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("input_hash", sa.Text(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["set_id"], ["section_suggestions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["corpus_id"], ["statute_corpora.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "decision IN ('accept', 'reject', 'needs_legal_advice')",
            name="ck_section_decisions_decision",
        ),
    )


def downgrade() -> None:
    op.drop_table("section_decisions")
    op.drop_table("section_suggestions")
    op.drop_table("statute_provisions")
    op.drop_table("statute_acts")
    op.drop_table("statute_corpora")
