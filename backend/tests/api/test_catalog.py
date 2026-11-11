import pytest

from app.models import Role

from .helpers import make_household, make_user, sign_in


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


def _type(client, name):
    return next(t for t in client.get("/api/contract-types").json() if t["name"] == name)


NEW = {
    "name": "Wallbox",
    "area": "energy",
    "field_definitions": [
        {"key": "power_kw", "label": "Leistung", "type": "number", "unit": "kW"},
        {"key": "tariff", "label": "Tarif", "type": "select", "options": ["Basis", "Plus"]},
    ],
    "default_terms": {"min_term_months": 12, "notice_amount": 1, "notice_unit": "months"},
}


def test_create_and_list_with_contract_count(client, admin):
    sign_in(client, admin)
    res = client.post("/api/contract-types", json=NEW)
    assert res.status_code == 201, res.text
    created = _type(client, "Wallbox")
    assert created["contract_count"] == 0
    assert created["field_definitions"][0]["unit"] == "kW"


def test_duplicate_name_is_refused(client, admin):
    sign_in(client, admin)
    client.post("/api/contract-types", json=NEW)
    res = client.post("/api/contract-types", json={**NEW, "name": "wallbox"})
    assert res.status_code == 409


def test_default_terms_are_validated(client, admin):
    sign_in(client, admin)
    bad = {**NEW, "default_terms": {"notice_unit": "jahre"}}
    assert client.post("/api/contract-types", json=bad).status_code == 422
    unknown = {**NEW, "default_terms": {"price": 5}}
    assert client.post("/api/contract-types", json=unknown).status_code == 422
    half = {**NEW, "default_terms": {"notice_amount": 3}}
    assert client.post("/api/contract-types", json=half).status_code == 422


def test_fields_in_use_cannot_be_removed_or_retyped(client, admin):
    sign_in(client, admin)
    type_id = client.post("/api/contract-types", json=NEW).json()["id"]
    res = client.post(
        "/api/contracts",
        json={
            "title": "Wallbox Garage",
            "contract_type_id": type_id,
            "custom_fields": {"power_kw": 11},
        },
    )
    assert res.status_code == 201, res.text

    removed = {**NEW, "field_definitions": NEW["field_definitions"][1:]}
    res = client.put(f"/api/contract-types/{type_id}", json=removed)
    assert res.status_code == 409
    assert "Leistung" in res.json()["detail"]

    retyped = {
        **NEW,
        "field_definitions": [
            {**NEW["field_definitions"][0], "type": "text"},
            NEW["field_definitions"][1],
        ],
    }
    assert client.put(f"/api/contract-types/{type_id}", json=retyped).status_code == 409

    # Label, unit and unused fields may change freely.
    renamed = {
        **NEW,
        "field_definitions": [
            {**NEW["field_definitions"][0], "label": "Ladeleistung"},
            {"key": "installer", "label": "Installateur", "type": "text"},
        ],
    }
    res = client.put(f"/api/contract-types/{type_id}", json=renamed)
    assert res.status_code == 200, res.text
    assert _type(client, "Wallbox")["contract_count"] == 1


def test_delete_only_unused_types(client, admin):
    sign_in(client, admin)
    type_id = client.post("/api/contract-types", json=NEW).json()["id"]
    client.post("/api/contracts", json={"title": "Wallbox", "contract_type_id": type_id})
    assert client.delete(f"/api/contract-types/{type_id}").status_code == 409

    other = client.post("/api/contract-types", json={**NEW, "name": "Leer"}).json()["id"]
    assert client.delete(f"/api/contract-types/{other}").status_code == 204
    assert all(t["name"] != "Leer" for t in client.get("/api/contract-types").json())


def test_only_admins_change_types(client, db, admin):
    from app.models import Household

    member = make_user(
        db, db.get(Household, admin.household_id), "anna@example.org", role=Role.MEMBER
    )
    sign_in(client, member)
    assert client.post("/api/contract-types", json=NEW).status_code == 403
    hausrat = _type(client, "Hausrat")
    assert client.delete(f"/api/contract-types/{hausrat['id']}").status_code == 403


def test_other_household_cannot_touch_types(client, db, admin):
    sign_in(client, admin)
    type_id = client.post("/api/contract-types", json=NEW).json()["id"]
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert client.put(f"/api/contract-types/{type_id}", json=NEW).status_code == 404
    assert client.delete(f"/api/contract-types/{type_id}").status_code == 404
