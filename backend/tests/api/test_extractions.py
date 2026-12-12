from contextlib import nullcontext

import pytest

from app.api.documents import get_paperless
from app.api.extractions import get_extractors, get_session_factory
from app.integrations.llm import ModelAnswer, ModelError
from app.models import AuditLog, Document

from .helpers import make_household, make_user, sign_in

TEXT = """Leasingvertrag vom 17.02.2022 zwischen Nordmark Autobank und Herrn Muster
Vertragsnummer: 5000236422

Leasingrate monatlich inkl. MwSt. 497,71 EUR
Vereinbarte Gesamtfahrleistung 50.000 km - Laufzeit 48 Monate
Lastschrifteinzug gemäß SEPA-Lastschriftmandat, Mandatsreferenz: 5000236422
Die Leasingrate ist jeweils am 05. eines Monats fällig, erstmals am 05.09.2022.
Kontakt: service@nordmark-autobank.example, Gläubiger-ID DE98ZZZ09999999999
"""


def field(value, source, confidence=0.9):
    return {"value": value, "source_text": source, "confidence": confidence}


GOOD = {
    "provider_name": field("Nordmark Autobank", "Nordmark Autobank"),
    "contract_number": field("5000236422", "Vertragsnummer: 5000236422"),
    "contract_date": field("2022-02-17", "Leasingvertrag vom 17.02.2022"),
    "min_term_months": field("48", "Laufzeit 48 Monate"),
    "price_amount": field("497.71", "Leasingrate monatlich inkl. MwSt. 497,71 EUR"),
    "payment_frequency_months": field("1", "Leasingrate monatlich"),
    "mandate_reference": field("5000236422", "Mandatsreferenz: 5000236422"),
    "custom_fields.free_km": field("50000", "Gesamtfahrleistung 50.000 km"),
    "payment_due_date": field("05.09.2022", "erstmals am 05.09.2022"),
    "provider.email": field(
        "service@nordmark-autobank.example", "Kontakt: service@nordmark-autobank.example"
    ),
    "provider.creditor_id": field("DE98ZZZ09999999999", "Gläubiger-ID DE98ZZZ09999999999"),
}


class FakeExtractor:
    text_budget = 100_000

    def __init__(self, name, answer=None, error=None):
        self.name = name
        self.answer = answer
        self.error = error
        self.calls = 0

    def extract(self, system, prompt, schema):
        self.calls += 1
        if self.error:
            raise ModelError(self.error)
        return ModelAnswer(model=self.name, raw="{}", data=self.answer)


class FakePaperless:
    def content(self, document_id):
        return TEXT


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


@pytest.fixture
def setup(client, db, admin):
    sign_in(client, admin)
    models: list[FakeExtractor] = []
    client.app.dependency_overrides[get_paperless] = lambda: FakePaperless()
    client.app.dependency_overrides[get_extractors] = lambda: models
    client.app.dependency_overrides[get_session_factory] = lambda: lambda: nullcontext(db)
    leasing = next(
        t["id"]
        for t in client.get("/api/contract-types").json()
        if t["name"] == "Leasing/Finanzierung"
    )
    contract = client.post(
        "/api/contracts",
        json={
            "title": "CA Auto Bank",
            "contract_type_id": leasing,
            "contract_number": "5000236422",
            "min_term_months": 48,
            "payment_frequency_months": 1,
            "custom_fields": {"rate": "584.42"},
        },
    ).json()
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2023-04-01", "amount": "584.42", "interval_months": 1},
    )
    document = Document(
        household_id=admin.household_id,
        contract_id=contract["id"],
        paperless_id=41,
        role="contract",
        title="LV",
    )
    db.add(document)
    db.commit()
    return models, contract, document


def test_reads_document_and_compares(client, setup):
    models, contract, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    res = client.post(f"/api/documents/{document.id}/extractions")
    assert res.status_code == 202, res.text
    assert res.json()["status"] == "running"

    latest = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    assert latest["status"] == "done"
    assert latest["model"] == "ollama:test"
    fields = {f["key"]: f for f in latest["fields"]}
    assert fields["contract_number"]["status"] == "same"
    assert fields["price_amount"]["status"] == "differs"
    assert fields["price_amount"]["current"] == "584.42"
    assert fields["price_amount"]["value"] == "497.71"
    assert fields["contract_date"]["status"] == "new"
    assert fields["custom_fields.free_km"]["value"] == 50000
    assert fields["custom_fields.free_km"]["verified"]
    assert fields["customer_number"]["status"] == "empty"


def test_falls_back_to_second_model(client, setup):
    models, _, document = setup
    ollama = FakeExtractor("ollama:test", error="Ollama nicht erreichbar")
    claude = FakeExtractor("claude:test", GOOD)
    models.extend([ollama, claude])
    client.post(f"/api/documents/{document.id}/extractions")
    latest = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    assert latest["model"] == "claude:test"
    # Contract fields and provider data each try Ollama first, then Claude.
    assert ollama.calls == 2 and claude.calls == 2


def test_thin_answer_asks_second_model(client, setup):
    models, _, document = setup
    thin = {"contract_number": GOOD["contract_number"]}
    first, second = FakeExtractor("ollama:test", thin), FakeExtractor("claude:test", GOOD)
    models.extend([first, second])
    client.post(f"/api/documents/{document.id}/extractions")
    latest = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    assert latest["model"] == "claude:test"


def test_failure_is_reported(client, setup):
    models, _, document = setup
    models.append(FakeExtractor("ollama:test", error="Ollama nicht erreichbar"))
    client.post(f"/api/documents/{document.id}/extractions")
    latest = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    assert latest["status"] == "failed"
    assert "Ollama" in latest["error"]


