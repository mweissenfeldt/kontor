import json

import pytest

from app.models import AuditLog, Deadline, Person, Role
from tests.api.helpers import make_household, make_user, sign_in


@pytest.fixture
def household(db):
    return make_household(db)


@pytest.fixture
def admin(db, household):
    return make_user(db, household, "marco@example.org")


@pytest.fixture
def member(db, household):
    return make_user(db, household, "kind@example.org", role=Role.MEMBER)


@pytest.fixture
def restricted(db, household):
    return make_user(db, household, "oma@example.org", role=Role.RESTRICTED)


def person_id(db, user):
    return str(db.query(Person).filter_by(user_id=user.id).one().id)


def type_id(client, name):
    return next(t["id"] for t in client.get("/api/contract-types").json() if t["name"] == name)


def create(client, **fields):
    res = client.post("/api/contracts", json={"title": "Vertrag", **fields})
    assert res.status_code == 201, res.text
    return res.json()


def test_default_contract_types_and_rules_exist(client, admin):
    sign_in(client, admin)
    names = [t["name"] for t in client.get("/api/contract-types").json()]
    assert {"Hausrat", "Kfz-Versicherung", "Strom", "Mobilfunk", "Abo/Mitgliedschaft"} <= set(names)
    kinds = {r["kind"] for r in client.get("/api/check-rules").json()}
    assert {"consumer_auto_renewal", "double_insurance", "usage_review"} <= kinds


def test_create_contract_with_deadline_cost_and_custom_fields(client, db, admin):
    sign_in(client, admin)
    provider = client.post("/api/providers", json={"name": "HUK"}).json()
    contract = create(
        client,
        title="Hausrat",
        provider_id=provider["id"],
        contract_type_id=type_id(client, "Hausrat"),
        holder_person_id=person_id(db, admin),
        start_date="2020-01-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        custom_fields={"sum_insured": "65000", "elementary": True},
    )
    assert contract["provider_name"] == "HUK"
    assert contract["area"] == "insurance"
    assert contract["custom_fields"] == {"sum_insured": "65000.00", "elementary": True}
    assert contract["deadline"]["rule"].startswith("12 Monate Mindestlaufzeit")
    assert contract["deadline"]["traffic_light"] in {"red", "yellow", "green"}
    assert contract["hints"] == []  # insurance is exempt from the consumer rule

    res = client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2020-01-01", "amount": "120.00", "interval_months": 12},
    )
    assert res.status_code == 201
    assert res.json()["monthly_cost"] == "10.00"
    assert res.json()["cost_of_inaction"] == "120.00"

    stored = db.query(Deadline).filter_by(contract_id=contract["id"]).one()
    assert (
        stored.is_calculated
        and stored.due_date.isoformat() == (contract["deadline"]["last_cancellation_day"])
    )


def test_invalid_custom_fields_are_reported(client, admin):
    sign_in(client, admin)
    res = client.post(
        "/api/contracts",
        json={
            "title": "Hausrat",
            "contract_type_id": type_id(client, "Hausrat"),
            "custom_fields": {"sum_insured": "viel", "color": "rot"},
        },
    )
    assert res.status_code == 422
    assert set(res.json()["detail"]["fields"]) == {"sum_insured", "color"}


def test_consumer_rule_hint(client, admin):
    sign_in(client, admin)
    contract = create(
        client,
        title="Fitnessstudio",
        contract_type_id=type_id(client, "Abo/Mitgliedschaft"),
        contract_date="2024-01-10",
        start_date="2024-02-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
    )
    assert contract["hints"] and contract["hints"][0].startswith("Regel bitte prüfen")


def test_update_writes_audit_log_and_moves_deadline(client, db, admin):
    sign_in(client, admin)
    contract = create(
        client,
        start_date="2025-01-01",
        min_term_months=24,
        renewal_months=12,
        notice_amount=1,
        notice_unit="months",
    )
    body = {
        k: contract[k]
        for k in (
            "title",
            "start_date",
            "min_term_months",
            "renewal_months",
            "notice_amount",
            "notice_unit",
        )
    }
    body["notice_amount"] = 3
    res = client.put(f"/api/contracts/{contract['id']}", json=body)
    assert res.status_code == 200
    changes = db.query(AuditLog).filter_by(entity_id=contract["id"], field="notice_amount").one()
    assert (changes.old_value, changes.new_value) == ("1", "3")
    stored = db.query(Deadline).filter_by(contract_id=contract["id"]).one()
    assert stored.due_date.isoformat() == res.json()["deadline"]["last_cancellation_day"]


