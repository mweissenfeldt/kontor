"""meter medium and readings per household

Consumption (SPEC.md, Stufe 2): meters get a medium (electricity, gas, water,
heat); readings belong to the household like every other table and can mark
the first reading of a replaced meter. Existing readings take the household of
their meter.

Revision ID: ba94200aaa7c
Revises: 9b959b39977f
Create Date: 2026-11-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "ba94200aaa7c"
down_revision: str | Sequence[str] | None = "9b959b39977f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK = "fk_meter_reading_household_id_household"
IX = "ix_meter_reading_household_id"


def upgrade() -> None:
    medium = sa.Enum(
        "electricity", "gas", "water", "heat", name="metermedium", native_enum=False, length=32
    )
    op.add_column("household_object", sa.Column("medium", medium, nullable=True))
    op.add_column(
        "meter_reading",
        sa.Column("new_meter", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("meter_reading", sa.Column("household_id", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE meter_reading r SET household_id = o.household_id "
        "FROM household_object o WHERE o.id = r.object_id"
    )
    op.alter_column("meter_reading", "household_id", nullable=False)
    op.create_index(op.f(IX), "meter_reading", ["household_id"], unique=False)
    op.create_foreign_key(
        op.f(FK), "meter_reading", "household", ["household_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(FK), "meter_reading", type_="foreignkey")
    op.drop_index(op.f(IX), table_name="meter_reading")
    op.drop_column("meter_reading", "household_id")
    op.drop_column("meter_reading", "new_meter")
    op.drop_column("household_object", "medium")
