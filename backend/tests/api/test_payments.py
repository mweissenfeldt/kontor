from datetime import date

import pytest
from dateutil.relativedelta import relativedelta

from app.models import Household, Role

from .helpers import make_household, make_user, sign_in

TODAY = date.today()
NEXT_MONTH = (TODAY.replace(day=1) + relativedelta(months=1)).replace(day=15)
IN_THREE_MONTHS = (TODAY.replace(day=1) + relativedelta(months=3)).replace(day=15)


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
        res = client.post(
            f"/api/contracts/{contract['id']}/prices",
            json={
                "valid_from": "2020-01-01",
                "amount": amount,
                "interval_months": interval,
                "kind": "premium",
            },
        )
        assert res.status_code == 201, res.text
    return client.get(f"/api/contracts/{contract['id']}").json()


def test_yearly_payment_lands_in_its_month(client, admin):
    _contract(
        client,
        title="Thermotec Wartung",
        price=("100", 12),
        payment_frequency_months=12,
        payment_due_date=NEXT_MONTH.isoformat(),
    )
    _contract(client, title="Streaming", price=("10", 1), payment_frequency_months=1)
    out = client.get("/api/payments").json()
    assert len(out["months"]) == 12
    month = next(m for m in out["months"] if m["month"] == NEXT_MONTH.strftime("%Y-%m"))
    assert month["total"] == "110.00"
    big = month["payments"][0]
    assert big["title"] == "Thermotec Wartung" and big["amount"] == "100.00"  # not 8.33 * 12
    assert big["estimated"] is False
    small = month["payments"][1]
    assert small["estimated"] is True
    assert out["total"] == "220.00"  # 12 x 10 + 1 x 100


def test_rare_payment_without_due_date_is_listed_separately(client, admin):
    _contract(client, title="Kfz-Steuer", price=("180", 12), payment_frequency_months=12)
    _contract(client, title="Ohne Preis", payment_frequency_months=1)
    out = client.get("/api/payments").json()
    assert out["total"] == "0"
    assert [u["title"] for u in out["unscheduled"]] == ["Kfz-Steuer"]
    assert out["unscheduled"][0]["amount"] == "180.00"
    assert out["without_price"] == 1


def test_cancelled_contract_stops_paying(client, admin):
    _contract(
        client,
        title="Gekündigt",
        status="cancelled",
        cancelled_to=(TODAY.replace(day=1) + relativedelta(months=2, days=-1)).isoformat(),
        price=("10", 1),
        payment_frequency_months=1,
    )
    out = client.get("/api/payments").json()
    assert [m["total"] for m in out["months"][:3]] == ["10.00", "10.00", "0"]


def test_contract_shows_next_payment_and_prepaid_deadline(client, admin):
    contract = _contract(
        client,
        title="Wartung",
        price=("240", 12),
        min_term_months=0,
        notice_amount=1,
        notice_unit="months",
        payment_frequency_months=12,
        payment_due_date=IN_THREE_MONTHS.isoformat(),
    )
    assert contract["next_payment_due"] == IN_THREE_MONTHS.isoformat()
    assert contract["next_payment_amount"] == "240.00"
    deadline = contract["deadline"]
    assert deadline["prepaid"] is True
    assert deadline["term_end"] == (IN_THREE_MONTHS - relativedelta(days=1)).isoformat()
    assert contract["cost_of_inaction"] == "240.00"


def test_not_cancellable(client, admin):
    contract = _contract(client, title="Kfz-Steuer", notice_basis="none", price=("180", 12))
    assert contract["deadline"]["not_cancellable"] is True
    assert contract["deadline"]["traffic_light"] == "grey"
    assert contract["cost_of_inaction"] is None


def test_restricted_sees_only_own_contracts(client, db, admin):
    _contract(client, title="Privat", price=("10", 1), is_private=True)
    restricted = make_user(
        db, db.get(Household, admin.household_id), "k@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    out = client.get("/api/payments").json()
    assert out["total"] == "0"
