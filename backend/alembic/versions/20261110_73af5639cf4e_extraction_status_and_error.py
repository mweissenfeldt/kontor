"""extraction status and error

Revision ID: 73af5639cf4e
Revises: 5d09f52a9e9b
Create Date: 2026-11-10 21:00:55.796053

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "73af5639cf4e"
down_revision: str | Sequence[str] | None = "5d09f52a9e9b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FK = "fk_extraction_started_by_id_user_account"


def upgrade() -> None:
    status = sa.Enum(
        "running", "done", "failed", name="extractionstatus", native_enum=False, length=32
    )
    op.add_column("extraction", sa.Column("status", status, server_default="done", nullable=False))
    op.add_column("extraction", sa.Column("error", sa.Text(), nullable=True))
    op.add_column("extraction", sa.Column("started_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f(FK), "extraction", "user_account", ["started_by_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(FK), "extraction", type_="foreignkey")
    op.drop_column("extraction", "started_by_id")
    op.drop_column("extraction", "error")
    op.drop_column("extraction", "status")
