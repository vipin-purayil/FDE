"""Add grade, location, policy and holiday tables.

Revision ID: 0002_hr_catalog
Revises: 0001_employees
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_hr_catalog"
down_revision = "0001_employees"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "grades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_grades_code", "grades", ["code"], unique=True)
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_locations_code", "locations", ["code"], unique=True)
    op.create_index("ix_locations_country_code", "locations", ["country_code"])
    op.create_table(
        "policies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_policies_code", "policies", ["code"], unique=True)
    op.create_index("ix_policies_country_code", "policies", ["country_code"])
    op.create_table(
        "holidays",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("is_optional", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_holidays_country_code", "holidays", ["country_code"])
    op.create_index("ix_holidays_holiday_date", "holidays", ["holiday_date"])


def downgrade() -> None:
    op.drop_index("ix_holidays_holiday_date", table_name="holidays")
    op.drop_index("ix_holidays_country_code", table_name="holidays")
    op.drop_table("holidays")
    op.drop_index("ix_policies_country_code", table_name="policies")
    op.drop_index("ix_policies_code", table_name="policies")
    op.drop_table("policies")
    op.drop_index("ix_locations_country_code", table_name="locations")
    op.drop_index("ix_locations_code", table_name="locations")
    op.drop_table("locations")
    op.drop_index("ix_grades_code", table_name="grades")
    op.drop_table("grades")
