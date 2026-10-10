"""Persons, appearances, and append-only resolution decisions.

Revision ID: 0004_resolution
Revises: 0003_review
Create Date: 2026-10-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_resolution"
down_revision: str | None = "0003_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "persons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_table(
        "appearances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("person_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("district_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("accused_path", sa.Text(), nullable=False),
        sa.Column("offence_year", sa.Integer(), nullable=True),
        sa.Column("facts", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["person_id"], ["persons.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["district_id"], ["districts.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "status IN ('active', 'provisional', 'superseded')",
            name="ck_appearances_status",
        ),
    )
    op.create_index("ix_appearances_person", "appearances", ["person_id"])
    op.create_index("ix_appearances_document", "appearances", ["document_id"])
    op.create_table(
        "resolution_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("reason_codes", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("against_codes", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("pair", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("moved", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("left_appearance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("right_appearance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reverses_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["left_appearance_id"], ["appearances.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["right_appearance_id"], ["appearances.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reverses_id"], ["resolution_decisions.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "kind IN ('auto_link', 'queue', 'confirm', 'reject', "
            "'later', 'merge', 'split', 'undo')",
            name="ck_resolution_decisions_kind",
        ),
    )
    op.create_index("ix_resolution_decisions_kind", "resolution_decisions", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_resolution_decisions_kind", table_name="resolution_decisions")
    op.drop_table("resolution_decisions")
    op.drop_index("ix_appearances_document", table_name="appearances")
    op.drop_index("ix_appearances_person", table_name="appearances")
    op.drop_table("appearances")
    op.drop_table("persons")
