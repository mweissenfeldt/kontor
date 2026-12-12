"""Create the Kontor collection, questions and dashboard in Metabase.

Run once: cd backend && uv run python ../ops/metabase/create_dashboard.py
Needs METABASE_URL (e.g. https://metabase.example.org) and a Metabase API key (admin group) in ~/.config/kontor/metabase_api_key.
"""

import os
import pathlib
import sys

import httpx

KEY = pathlib.Path("~/.config/kontor/metabase_api_key").expanduser().read_text().strip()
mb = httpx.Client(base_url=os.environ["METABASE_URL"], headers={"x-api-key": KEY}, timeout=60)
DB = next(d["id"] for d in mb.get("/api/database").json()["data"] if d["name"] == "Kontor")

AREA = """CASE area WHEN 'energy' THEN 'Energie' WHEN 'insurance' THEN 'Absicherung'
  WHEN 'housing' THEN 'Wohnen' WHEN 'mobility' THEN 'Mobilität' WHEN 'communication' THEN 'Kommunikation'
  WHEN 'finance' THEN 'Finanzen' WHEN 'leisure' THEN 'Freizeit' WHEN 'health' THEN 'Gesundheit'
  ELSE 'Ohne Bereich' END"""
RUNNING = "status IN ('active', 'cancelled')"
EUR = {"number_style": "currency", "currency": "EUR", "currency_style": "symbol", "decimals": 2}

CARDS = [
    # name, display, sql, visualization settings, (col, row, width, height)
    ("Laufende Verträge", "scalar",
     f"SELECT COUNT(*) AS \"Verträge\" FROM v_kosten_monat WHERE {RUNNING}", {}, (0, 0, 8, 3)),
    ("Kosten pro Monat", "scalar",
     f"SELECT SUM(monthly_cost) AS \"pro Monat\" FROM v_kosten_monat WHERE {RUNNING}",
     {"column_settings": {'["name","pro Monat"]': EUR}}, (8, 0, 8, 3)),
    ("Kosten pro Jahr", "scalar",
     f"SELECT SUM(monthly_cost) * 12 AS \"pro Jahr\" FROM v_kosten_monat WHERE {RUNNING}",
     {"column_settings": {'["name","pro Jahr"]': EUR}}, (16, 0, 8, 3)),
    ("Kosten nach Bereich", "row",
     f"SELECT {AREA} AS \"Bereich\", monthly_cost AS \"pro Monat\" FROM v_kosten_bereich "
     "WHERE monthly_cost > 0 ORDER BY monthly_cost DESC",
     {"graph.dimensions": ["Bereich"], "graph.metrics": ["pro Monat"],
      "graph.show_values": True, "column_settings": {'["name","pro Monat"]': EUR}}, (0, 3, 12, 7)),
    ("Kosten nach Vertragsnehmer", "pie",
     f"SELECT COALESCE(holder, 'Ohne Vertragsnehmer') AS \"Vertragsnehmer\", "
     f"SUM(monthly_cost) AS \"pro Monat\" FROM v_kosten_monat WHERE {RUNNING} "
     "GROUP BY 1 HAVING SUM(monthly_cost) > 0 ORDER BY 2 DESC",
     {"pie.dimension": "Vertragsnehmer", "pie.metric": "pro Monat",
      "column_settings": {'["name","pro Monat"]': EUR}}, (12, 3, 12, 7)),
    ("Die zehn größten Posten", "row",
     f"SELECT title AS \"Vertrag\", monthly_cost AS \"pro Monat\" FROM v_kosten_monat "
     f"WHERE {RUNNING} AND monthly_cost > 0 ORDER BY monthly_cost DESC LIMIT 10",
     {"graph.dimensions": ["Vertrag"], "graph.metrics": ["pro Monat"],
      "graph.show_values": True, "column_settings": {'["name","pro Monat"]': EUR}}, (0, 10, 12, 8)),
    ("Kündigungsfristen der nächsten 90 Tage", "table",
     "SELECT due_date AS \"Kündigen bis\", title AS \"Vertrag\", "
     "due_date - CURRENT_DATE AS \"Tage\", rule AS \"Regel\" FROM v_fristen "
     "WHERE status = 'open' AND kind = 'cancellation' "
     "AND due_date BETWEEN CURRENT_DATE AND CURRENT_DATE + 90 ORDER BY due_date",
     {}, (12, 10, 12, 8)),
    ("Preisänderungen", "table",
     "SELECT valid_from AS \"gültig ab\", title AS \"Vertrag\", "
     "CASE kind WHEN 'premium' THEN 'Beitrag' WHEN 'installment' THEN 'Abschlag' "
     "WHEN 'base_price' THEN 'Grundpreis' ELSE 'Arbeitspreis' END AS \"Art\", "
     "monthly_amount AS \"pro Monat\", "
     "monthly_amount - LAG(monthly_amount) OVER (PARTITION BY contract_id, kind ORDER BY valid_from) "
     "AS \"Änderung\" FROM v_preisverlauf ORDER BY valid_from DESC LIMIT 50",
     {"column_settings": {'["name","pro Monat"]': EUR, '["name","Änderung"]': EUR}}, (0, 18, 24, 7)),
]

existing = {c["name"]: c["id"] for c in mb.get("/api/collection").json()}
if "Kontor" in existing:
    sys.exit("Sammlung „Kontor“ gibt es schon – nichts angelegt.")
collection = mb.post("/api/collection", json={
    "name": "Kontor", "description": "Auswertungen aus Kontor (nur lesender Zugriff auf die Views).",
}).json()["id"]

dashboard = mb.post("/api/dashboard", json={
    "name": "Kontor – Verträge und Kosten",
    "description": "Kosten, Fristen und Preisänderungen aus Kontor. Werte pro Monat umgerechnet.",
    "collection_id": collection,
}).json()["id"]

dashcards = []
for i, (name, display, sql, viz, (col, row, w, h)) in enumerate(CARDS):
    res = mb.post("/api/card", json={
        "name": name, "display": display, "collection_id": collection,
        "dataset_query": {"type": "native", "native": {"query": sql}, "database": DB},
        "visualization_settings": viz,
    })
    res.raise_for_status()
    card = res.json()["id"]
    check = mb.post(f"/api/card/{card}/query").json()
    status = check.get("status")
    rows = len(check.get("data", {}).get("rows", [])) if status == "completed" else check.get("error")
    print(f"{name}: {status} ({rows})")
    dashcards.append({"id": -(i + 1), "card_id": card, "col": col, "row": row,
                      "size_x": w, "size_y": h, "parameter_mappings": [],
                      "visualization_settings": {}})

res = mb.put(f"/api/dashboard/{dashboard}", json={"dashcards": dashcards})
print("Dashboard:", res.status_code, f"{os.environ['METABASE_URL']}/dashboard/{dashboard}")
