from datetime import date, timedelta

import pytest

from app.config import get_settings
from app.models import Role

from .helpers import make_household, make_user, sign_in

TOKEN = {"Authorization": "Bearer s3cret"}


@pytest.fixture
def setup(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "service_token", "s3cret")
    household = make_household(db)
    admin = make_user(db, household, "marco@example.org")
    member = make_user(db, household, "anna@example.org", role=Role.MEMBER)
    make_user(db, household, "kind@example.org", role=Role.RESTRICTED)
    sign_in(client, admin)
    soon = date.today() + timedelta(days=10)
    yearly = client.post(
        "/api/contracts",
        json={
            "title": "Kfz-Versicherung",
            "payment_frequency_months": 12,
            "payment_due_date": soon.isoformat(),
        },
    ).json()
    client.post(
        f"/api/contracts/{yearly['id']}/prices",
        json={"valid_from": "2020-01-01", "amount": "612.40", "interval_months": 12},
    )
    client.post("/api/contracts", json={"title": "Geheimer Vertrag", "is_private": True})
    return admin, member


def test_monthly_mail_per_person(client, setup):
    assert client.get("/api/integrations/monthly").status_code == 401
    res = client.get("/api/integrations/monthly", headers=TOKEN)
    assert res.status_code == 200, res.text
    mails = {m["email"]: m for m in res.json()["mails"]}
    assert set(mails) == {"marco@example.org", "anna@example.org"}  # not the restricted one
    marco = mails["marco@example.org"]
    assert "Kfz-Versicherung" in marco["text"]
    assert "612,40 €" in marco["text"]
    assert "1 große Zahlung" in marco["subject"]
    assert "Geheimer Vertrag" in marco["text"]  # admin sees it (missing data)
    assert "Geheimer Vertrag" not in mails["anna@example.org"]["text"]
    assert marco["text"].startswith("Hallo marco,")


def test_households_stay_apart(client, db, setup):
    other = make_household(db, "Nachbarn")
    make_user(db, other, "nachbar@example.org")
    mails = client.get("/api/integrations/monthly", headers=TOKEN).json()["mails"]
    nachbar = next(m for m in mails if m["email"] == "nachbar@example.org")
    assert "Kfz-Versicherung" not in nachbar["text"]
    assert nachbar["empty"]


def test_preview_for_signed_in_user(client, setup):
    res = client.get("/api/integrations/monthly/preview")
    assert res.status_code == 200, res.text
    assert res.json()["subject"].startswith("Kontor im ")
    assert "Kfz-Versicherung" in res.json()["text"]
