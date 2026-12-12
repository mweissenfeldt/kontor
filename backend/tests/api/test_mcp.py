"""Read-only MCP server for Claude and its device tokens (SPEC 7.7)."""

from datetime import date, timedelta

import pytest

from app.models import Role
from tests.api.helpers import make_household, make_user, sign_in

V_2025 = "2025-11-25"
V_2026 = "2026-07-28"


@pytest.fixture
def household(db):
    return make_household(db)


@pytest.fixture
def admin(db, household):
    return make_user(db, household, "marco@example.org")


def new_token(client, user, name="MacBook") -> str:
    sign_in(client, user)
    res = client.post("/api/mcp-tokens", json={"name": name})
    assert res.status_code == 201, res.text
    return res.json()["token"]


def rpc(client, token, method, params=None, version=V_2025):
    headers = {
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": version,
        "Mcp-Method": method,
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    params = dict(params or {})
    if version == V_2026:
        params["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": version,
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        if method == "tools/call":
            headers["Mcp-Name"] = params["name"]
    client.cookies.clear()  # the token alone has to be enough
    return client.post(
        "/api/mcp",
        follow_redirects=False,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=headers,
    )


def call(client, token, tool, version=V_2025, **arguments):
    res = rpc(client, token, "tools/call", {"name": tool, "arguments": arguments}, version)
    assert res.status_code == 200, res.text
    result = res.json()["result"]
    return result


def create_contract(client, user, **fields):
    sign_in(client, user)
    res = client.post("/api/contracts", json={"title": "Vertrag", **fields})
    assert res.status_code == 201, res.text
    return res.json()


# --- tokens ---------------------------------------------------------------------------


def test_admin_creates_lists_and_deletes_device_tokens(client, admin):
    token = new_token(client, admin)
    assert token.startswith("kontor_")
    listed = client.get("/api/mcp-tokens").json()
    assert [t["name"] for t in listed] == ["MacBook"]
    assert "token" not in listed[0]  # shown only once

    assert rpc(client, token, "tools/list").status_code == 200
    sign_in(client, admin)
    assert client.get("/api/mcp-tokens").json()[0]["last_used_at"] is not None

    assert client.delete(f"/api/mcp-tokens/{listed[0]['id']}").status_code == 204
    assert rpc(client, token, "tools/list").status_code == 401


def test_only_admins_create_tokens(client, db, household):
    member = make_user(db, household, "anna@example.org", role=Role.MEMBER)
    sign_in(client, member)
    assert client.post("/api/mcp-tokens", json={"name": "Handy"}).status_code == 403


def test_tokens_of_others_cannot_be_deleted(client, db, household, admin):
    other = make_user(db, household, "zweit@example.org")
    new_token(client, other)
    token_id = client.get("/api/mcp-tokens").json()[0]["id"]
    sign_in(client, admin)
    assert client.get("/api/mcp-tokens").json() == []
    assert client.delete(f"/api/mcp-tokens/{token_id}").status_code == 404


def test_mcp_requires_a_valid_token(client, db, admin):
    assert rpc(client, None, "tools/list").status_code == 401
    assert rpc(client, "kontor_falsch", "tools/list").status_code == 401
    token = new_token(client, admin)
    admin.is_active = False
    db.commit()
    assert rpc(client, token, "tools/list").status_code == 401


# --- protocol ---------------------------------------------------------------------------


def test_lists_only_read_only_tools(client, admin):
    token = new_token(client, admin)
    tools = rpc(client, token, "tools/list").json()["result"]["tools"]
    assert sorted(t["name"] for t in tools) == [
        "cost_overview",
        "get_contract",
        "list_deadlines",
        "search_contracts",
    ]
    assert all(t["annotations"]["readOnlyHint"] for t in tools)


def test_speaks_the_stateless_protocol_too(client, admin):
    token = new_token(client, admin)
    res = rpc(client, token, "server/discover", version=V_2026)
    assert res.status_code == 200, res.text
    assert V_2026 in res.json()["result"]["supportedVersions"]
    result = call(client, token, "list_deadlines", version=V_2026)
    assert result["isError"] is False


# --- tools ------------------------------------------------------------------------------


def test_search_contracts_by_text_and_status(client, admin):
    create_contract(client, admin, title="Haftpflicht", contract_number="HP-4711")
    create_contract(client, admin, title="Fitnessstudio", status="cancelled")
    token = new_token(client, admin)

    found = call(client, token, "search_contracts", query="hp-47")["structuredContent"]
    assert [c["titel"] for c in found["vertraege"]] == ["Haftpflicht"]
    assert found["vertraege"][0]["link"].endswith(f"/vertraege/{found['vertraege'][0]['id']}")

    running = call(client, token, "search_contracts")["structuredContent"]
    assert [c["titel"] for c in running["vertraege"]] == ["Haftpflicht"]
    everything = call(client, token, "search_contracts", status="")["structuredContent"]
    assert everything["anzahl"] == 2

    wrong = call(client, token, "search_contracts", status="kaputt")
    assert wrong["isError"] is True


def test_token_follows_the_visibility_rules_of_its_user(client, db, admin):
    create_contract(client, admin, title="Geheim", is_private=True)
    create_contract(client, admin, title="Strom")
    token = new_token(client, admin)
    assert call(client, token, "search_contracts")["structuredContent"]["anzahl"] == 2
    # As a member, private contracts of others are hidden, exactly as in the app.
    admin.role = Role.MEMBER
    db.commit()
    found = call(client, token, "search_contracts")["structuredContent"]
    assert [c["titel"] for c in found["vertraege"]] == ["Strom"]


def test_contract_details_with_deadline_and_price_without_bank_data(client, admin):
    start = date.today().replace(day=1) - timedelta(days=200)
    contract = create_contract(
        client,
        admin,
        title="Hausrat",
        start_date=start.isoformat(),
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        mandate_reference="MANDAT-123",
    )
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": start.isoformat(), "amount": "120", "interval_months": 12},
    )
    token = new_token(client, admin)

    result = call(client, token, "get_contract", contract_id=contract["id"])
    detail = result["structuredContent"]
    assert detail["titel"] == "Hausrat"
    assert detail["kosten_pro_monat"] == 10.0
    assert detail["letzter_kuendigungstag"] is not None
    assert detail["frist"]["regel"]
    assert "MANDAT-123" not in str(result)

    missing = call(
        client, token, "get_contract", contract_id="00000000-0000-0000-0000-000000000000"
    )
    assert missing["isError"] is True


def test_deadlines_and_costs(client, admin):
    contract = create_contract(client, admin, title="Auto")
    due = (date.today() + timedelta(days=20)).isoformat()
    client.post(
        f"/api/contracts/{contract['id']}/deadlines", json={"kind": "inspection", "due_date": due}
    )
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2020-01-01", "amount": "50"},
    )
    token = new_token(client, admin)

    deadlines = call(client, token, "list_deadlines", days_ahead=30)["structuredContent"]
    assert [(d["vertrag"], d["datum"], d["tage"]) for d in deadlines["fristen"]] == [
        ("Auto", due, 20)
    ]
    assert call(client, token, "list_deadlines", days_ahead=10)["structuredContent"]["anzahl"] == 0

    costs = call(client, token, "cost_overview", months=3)["structuredContent"]
    assert costs["laufende_vertraege"] == 1
    assert costs["kosten_pro_monat"] == 50.0
    assert costs["kosten_pro_jahr"] == 600.0
    assert len(costs["zahlungsplan"]) == 3
