"""document belongs to household

Documents can now wait in the intake without a contract ("Aus Dokument
anlegen"), so they need their own household for scoping. Existing rows take
the household of their contract.

Revision ID: f30e611b36d9
Revises: 73af5639cf4e
Create Date: 2026-11-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f30e611b36d9"
down_revision: str | Sequence[str] | None = "73af5639cf4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK = "fk_document_household_id_household"
IX = "ix_document_household_id"


def upgrade() -> None:
    op.add_column("document", sa.Column("household_id", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE document d SET household_id = c.household_id FROM contract c "
        "WHERE c.id = d.contract_id"
    )
    op.execute("DELETE FROM document WHERE household_id IS NULL")  # orphans, none expected
    op.alter_column("document", "household_id", nullable=False)
    op.create_index(op.f(IX), "document", ["household_id"], unique=False)
    op.create_foreign_key(
        op.f(FK), "document", "household", ["household_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(FK), "document", type_="foreignkey")
    op.drop_index(op.f(IX), table_name="document")
    op.drop_column("document", "household_id")