def test_no_model_configured(client, setup):
    _, _, document = setup
    res = client.post(f"/api/documents/{document.id}/extractions")
    assert res.status_code == 503


def test_apply_takes_over_chosen_fields(client, db, setup):
    models, contract, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()

    res = client.post(
        f"/api/extractions/{extraction['id']}/apply",
        json={
            "keys": [
                "contract_date",
                "price_amount",
                "custom_fields.free_km",
                "contract_number",
                "payment_due_date",
            ],
            "price_valid_from": "2026-11-01",
        },
    )
    assert res.status_code == 200, res.text
    assert set(res.json()["changed"]) == {
        "contract_date",
        "price_amount",
        "custom_fields.free_km",
        "payment_due_date",
    }

    after = client.get(f"/api/contracts/{contract['id']}").json()
    assert after["contract_date"] == "2022-02-17"
    assert after["payment_due_date"] == "2022-09-05"
    assert after["custom_fields"]["free_km"] == 50000
    assert after["custom_fields"]["rate"] == "584.42"  # not chosen, untouched
    newest = max(after["prices"], key=lambda p: p["valid_from"])
    assert newest["valid_from"] == "2026-11-01"
    assert float(newest["amount"]) == 497.71
    # Unchanged values chosen by the user still count as confirmed from the document.
    contract_row = client.get(f"/api/contracts/{contract['id']}").json()
    assert contract_row["field_sources"]["contract_number"] == "document_confirmed"
    assert contract_row["field_sources"]["contract_date"] == "document_confirmed"
    fields = {f["key"]: f["status"] for f in res.json()["extraction"]["fields"]}
    assert fields["contract_date"] == "same"
    assert db.query(AuditLog).filter(AuditLog.field == "contract_date").count() == 1


def test_apply_rejects_unknown_fields(client, setup):
    models, _, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    res = client.post(f"/api/extractions/{extraction['id']}/apply", json={"keys": ["title"]})
    assert res.status_code == 422


def test_other_household_cannot_read(client, db, setup):
    models, _, document = setup
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert client.get(f"/api/documents/{document.id}/extractions/latest").status_code == 404
    assert client.post(f"/api/documents/{document.id}/extractions").status_code == 404


def test_price_on_same_day_is_corrected_not_duplicated(client, setup):
    models, contract, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    res = client.post(
        f"/api/extractions/{extraction['id']}/apply",
        json={"keys": ["price_amount"], "price_valid_from": "2023-04-01"},
    )
    assert res.status_code == 200, res.text
    prices = client.get(f"/api/contracts/{contract['id']}").json()["prices"]
    assert len(prices) == 1
    assert float(prices[0]["amount"]) == 497.71


def test_stale_running_extraction_is_replaced(client, db, setup):
    from datetime import UTC, datetime, timedelta

    from app.models import Extraction

    models, _, document = setup
    stale = Extraction(
        document_id=document.id,
        status="running",
        model="",
        prompt_version="x",
        raw_response="",
        suggested_fields={},
    )
    db.add(stale)
    db.commit()
    stale.created_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    models.append(FakeExtractor("ollama:test", GOOD))
    res = client.post(f"/api/documents/{document.id}/extractions")
    assert res.json()["id"] != str(stale.id)
    db.refresh(stale)
    assert stale.status == "failed"
    assert client.get(f"/api/documents/{document.id}/extractions/latest").json()["status"] == "done"


def test_apply_updates_provider_master_data(client, db, setup):
    from app.models import Provider

    models, contract, document = setup
    provider = Provider(
        household_id=document.household_id, name="Nordmark Autobank", email="alt@nma.example"
    )
    db.add(provider)
    db.commit()
    body = client.get(f"/api/contracts/{contract['id']}").json()
    body["provider_id"] = str(provider.id)
    client.put(f"/api/contracts/{contract['id']}", json=body)

    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    fields = {f["key"]: f for f in extraction["fields"]}
    assert fields["provider.email"]["status"] == "differs"
    assert fields["provider.email"]["current"] == "alt@nma.example"
    assert fields["provider.creditor_id"]["status"] == "new"

    res = client.post(
        f"/api/extractions/{extraction['id']}/apply",
        json={"keys": ["provider.email", "provider.creditor_id"]},
    )
    assert res.status_code == 200, res.text
    assert set(res.json()["changed"]) == {"provider.email", "provider.creditor_id"}
    db.refresh(provider)
    assert provider.email == "service@nordmark-autobank.example"
    assert provider.creditor_id == "DE98ZZZ09999999999"
    logged = {a.field for a in db.query(AuditLog).filter(AuditLog.entity_id == provider.id)}
    assert {"email", "creditor_id"} <= logged


def test_provider_fields_need_a_provider(client, setup):
    models, _, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    res = client.post(
        f"/api/extractions/{extraction['id']}/apply", json={"keys": ["provider.email"]}
    )
    assert res.status_code == 422
    assert "Anbieter" in res.json()["detail"]


def test_provider_name_and_fields_together(client, db, setup):
    from app.models import Contract, Provider

    models, contract, document = setup
    models.append(FakeExtractor("ollama:test", GOOD))
    client.post(f"/api/documents/{document.id}/extractions")
    extraction = client.get(f"/api/documents/{document.id}/extractions/latest").json()
    res = client.post(
        f"/api/extractions/{extraction['id']}/apply",
        json={"keys": ["provider_name", "provider.email"]},
    )
    assert res.status_code == 200, res.text
    row = db.get(Contract, contract["id"])
    provider = db.get(Provider, row.provider_id)
    assert provider.name == "Nordmark Autobank"
    assert provider.email == "service@nordmark-autobank.example"
