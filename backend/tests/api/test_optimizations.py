# ruff: noqa: E501
from datetime import date, timedelta

import pytest

from app.models import Household, Person, Role

from .helpers import make_household, make_user, sign_in

TODAY = date.today()


@pytest.fixture
def admin(client, db):
    user = make_user(db, make_household(db), "marco@example.org")
    sign_in(client, user)
    return user


def _type_id(client, name):
    return next(t for t in client.get("/api/contract-types").json() if t["name"] == name)


def _contract(client, price=None, prices=None, **fields):
    res = client.post("/api/contracts", json={"title": "Vertrag", "custom_fields": {}, **fields})
    assert res.status_code == 201, res.text
    contract = res.json()
    for valid_from, amount in prices or ([("2020-01-01", price)] if price else []):
        client.post(
            f"/api/contracts/{contract['id']}/prices",
            json={"valid_from": valid_from, "amount": amount, "interval_months": 1},
        )
    return client.get(f"/api/contracts/{contract['id']}").json()


def test_double_insurance_and_overview(client, db, admin):
    person = db.query(Person).filter_by(user_id=admin.id).one()
    haft = _type_id(client, "Haftpflicht")["id"]
    a = _contract(
        client, title="WGV", price="5", contract_type_id=haft, holder_person_id=str(person.id)
    )
    b = _contract(
        client, title="HUK", price="8", contract_type_id=haft, holder_person_id=str(person.id)
    )
    hints = client.get(f"/api/contracts/{a['id']}").json()["optimizations"]
    assert [h["kind"] for h in hints] == ["double_insurance"]
    assert hints[0]["label"] == "Doppelversicherung"
    assert hints[0]["related"][0]["title"] == "HUK"
    out = client.get("/api/optimizations").json()
    doubles = [i for i in out["items"] if i["kind"] == "double_insurance"]
    assert len(doubles) == 1  # one entry per pair
    assert doubles[0]["saving"] == "60.00"
    assert b["optimizations"][0]["kind"] == "double_insurance"


def test_usage_review_and_keep_decision(client, admin):
    abo = _type_id(client, "Abo/Mitgliedschaft")["id"]
    contract = _contract(client, title="Streaming", price="12.99", contract_type_id=abo)
    assert [h["kind"] for h in contract["optimizations"]] == ["usage_review"]
    client.post(
        f"/api/contracts/{contract['id']}/decisions",
        json={"decision": "keep", "decided_on": TODAY.isoformat()},
    )
    assert client.get(f"/api/contracts/{contract['id']}").json()["optimizations"] == []


def test_price_increase_and_dismiss(client, admin):
    old = (TODAY - timedelta(days=500)).isoformat()
    recent = (TODAY - timedelta(days=30)).isoformat()
    contract = _contract(client, title="Strom", prices=[(old, "40"), (recent, "48")])
    kinds = [h["kind"] for h in contract["optimizations"]]
    assert kinds == ["price_increase"]
    res = client.post(f"/api/contracts/{contract['id']}/hints/price_increase/dismiss")
    assert res.status_code == 204
    assert client.get(f"/api/contracts/{contract['id']}").json()["optimizations"] == []
    # A newer price brings the hint back.
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={
            "valid_from": (TODAY + timedelta(days=1)).isoformat(),
            "amount": "50",
            "interval_months": 1,
        },
    )
    client.delete(f"/api/contracts/{contract['id']}/hints/price_increase/dismiss")
    assert [
        h["kind"] for h in client.get(f"/api/contracts/{contract['id']}").json()["optimizations"]
    ] == ["price_increase"]


def test_benchmark_on_contract_type(client, admin):
    mobile = _type_id(client, "Mobilfunk")
    body = {k: mobile[k] for k in ("name", "area", "field_definitions", "default_terms")}
    res = client.put(
        f"/api/contract-types/{mobile['id']}", json={**body, "benchmark_monthly": "15"}
    )
    assert res.status_code == 200, res.text
    assert float(res.json()["benchmark_monthly"]) == 15
    contract = _contract(client, title="Handy", price="25", contract_type_id=mobile["id"])
    hint = next(h for h in contract["optimizations"] if h["kind"] == "price_above_benchmark")
    assert hint["saving"] == "120.00"


def test_rule_switch_and_matches(client, admin):
    abo = _type_id(client, "Abo/Mitgliedschaft")["id"]
    contract = _contract(client, title="Streaming", price="12.99", contract_type_id=abo)
    rule = next(r for r in client.get("/api/check-rules").json() if r["kind"] == "usage_review")
    assert [m["title"] for m in rule["matches"]] == ["Streaming"]
    assert "Monate" in rule["description"]
    body = {k: rule[k] for k in ("label", "message", "params")}
    res = client.put(f"/api/check-rules/{rule['id']}", json={**body, "enabled": False})
    assert res.status_code == 200
    assert res.json()["matches"]  # still shown while switched off
    assert client.get(f"/api/contracts/{contract['id']}").json()["optimizations"] == []
    bad = client.put(
        f"/api/check-rules/{rule['id']}",
        json={**body, "params": {"months": 0, "areas": ["leisure"]}, "enabled": True},
    )
    assert bad.status_code == 400


def test_restricted_cannot_dismiss(client, db, admin):
    abo = _type_id(client, "Abo/Mitgliedschaft")["id"]
    contract = _contract(client, title="Streaming", price="12.99", contract_type_id=abo)
    restricted = make_user(
        db, db.get(Household, admin.household_id), "k@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    assert (
        client.post(f"/api/contracts/{contract['id']}/hints/usage_review/dismiss").status_code
        == 404
    )
    assert client.post(f"/api/contracts/{contract['id']}/hints/unknown/dismiss").status_code in (
        404,
        422,
    )
