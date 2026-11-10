"""metabase views with labels and links

Adds German labels and a link to the contract in Kontor to the reporting
views, so Metabase questions can be built without SQL (which enables
drill-down) and every row leads back into Kontor. New columns are appended,
as CREATE OR REPLACE VIEW requires.

Revision ID: 5d09f52a9e9b
Revises: 9f0724f957b1
Create Date: 2026-11-10
"""

from collections.abc import Sequence

from alembic import op
from app.config import get_settings

revision: str = "5d09f52a9e9b"
down_revision: str | Sequence[str] | None = "9f0724f957b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AREA = """CASE ct.area
    WHEN 'energy' THEN 'Energie' WHEN 'insurance' THEN 'Absicherung'
    WHEN 'housing' THEN 'Wohnen' WHEN 'mobility' THEN 'Mobilität'
    WHEN 'communication' THEN 'Kommunikation' WHEN 'finance' THEN 'Finanzen'
    WHEN 'leisure' THEN 'Freizeit' WHEN 'health' THEN 'Gesundheit'
    ELSE 'Ohne Bereich' END"""
STATUS = """CASE c.status
    WHEN 'draft' THEN 'Entwurf' WHEN 'active' THEN 'Aktiv'
    WHEN 'cancelled' THEN 'Gekündigt' ELSE 'Beendet' END"""
DEADLINE_KIND = """CASE d.kind
    WHEN 'cancellation' THEN 'Kündigungsfrist' WHEN 'special_cancellation' THEN 'Sonderkündigung'
    WHEN 'maintenance' THEN 'Wartung' WHEN 'inspection' THEN 'Prüfung/TÜV'
    WHEN 'expiry' THEN 'Ablauf' WHEN 'price_guarantee_end' THEN 'Ende Preisgarantie'
    WHEN 'premium_adjustment' THEN 'Beitragsanpassung' WHEN 'follow_up' THEN 'Wiedervorlage'
    ELSE d.kind END"""
PRICE_KIND = """CASE pp.kind
    WHEN 'premium' THEN 'Beitrag' WHEN 'installment' THEN 'Abschlag'
    WHEN 'base_price' THEN 'Grundpreis' ELSE 'Arbeitspreis' END"""


def _link() -> str:
    origin = get_settings().origin.rstrip("/").replace("'", "''")
    return f"'{origin}/vertraege/' || c.id::text"


def _views() -> dict[str, str]:
    link = _link()
    return {
        "v_kosten_monat": f"""
            SELECT c.household_id, c.id AS contract_id, c.title, c.status,
                   ct.name AS contract_type, ct.area,
                   p.name AS holder, pr.name AS provider,
                   COALESCE(SUM(lp.amount / lp.interval_months), 0)::numeric(12, 2)
                       AS monthly_cost,
                   {AREA} AS bereich,
                   {STATUS} AS status_text,
                   c.status IN ('active', 'cancelled') AS laufend,
                   {link} AS kontor_link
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
        "v_preisverlauf": f"""
            SELECT c.household_id, c.id AS contract_id, c.title, pp.kind, pp.valid_from,
                   pp.amount, pp.interval_months,
                   (pp.amount / pp.interval_months)::numeric(12, 2) AS monthly_amount,
                   {PRICE_KIND} AS art,
                   {link} AS kontor_link
            FROM price_period pp
            JOIN contract c ON c.id = pp.contract_id
        """,
        "v_fristen": f"""
            SELECT c.household_id, c.id AS contract_id, c.title, d.kind, d.due_date,
                   d.status, d.is_calculated, d.rule,
                   {DEADLINE_KIND} AS art,
                   (d.due_date - CURRENT_DATE) AS tage_bis,
                   {link} AS kontor_link
            FROM deadline d
            JOIN contract c ON c.id = d.contract_id
        """,
    }


GRANT_READ = """
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kontor_metabase') THEN
    GRANT SELECT ON v_kosten_monat, v_kosten_bereich, v_preisverlauf, v_fristen,
                    v_verbrauch_jahr TO kontor_metabase;
  END IF;
END $$;
"""


def upgrade() -> None:
    for name, sql in _views().items():
        op.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
    op.execute(GRANT_READ)


def downgrade() -> None:
    # Dropping appended columns needs a rebuild; dependent views first.
    op.execute("DROP VIEW IF EXISTS v_kosten_bereich")
    for name in ("v_kosten_monat", "v_preisverlauf", "v_fristen"):
        op.execute(f"DROP VIEW IF EXISTS {name}")
    import importlib.util
    from pathlib import Path

    path = Path(__file__).with_name("20261110_9f0724f957b1_metabase_views.py")
    spec = importlib.util.spec_from_file_location("previous_views", path)
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    for name, sql in previous.VIEWS.items():
        op.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
    op.execute(GRANT_READ)
