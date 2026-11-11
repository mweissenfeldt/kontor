from datetime import date

import pytest

from app.models import BankMatch, Household, Person, Role
from app.models.contracts import BankMatchResult

from .helpers import make_household, make_user, sign_in

YEAR = 2025


@pytest.fixture
def admin(client, db):
    user = make_user(db, make_household(db), "marco@example.org")
    sign_in(client, user)
    return user


def _contract(client, price=None, **fields):
    res = client.post("/api/contracts", json={"title": "Vertrag", "custom_fields": {}, **fields})
    assert res.status_code == 201, res.text
    contract = res.json()
    if price:
        amount, interval = price
        client.post(
            f"/api/contracts/{contract['id']}/prices",
            json={"valid_from": "2020-01-01", "amount": amount, "interval_months": interval},
        )
    return contract


def _type_id(client, name):
    return next(t["id"] for t in client.get("/api/contract-types").json() if t["name"] == name)


def test_overview_groups_by_category_and_person(client, db, admin):
    person = db.query(Person).filter_by(user_id=admin.id).one()
    _contract(
        client,
        title="Haftpflicht",
        price=("60", 12),
        payment_frequency_months=12,
        payment_due_date="2025-03-01",
        tax_category="provision",
        holder_person_id=str(person.id),
    )
    _contract(
        client,
        title="Internet",
        price=("40", 1),
        payment_frequency_months=1,
        tax_category="work_expense",
        tax_share_percent=25,
    )
    _contract(client, title="Strom", price=("100", 1))  # no tax category
    out = client.get(f"/api/tax/{YEAR}").json()
    assert out["complete"] is True
    keys = [c["key"] for c in out["categories"]]
    assert keys == ["provision", "work_expense"]
    provision = out["categories"][0]
    assert provision["form"] == "Anlage Vorsorgeaufwand"
    assert provision["persons"][0]["person"] == person.name
    assert provision["total"] == "60.00"
    work = out["categories"][1]["persons"][0]
    assert work["person"] == "Ohne Vertragsnehmer"
    row = work["rows"][0]
    assert row["paid"] == "480.00" and row["deductible"] == "120.00"
    assert row["calculated"] == 12 and row["from_bank"] == 0
    assert out["total"] == "180.00"


def test_bank_bookings_are_preferred(client, db, admin):
    contract = _contract(
        client,
        title="Wartung",
        price=("200", 12),
        payment_frequency_months=12,
        payment_due_date="2025-10-15",
        tax_category="craftsman",
        tax_share_percent=60,
    )
    db.add(
        BankMatch(
            household_id=admin.household_id,
            contract_id=contract["id"],
            booked_on=date(YEAR, 10, 17),
            amount=-240,
            result=BankMatchResult.DEVIATION,
        )
    )
    db.commit()
    row = client.get(f"/api/tax/{YEAR}").json()["categories"][0]["persons"][0]["rows"][0]
    assert row["paid"] == "240.00" and row["deductible"] == "144.00"
    assert (row["from_bank"], row["calculated"]) == (1, 0)


def test_suggestions_and_apply(client, admin):
    contract = _contract(
        client, title="BU Marco", contract_type_id=_type_id(client, "Berufsunfähigkeit")
    )
    out = client.get(f"/api/tax/{YEAR}").json()
    assert [(s["title"], s["category"]) for s in out["suggestions"]] == [("BU Marco", "provision")]
    res = client.post("/api/tax/suggestions/apply", json={"contract_ids": [contract["id"]]})
    assert res.json() == {"changed": 1}
    assert client.get(f"/api/contracts/{contract['id']}").json()["tax_category"] == "provision"
    assert client.get(f"/api/tax/{YEAR}").json()["suggestions"] == []


def test_csv_export(client, admin):
    _contract(
        client,
        title="Spende",
        price=("30", 1),
        payment_frequency_months=1,
        tax_category="donation",
    )
    res = client.get(f"/api/tax/{YEAR}/csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    text = res.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("Kategorie;Formular;Person")
    assert "Spende" in lines[1] and "360,00" in lines[1] and "12x berechnet" in lines[1]


def test_contract_period_and_share_validation(client, admin):
    res = client.post(
        "/api/contracts",
        json={"title": "X", "custom_fields": {}, "tax_share_percent": 150},
    )
    assert res.status_code == 422
    _contract(
        client,
        title="Gekündigt",
        price=("10", 1),
        payment_frequency_months=1,
        status="cancelled",
        cancelled_to="2025-06-30",
        tax_category="donation",
    )
    row = client.get(f"/api/tax/{YEAR}").json()["categories"][0]["persons"][0]["rows"][0]
    assert row["paid"] == "60.00"


def test_visibility(client, db, admin):
    _contract(client, title="Privat", price=("10", 1), is_private=True, tax_category="donation")
    restricted = make_user(
        db, db.get(Household, admin.household_id), "k@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    assert client.get(f"/api/tax/{YEAR}").json()["categories"] == []
    stranger = make_user(db, make_household(db, "Andere"), "x@example.org")
    sign_in(client, stranger)
    assert client.get(f"/api/tax/{YEAR}").json()["categories"] == []


def test_price_recorded_later_counts_for_earlier_months(client, admin):
    contract = client.post(
        "/api/contracts",
        json={
            "title": "RLV",
            "custom_fields": {},
            "payment_frequency_months": 1,
            "tax_category": "provision",
        },
    ).json()
    # Imported in November: first price dated on the import day.
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2025-11-10", "amount": "15", "interval_months": 1},
    )
    row = client.get(f"/api/tax/{YEAR}").json()["categories"][0]["persons"][0]["rows"][0]
    assert row["paid"] == "180.00"
    assert row["calculated"] == 12
