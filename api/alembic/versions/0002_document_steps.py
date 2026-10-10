"""Document step results and a one-shot failure switch.

Revision ID: 0002_document_steps
Revises: 0001_initial
Create Date: 2026-10-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_document_steps"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("simulate_failure", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_documents_simulate_failure",
        "documents",
        "simulate_failure IS NULL OR simulate_failure IN ('ocr', 'extract')",
    )
    op.create_table(
        "document_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("step", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("plain_text", sa.Text(), nullable=True),
        sa.Column("raw_output", postgresql.JSONB(), nullable=True),
        sa.Column(
            "spans",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.CheckConstraint("step IN ('ocr', 'extract')", name="ck_document_steps_step"),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'failed')",
            name="ck_document_steps_status",
        ),
        sa.UniqueConstraint(
            "document_id",
            "attempt_number",
            "step",
            name="uq_document_steps_attempt",
        ),
    )


def downgrade() -> None:
    op.drop_table("document_steps")
    op.drop_constraint("ck_documents_simulate_failure", "documents", type_="check")
    op.drop_column("documents", "simulate_failure")
