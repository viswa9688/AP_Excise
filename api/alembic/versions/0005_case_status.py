"""Constrain case status to the fixed set.

Revision ID: 0005_case_status
Revises: 0004_resolution
Create Date: 2026-10-10

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_case_status"
down_revision: str | None = "0004_resolution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_cases_status",
        "cases",
        "status IN ('open', 'under_investigation', 'chargesheet_filed', 'closed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_cases_status", "cases", type_="check")
