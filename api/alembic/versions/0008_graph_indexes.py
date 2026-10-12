"""Indexes for person neighbourhood reads.

Revision ID: 0008_graph_indexes
Revises: 0007_statutes
Create Date: 2026-10-12

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_graph_indexes"
down_revision: str | None = "0007_statutes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_appearances_status_person", "appearances", ["status", "person_id"])
    op.create_index("ix_documents_case", "documents", ["case_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_case", table_name="documents")
    op.drop_index("ix_appearances_status_person", table_name="appearances")
