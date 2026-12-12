"""Switch the Kontor dashboard questions from SQL to Metabase queries (enables drill-down).

Also gives the view fields German names, hides technical columns in row details
and shows `kontor_link` as a clickable link into Kontor.

Run: cd backend && uv run python ../ops/metabase/update_drilldown.py
Needs METABASE_URL (e.g. https://metabase.example.org) and a Metabase API key (admin group) in ~/.config/kontor/metabase_api_key.
"""

import os
import pathlib

import httpx

KEY = pathlib.Path("~/.config/kontor/metabase_api_key").expanduser().read_text().strip()
mb = httpx.Client(base_url=os.environ["METABASE_URL"], headers={"x-api-key": KEY}, timeout=60)
DB = next(d["id"] for d in mb.get("/api/database").json()["data"] if d["name"] == "Kontor")
TABLES = {t["name"]: t["id"] for t in mb.get("/api/table").json() if t["db_id"] == DB}


def fields(table: str) -> dict[str, int]:
    meta = mb.get(f"/api/table/{TABLES[table]}/query_metadata").json()
    return {f["name"]: f["id"] for f in meta["fields"]}


KM, FR = fields("v_kosten_monat"), fields("v_fristen")
EUR = {"number_style": "currency", "currency": "EUR", "currency_style": "symbol", "decimals": 2}

# --- field metadata -------------------------------------------------------------------
NAMES = {
    "title": "Vertrag", "holder": "Vertragsnehmer", "provider": "Anbieter",
    "contract_type": "Vertragsart", "monthly_cost": "pro Monat", "bereich": "Bereich",
    "status_text": "Status", "kontor_link": "In Kontor öffnen", "due_date": "Fällig am",
    "art": "Art", "tage_bis": "Tage bis", "rule": "Regel", "laufend": "Laufend",
}
HIDDEN = {"household_id", "contract_id", "area", "status", "kind", "is_calculated"}
for table in ("v_kosten_monat", "v_fristen", "v_preisverlauf"):
    for name, field_id in fields(table).items():
        update: dict = {}
        if name in NAMES:
            update["display_name"] = NAMES[name]
        if name in HIDDEN:
            update["visibility_type"] = "details-only"
        if name == "kontor_link":
            update["semantic_type"] = "type/URL"
            update["settings"] = {"view_as": "link", "link_text": "Öffnen"}
        if name in ("monthly_cost", "monthly_amount"):
            update["settings"] = EUR
        if update:
            mb.put(f"/api/field/{field_id}", json=update).raise_for_status()


def f(ids: dict[str, int], name: str) -> list:
    return ["field", ids[name], None]


RUNNING = ["=", f(KM, "laufend"), True]


def query(table: str, **mbql) -> dict:
    return {"database": DB, "type": "query", "query": {"source-table": TABLES[table], **mbql}}


CARDS = {
    "Laufende Verträge": (
        "scalar", query("v_kosten_monat", aggregation=[["count"]], filter=RUNNING), {}),
    "Kosten pro Monat": (
        "scalar",
        query("v_kosten_monat", aggregation=[["sum", f(KM, "monthly_cost")]], filter=RUNNING),
        {"column_settings": {'["name","sum"]': EUR}},
    ),
    "Kosten pro Jahr": (
        "scalar",
        query("v_kosten_monat", filter=RUNNING, aggregation=[[
            "aggregation-options", ["*", ["sum", f(KM, "monthly_cost")], 12],
            {"name": "pro_jahr", "display-name": "pro Jahr"},
        ]]),
        {"column_settings": {'["name","pro_jahr"]': EUR}},
    ),
    "Kosten nach Bereich": (
        "row",
        query("v_kosten_monat", filter=RUNNING, breakout=[f(KM, "bereich")],
              aggregation=[["sum", f(KM, "monthly_cost")]], **{"order-by": [["desc", ["aggregation", 0]]]}),
        {"graph.dimensions": ["bereich"], "graph.metrics": ["sum"], "graph.show_values": True,
         "column_settings": {'["name","sum"]': EUR}},
    ),
    "Kosten nach Vertragsnehmer": (
        "pie",
        query("v_kosten_monat", filter=RUNNING, breakout=[f(KM, "holder")],
              aggregation=[["sum", f(KM, "monthly_cost")]]),
        {"pie.dimension": "holder", "pie.metric": "sum",
         "column_settings": {'["name","sum"]': EUR}},
    ),
    "Die zehn größten Posten": (
        "row",
        query("v_kosten_monat", filter=["and", RUNNING, [">", f(KM, "monthly_cost"), 0]],
              fields=[f(KM, "title"), f(KM, "monthly_cost"), f(KM, "kontor_link")],
              **{"order-by": [["desc", f(KM, "monthly_cost")]]}, limit=10),
        {"graph.dimensions": ["title"], "graph.metrics": ["monthly_cost"],
         "graph.show_values": True},
    ),
    "Kündigungsfristen der nächsten 90 Tage": (
        "table",
        query("v_fristen",
              filter=["and", ["=", f(FR, "status"), "open"], ["=", f(FR, "kind"), "cancellation"],
                      ["between", f(FR, "tage_bis"), 0, 90]],
              fields=[f(FR, "due_date"), f(FR, "title"), f(FR, "tage_bis"), f(FR, "rule"),
                      f(FR, "kontor_link")],
              **{"order-by": [["asc", f(FR, "due_date")]]}),
        {},
    ),
}

cards = {c["name"]: c for c in mb.get("/api/card").json()
         if c.get("collection") and c["collection"].get("name") == "Kontor"}
for name, (display, dataset_query, viz) in CARDS.items():
    card = cards[name]
    res = mb.put(f"/api/card/{card['id']}", json={
        "display": display, "dataset_query": dataset_query, "visualization_settings": viz,
    })
    res.raise_for_status()
    result = mb.post(f"/api/card/{card['id']}/query").json()
    rows = len(result.get("data", {}).get("rows", [])) if result.get("status") == "completed" else result.get("error")
    print(f"{name}: {result.get('status')} ({rows})")
