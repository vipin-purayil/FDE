"""Support IND and align India country codes across HR tables.

Revision ID: 0003_country_codes
Revises: 0002_hr_catalog
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_country_codes"
down_revision = "0002_hr_catalog"
branch_labels = None
depends_on = None

TABLES = ("employees", "locations", "policies", "holidays")


def upgrade() -> None:
    for table_name in TABLES:
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column("country_code", existing_type=sa.String(2), type_=sa.String(3))
        table = sa.table(table_name, sa.column("country_code", sa.String(3)))
        op.execute(table.update().where(table.c.country_code == "IN").values(country_code="IND"))


def downgrade() -> None:
    for table_name in TABLES:
        table = sa.table(table_name, sa.column("country_code", sa.String(3)))
        op.execute(table.update().where(table.c.country_code == "IND").values(country_code="IN"))
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column("country_code", existing_type=sa.String(3), type_=sa.String(2))
