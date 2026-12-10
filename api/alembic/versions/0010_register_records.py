"""Stations and FIR register details on cases.

Revision ID: 0010_register_records
Revises: 0009_drafts
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_register_records"
down_revision: str | None = "0009_drafts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "district_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("districts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("code", sa.Text(), nullable=False, unique=True),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_te", sa.Text(), nullable=False),
    )
    op.create_index("ix_stations_district", "stations", ["district_id"])
    op.add_column(
        "cases",
        sa.Column(
            "station_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stations.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.add_column("cases", sa.Column("offence_on", sa.Date(), nullable=True))
    op.add_column("cases", sa.Column("nature_of_crime", sa.Text(), nullable=True))
    op.add_column("cases", sa.Column("detected_by", sa.Text(), nullable=True))
    op.add_column("cases", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("cases", sa.Column("longitude", sa.Float(), nullable=True))
    op.add_column("cases", sa.Column("source", sa.Text(), nullable=False, server_default="manual"))
    op.create_check_constraint("ck_cases_source", "cases", "source IN ('manual', 'register')")
    op.create_index("ix_cases_station", "cases", ["station_id"])
    op.create_index("ix_cases_nature", "cases", ["nature_of_crime"])
    op.create_index("ix_cases_offence_on", "cases", ["offence_on"])


def downgrade() -> None:
    op.drop_index("ix_cases_offence_on", table_name="cases")
    op.drop_index("ix_cases_nature", table_name="cases")
    op.drop_index("ix_cases_station", table_name="cases")
    op.drop_constraint("ck_cases_source", "cases", type_="check")
    for column in (
        "source",
        "longitude",
        "latitude",
        "detected_by",
        "nature_of_crime",
        "offence_on",
        "station_id",
    ):
        op.drop_column("cases", column)
    op.drop_index("ix_stations_district", table_name="stations")
    op.drop_table("stations")
