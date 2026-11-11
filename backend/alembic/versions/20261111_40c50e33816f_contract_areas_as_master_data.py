"""contract areas as master data

Areas (Bereiche) become editable per household instead of a fixed list in the
code. Contract types keep storing the area key (energy, mobility …), so data,
drilldown links and check rules stay valid; names now come from contract_area.
Every existing household gets the former eight areas plus "Business". The
Metabase views take the area name from the table instead of a CASE in SQL.

Revision ID: 40c50e33816f
Revises: f30e611b36d9
Create Date: 2026-11-11
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision: str = "40c50e33816f"
down_revision: str | Sequence[str] | None = "f30e611b36d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AREAS = [
    ("energy", "Energie"),
    ("insurance", "Absicherung"),
    ("housing", "Wohnen"),
    ("mobility", "Mobilität"),
    ("communication", "Kommunikation"),
    ("finance", "Finanzen"),
    ("leisure", "Freizeit"),
    ("health", "Gesundheit"),
    ("business", "Business"),
]

AREA_NAME = """COALESCE(
    (SELECT a.name FROM contract_area a
     WHERE a.household_id = c.household_id AND a.key = ct.area),
    'Ohne Bereich')::text"""


def _previous_views():
    path = Path(__file__).with_name("20261110_5d09f52a9e9b_metabase_views_with_labels_and_links.py")
    spec = importlib.util.spec_from_file_location("views_5d09f52a9e9b", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def upgrade() -> None:
    op.create_table(
        "contract_area",
        sa.Column("key", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["household.id"],
            name=op.f("fk_contract_area_household_id_household"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contract_area")),
        sa.UniqueConstraint("household_id", "key", name=op.f("uq_contract_area_household_id")),
    )
    op.create_index(
        op.f("ix_contract_area_household_id"), "contract_area", ["household_id"], unique=False
    )
    values = ", ".join(
        f"('{key}', '{name}', {position})" for position, (key, name) in enumerate(AREAS)
    )
    op.execute(
        "INSERT INTO contract_area (id, household_id, key, name, position) "
        "SELECT gen_random_uuid(), h.id, v.key, v.name, v.position "
        f"FROM household h CROSS JOIN (VALUES {values}) AS v(key, name, position)"
    )
    previous = _previous_views()
    previous.AREA = AREA_NAME
    for name, sql in previous._views().items():
        op.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
    op.execute(previous.GRANT_READ)


def downgrade() -> None:
    previous = _previous_views()  # fresh module: original CASE expression
    for name, sql in previous._views().items():
        op.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
    op.execute(previous.GRANT_READ)
    op.drop_index(op.f("ix_contract_area_household_id"), table_name="contract_area")
    op.drop_table("contract_area")
