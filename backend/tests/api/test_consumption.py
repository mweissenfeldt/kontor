from datetime import date, timedelta

import pytest

from app.models import Household, Role

from .helpers import make_household, make_user, sign_in


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


@pytest.fixture
def meter(client, admin):
    sign_in(client, admin)
    res = client.post(
        "/api/objects",
        json={
            "kind": "meter",
            "label": "Stromzähler",
            "identifier": "1ESY123",
            "medium": "electricity",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def _add(client, meter, days_ago, value, **extra):
    return client.post(
        f"/api/meters/{meter['id']}/readings",
        json={"read_on": _days_ago(days_ago), "value": value, **extra},
    )


def test_readings_and_yearly_consumption(client, meter):
    assert _add(client, meter, 400, 1000).status_code == 201
    assert _add(client, meter, 200, 3000).status_code == 201
    res = _add(client, meter, 0, 5000)
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["unit"] == "kWh"
    assert [r["value"] for r in out["readings"]] == ["5000.000", "3000.000", "1000.000"]
    assert out["years"]  # at least one year with consumption
    assert out["forecast"] is None  # no contract linked yet


def test_implausible_reading_is_refused(client, meter):
    _add(client, meter, 100, 2000)
    res = _add(client, meter, 10, 1500)
    assert res.status_code == 422
    assert "neuer Zähler" in res.json()["detail"]
    ok = _add(client, meter, 10, 5, new_meter=True)
    assert ok.status_code == 201


def test_forecast_uses_linked_contract(client, meter):
    start = date.today() - timedelta(days=200)
    contract = client.post(
        "/api/contracts",
        json={
            "title": "Strom",
            "start_date": start.isoformat(),
            "min_term_months": 12,
            "object_ids": [meter["id"]],
            "custom_fields": {},
        },
    ).json()
    for body in (
        {"valid_from": start.isoformat(), "amount": "0.30", "kind": "unit_price", "unit": "kWh"},
        {
            "valid_from": start.isoformat(),
            "amount": "120",
            "interval_months": 12,
            "kind": "base_price",
        },
        {"valid_from": start.isoformat(), "amount": "100", "kind": "installment"},
    ):
        assert client.post(f"/api/contracts/{contract['id']}/prices", json=body).status_code == 201
    _add(client, meter, 200, 1000)
    out = _add(client, meter, 0, 3000).json()
    forecast = out["forecast"]
    assert forecast["contract_title"] == "Strom"
    assert forecast["period_start"] == start.isoformat()
    assert forecast["consumption_so_far"] == "2000"
    assert float(forecast["unit_price"]) == 0.30
    assert float(forecast["base_price_month"]) == 10.0
    assert float(forecast["installment_month"]) == 100.0
    assert forecast["balance"] is not None
    assert forecast["reliable"] is True
    assert forecast["missing"] == []


def test_delete_reading(client, meter):
    out = _add(client, meter, 5, 100).json()
    reading_id = out["readings"][0]["id"]
    assert client.delete(f"/api/readings/{reading_id}").status_code == 204
    assert client.get("/api/meters").json()[0]["readings"] == []


def test_restricted_users_only_read(client, db, admin, meter):
    restricted = make_user(
        db, db.get(Household, admin.household_id), "k@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    assert client.get("/api/meters").status_code == 200
    assert _add(client, meter, 1, 10).status_code == 403


def test_other_household_cannot_add(client, db, meter):
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert _add(client, meter, 1, 10).status_code == 404
    assert client.get("/api/meters").json() == []