def test_references_must_belong_to_household(client, db, admin):
    other = make_household(db, "Nachbarn")
    stranger = make_user(db, other, "fremd@example.org")
    sign_in(client, admin)
    res = client.post(
        "/api/contracts", json={"title": "X", "holder_person_id": person_id(db, stranger)}
    )
    assert res.status_code == 400


def test_member_edits_only_own_contracts(client, db, admin, member):
    sign_in(client, admin)
    own = create(client, title="Handy Kind", holder_person_id=person_id(db, member))
    foreign = create(client, title="Auto Marco", holder_person_id=person_id(db, admin))

    sign_in(client, member)
    listed = {c["title"]: c["can_edit"] for c in client.get("/api/contracts").json()}
    assert listed == {"Handy Kind": True, "Auto Marco": False}
    assert client.put(f"/api/contracts/{foreign['id']}", json={"title": "x"}).status_code == 403
    assert client.put(f"/api/contracts/{own['id']}", json={"title": "Handy"}).status_code == 200
    assert client.delete(f"/api/contracts/{own['id']}").status_code == 403

    created = create(client, title="Neues Abo")
    assert created["can_edit"] is True
    assert created["responsible_user_id"] == str(member.id)


def test_private_contracts_are_hidden_from_others(client, db, admin, member):
    sign_in(client, admin)
    create(client, title="Privat", is_private=True, holder_person_id=person_id(db, admin))
    sign_in(client, member)
    assert client.get("/api/contracts").json() == []


def test_restricted_sees_only_own_and_cannot_write(client, db, admin, restricted):
    sign_in(client, admin)
    create(
        client,
        title="Pflegeversicherung",
        parties=[{"person_id": person_id(db, restricted), "role": "insured"}],
    )
    create(client, title="Strom")
    sign_in(client, restricted)
    assert [c["title"] for c in client.get("/api/contracts").json()] == ["Pflegeversicherung"]
    assert client.post("/api/contracts", json={"title": "X"}).status_code == 403
    assert client.post("/api/providers", json={"name": "X"}).status_code == 403


def test_only_admin_links_persons_to_logins(client, db, admin, member):
    sign_in(client, member)
    res = client.post("/api/persons", json={"name": "Ich", "user_id": str(admin.id)})
    assert res.status_code == 403
    assert client.post("/api/persons", json={"name": "Tante"}).status_code == 201


def test_master_data_crud(client, admin):
    sign_in(client, admin)
    obj = client.post(
        "/api/objects", json={"kind": "vehicle", "label": "Golf", "identifier": "HH-AB 1"}
    ).json()
    contract = create(client, title="Kfz", object_ids=[obj["id"]])
    assert contract["object_ids"] == [obj["id"]]
    res = client.put(f"/api/objects/{obj['id']}", json={"kind": "vehicle", "label": "Golf 8"})
    assert res.json()["label"] == "Golf 8"
    assert client.delete(f"/api/objects/{obj['id']}").status_code == 204


def test_admin_adjusts_check_rule(client, admin):
    sign_in(client, admin)
    rule = client.get("/api/check-rules").json()[0]
    res = client.put(
        f"/api/check-rules/{rule['id']}",
        json={**{k: rule[k] for k in ("label", "message", "params")}, "enabled": False},
    )
    assert res.json()["enabled"] is False


def test_wallos_compare(client, admin):
    sign_in(client, admin)
    create(client, title="Netflix")
    export = {
        "subscriptions": [
            {"Name": "Netflix", "Payment Cycle": "Monthly", "Price": "€13.99", "Active": "Yes"},
            {"Name": "Spotify", "Payment Cycle": "Monthly", "Price": "€10.99", "Active": "Yes"},
        ]
    }
    res = client.post(
        "/api/wallos/compare", json={"filename": "wallos.json", "content": json.dumps(export)}
    )
    assert res.status_code == 200
    rows = {r["name"]: r["contract_title"] for r in res.json()}
    assert rows == {"Netflix": "Netflix", "Spotify": None}
    bad = client.post("/api/wallos/compare", json={"filename": "x.json", "content": "nope"})
    assert bad.status_code == 400
