"""metabase views

Read-only reporting views for Metabase (SPEC.md, "Integrationen"). Metabase
connects with its own role that may only read these views
(`python -m app.cli metabase-user`).

Revision ID: 9f0724f957b1
Revises: 6c19b313574a
Create Date: 2026-11-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "9f0724f957b1"
down_revision: str | Sequence[str] | None = "6c19b313574a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VIEWS = {
    # Current monthly cost per contract: latest valid price per kind, fixed kinds only.
    "v_kosten_monat": """
        SELECT c.household_id, c.id AS contract_id, c.title, c.status,
               ct.name AS contract_type, ct.area,
               p.name AS holder, pr.name AS provider,
               COALESCE(SUM(lp.amount / lp.interval_months), 0)::numeric(12, 2) AS monthly_cost
        FROM contract c
        LEFT JOIN contract_type ct ON ct.id = c.contract_type_id
        LEFT JOIN person p ON p.id = c.holder_person_id
        LEFT JOIN provider pr ON pr.id = c.provider_id
        LEFT JOIN LATERAL (
            SELECT DISTINCT ON (pp.kind) pp.amount, pp.interval_months
            FROM price_period pp
            WHERE pp.contract_id = c.id AND pp.valid_from <= CURRENT_DATE
              AND pp.kind IN ('premium', 'installment', 'base_price')
            ORDER BY pp.kind, pp.valid_from DESC
        ) lp ON TRUE
        GROUP BY c.household_id, c.id, c.title, c.status, ct.name, ct.area, p.name, pr.name
    """,
    "v_kosten_bereich": """
        SELECT household_id, COALESCE(area, 'ohne') AS area,
               COUNT(*) AS contracts,
               SUM(monthly_cost)::numeric(12, 2) AS monthly_cost,
               (SUM(monthly_cost) * 12)::numeric(12, 2) AS yearly_cost
        FROM v_kosten_monat
        WHERE status IN ('active', 'cancelled')
        GROUP BY household_id, COALESCE(area, 'ohne')
    """,
    "v_preisverlauf": """
        SELECT c.household_id, c.id AS contract_id, c.title, pp.kind, pp.valid_from,
               pp.amount, pp.interval_months,
               (pp.amount / pp.interval_months)::numeric(12, 2) AS monthly_amount
        FROM price_period pp
        JOIN contract c ON c.id = pp.contract_id
    """,
    "v_fristen": """
        SELECT c.household_id, c.id AS contract_id, c.title, d.kind, d.due_date,
               d.status, d.is_calculated, d.rule
        FROM deadline d
        JOIN contract c ON c.id = d.contract_id
    """,
    "v_verbrauch_jahr": """
        SELECT o.household_id, o.id AS object_id, o.label, mr.unit,
               EXTRACT(YEAR FROM mr.read_on)::int AS year,
               (MAX(mr.value) - MIN(mr.value))::numeric(14, 3) AS consumption
        FROM meter_reading mr
        JOIN household_object o ON o.id = mr.object_id
        GROUP BY o.household_id, o.id, o.label, mr.unit, EXTRACT(YEAR FROM mr.read_on)
    """,
}


def upgrade() -> None:
    for name, sql in VIEWS.items():
        op.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")


def downgrade() -> None:
    for name in reversed(list(VIEWS)):
        op.execute(f"DROP VIEW IF EXISTS {name}")
