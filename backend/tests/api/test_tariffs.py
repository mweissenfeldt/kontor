from contextlib import nullcontext

import pytest

from app.api.extractions import get_session_factory
from app.api.tariffs import get_hermes
from app.integrations.hermes import HermesError
from app.models import Household, Role

from .helpers import make_household, make_user, sign_in

ANSWER = """```json
{"offers":[{"provider":"Günstig AG","tariff":"Sparstrom 12","unit_price_eur_kwh":0.28,
"base_price_eur_month":10,"yearly_cost_eur":960,"term_months":12,"price_guarantee_months":12,
"source_url":"https://www.example-vergleich.de/strom","note":"Neukundenbonus nicht eingerechnet"}]}
```"""


class FakeHermes:
    def __init__(self, answer=ANSWER, error=None):
        self.answer, self.error, self.prompts = answer, error, []

    def ask(self, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise HermesError(self.error)
        return self.answer


@pytest.fixture
def env(client, db):
    household = make_household(db)
    household_row = db.get(Household, household.id)
    household_row.sender_address = "Marco Weissenfeldt\nMusterweg 5\n22111 Hamburg"
    db.commit()
    admin = make_user(db, household, "marco@example.org")
    member = make_user(db, household, "anna@example.org", role=Role.MEMBER)
    sign_in(client, admin)
    hermes = FakeHermes()
    client.app.dependency_overrides[get_hermes] = lambda: hermes
    client.app.dependency_overrides[get_session_factory] = lambda: lambda: nullcontext(db)
    types = {t["name"]: t["id"] for t in client.get("/api/contract-types").json()}
    contract = client.post(
        "/api/contracts",
        json={
            "title": "Vattenfall Strom Vertrag 4711",
            "contract_type_id": types["Strom"],
            "contract_number": "4711-GEHEIM",
        },
    ).json()
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2020-01-01", "amount": "100", "interval_months": 1},
    )
    return hermes, contract, admin, member


def test_preview_shows_what_would_be_sent(client, env):
    _, contract, _, _ = env
    res = client.get(f"/api/contracts/{contract['id']}/tariffs").json()
    assert res["available"] and res["can_start"]
    assert res["postcode"] == "22111"
    assert res["preview"] == {
        "contract_type": "Strom",
        "postcode": "22111",
        "monthly_cost_eur": 100,
    }
    assert res["latest"] is None


def test_search_sends_only_allowed_data_and_stores_offers(client, env):
    hermes, contract, _, _ = env
    res = client.post(f"/api/contracts/{contract['id']}/tariffs", json={"postcode": "20095"})
    assert res.status_code == 202, res.text
    prompt = hermes.prompts[0]
    assert "20095" in prompt and "Strom" in prompt
    for secret in ("Vattenfall", "4711", "GEHEIM", "Weissenfeldt", "Musterweg"):
        assert secret not in prompt
    latest = client.get(f"/api/contracts/{contract['id']}/tariffs").json()["latest"]
    assert latest["status"] == "done"
    assert latest["query"]["postcode"] == "20095"
    offer = latest["offers"][0]
    assert offer["provider"] == "Günstig AG"
    assert offer["saving_yearly"] == "240.00"  # 1200 € a year today, 960 € offered


def test_failure_is_stored(client, env):
    hermes, contract, _, _ = env
    hermes.error = "Hermes nicht erreichbar: ConnectError"
    client.post(f"/api/contracts/{contract['id']}/tariffs", json={})
    latest = client.get(f"/api/contracts/{contract['id']}/tariffs").json()["latest"]
    assert latest["status"] == "failed"
    assert "nicht erreichbar" in latest["error"]


def test_only_admins_start_and_invalid_postcode(client, env):
    _, contract, _, member = env
    assert (
        client.post(
            f"/api/contracts/{contract['id']}/tariffs", json={"postcode": "abc"}
        ).status_code
        == 422
    )
    sign_in(client, member)
    view = client.get(f"/api/contracts/{contract['id']}/tariffs").json()
    assert not view["can_start"]
    assert client.post(f"/api/contracts/{contract['id']}/tariffs", json={}).status_code == 403


def test_without_hermes(client, env):
    _, contract, _, _ = env
    client.app.dependency_overrides[get_hermes] = lambda: None
    assert not client.get(f"/api/contracts/{contract['id']}/tariffs").json()["available"]
    assert client.post(f"/api/contracts/{contract['id']}/tariffs", json={}).status_code == 503


def test_yearly_consumption_can_be_given(client, env):
    hermes, contract, _, _ = env
    res = client.post(
        f"/api/contracts/{contract['id']}/tariffs", json={"postcode": "22395", "yearly_kwh": 9200}
    )
    assert res.status_code == 202, res.text
    assert "9200 kWh" in hermes.prompts[0]
    assert res.json()["query"]["yearly_kwh"] == 9200
    bad = client.post(f"/api/contracts/{contract['id']}/tariffs", json={"yearly_kwh": 5})
    assert bad.status_code == 422
