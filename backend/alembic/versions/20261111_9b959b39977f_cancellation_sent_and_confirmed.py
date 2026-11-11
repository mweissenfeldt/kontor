"""cancellation sent and confirmed

Status "gekündigt, Bestätigung offen" (SPEC.md, Stufe 2): when the letter was
sent and when the provider confirmed the cancellation.

Revision ID: 9b959b39977f
Revises: 40c50e33816f
Create Date: 2026-11-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9b959b39977f"
down_revision: str | Sequence[str] | None = "40c50e33816f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("contract", sa.Column("cancellation_sent_on", sa.Date(), nullable=True))
    op.add_column("contract", sa.Column("cancellation_confirmed_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("contract", "cancellation_confirmed_on")
    op.drop_column("contract", "cancellation_sent_on")
