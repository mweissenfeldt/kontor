from contextlib import nullcontext

import pytest

from app.api.documents import get_paperless
from app.api.extractions import get_extractors, get_session_factory
from app.integrations.paperless import PaperlessDocument
from app.models import Document, Person, Role

from .helpers import make_household, make_user, sign_in
from .test_extractions import GOOD, FakeExtractor, field

TEXT = """Leasingvertrag vom 17.02.2022 zwischen Nordmark Autobank und Herrn Marco Muster
Vertragsnummer: 5000236422
Leasingnehmer: Marco Muster

Leasingrate monatlich inkl. MwSt. 497,71 EUR
Vereinbarte Gesamtfahrleistung 50.000 km - Laufzeit 48 Monate
Lastschrifteinzug gemäß SEPA-Lastschriftmandat, Mandatsreferenz: 5000236422
Kontakt: service@nordmark-autobank.example, Gläubiger-ID DE98ZZZ09999999999
"""

ANSWER = {**GOOD, "contract_type": field("Leasing/Finanzierung", "Leasingvertrag vom 17.02.2022")}


class FakePaperless:
    def __init__(self):
        self.uploads = []

    def content(self, document_id):
        return TEXT

    def document(self, document_id):
        return PaperlessDocument(document_id, f"Dokument {document_id}", "2026-11-01", None)

    def tagged(self, tag):
        assert tag == "vertrag-neu"
        return [
            PaperlessDocument(41, "Leasingvertrag", "2026-11-01", None),
            PaperlessDocument(42, "Hausratpolice", "2026-11-02", None),
        ]

    def upload(self, filename, content, content_type, title, tag=None, document_type=None):
        self.uploads.append((filename, title, tag))
        return "task-1"

    def task_document(self, task_id):
        return 77


@pytest.fixture
def admin(db):
    household = make_household(db)
    user = make_user(db, household, "marco@example.org")
    db.add(Person(household_id=household.id, name="Marco Muster"))
    db.add(Person(household_id=household.id, name="Anna Muster"))
    db.commit()
    return user


@pytest.fixture
def env(client, db, admin):
    sign_in(client, admin)
    paperless = FakePaperless()
    models: list[FakeExtractor] = []
    client.app.dependency_overrides[get_paperless] = lambda: paperless
    client.app.dependency_overrides[get_extractors] = lambda: models
    client.app.dependency_overrides[get_session_factory] = lambda: lambda: nullcontext(db)
    return paperless, models


def _types(client):
    return {t["name"]: t["id"] for t in client.get("/api/contract-types").json()}


def test_intake_lists_documents_and_tagged_paperless_documents(client, env):
    res = client.post("/api/intake/link", json={"paperless_id": 41})
    assert res.status_code == 201, res.text
    intake = client.get("/api/intake").json()
    assert [d["paperless_id"] for d in intake["documents"]] == [41]
    # 41 is already in Kontor, so only 42 is offered from the tag.
    assert [d["paperless_id"] for d in intake["tagged"]] == [42]
    assert client.post("/api/intake/link", json={"paperless_id": 41}).status_code == 409


def test_upload_goes_to_paperless_and_resolves_document_id(client, env):
    paperless, _ = env
    res = client.post(
        "/api/intake/upload",
        files={"file": ("Police.pdf", b"%PDF-1.4", "application/pdf")},
        headers={"X-Requested-With": "kontor"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["pending"] is True
    assert paperless.uploads == [("Police.pdf", "Police", "Vertrag")]
    intake = client.get("/api/intake").json()
    assert intake["documents"][0]["paperless_id"] == 77


def test_read_suggests_type_holder_and_type_fields(client, env):
    _, models = env
    model = FakeExtractor("ollama:test", ANSWER)
    models.append(model)
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    assert client.post(f"/api/documents/{doc['id']}/extractions").status_code == 202
    latest = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    assert latest["status"] == "done", latest
    fields = {f["key"]: f for f in latest["fields"]}
    assert fields["contract_type"]["value"] == "Leasing/Finanzierung"
    assert fields["custom_fields.free_km"]["value"] == 50000
    assert all(f["status"] in ("new", "empty") for f in latest["fields"])
    assert model.calls == 3  # general fields + type, the type's own fields, provider data
    assert latest["holder_name"] == "Marco Muster"


def test_given_type_skips_the_choice(client, env):
    _, models = env
    model = FakeExtractor("ollama:test", ANSWER)
    models.append(model)
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    leasing = _types(client)["Leasing/Finanzierung"]
    client.post(f"/api/documents/{doc['id']}/extractions", json={"contract_type_id": leasing})
    latest = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    assert model.calls == 2  # no type choice: the type's fields, then provider data
    fields = {f["key"]: f for f in latest["fields"]}
    assert fields["contract_type"]["value"] == "Leasing/Finanzierung"


def test_cloud_can_be_switched_off_per_document(client, env):
    _, models = env
    claude = FakeExtractor("claude:test", ANSWER)
    models.append(claude)
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    res = client.post(f"/api/documents/{doc['id']}/extractions", json={"allow_cloud": False})
    assert res.status_code == 503  # no local model left
    assert claude.calls == 0


def test_create_contract_from_document(client, db, env):
    _, models = env
    models.append(FakeExtractor("ollama:test", ANSWER))
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    client.post(f"/api/documents/{doc['id']}/extractions")
    extraction = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    holder = db.query(Person).filter(Person.name == "Marco Muster").one()
    types = _types(client)
    res = client.post(
        f"/api/intake/{doc['id']}/contract",
        json={
            "extraction_id": extraction["id"],
            "title": "Nordmark Autobank – Leasing",
            "contract_type_id": types["Leasing/Finanzierung"],
            "holder_person_id": str(holder.id),
            "keys": [
                "provider_name",
                "contract_number",
                "contract_date",
                "min_term_months",
                "price_amount",
                "payment_frequency_months",
                "custom_fields.free_km",
            ],
            "price_valid_from": "2022-09-05",
        },
    )
    assert res.status_code == 201, res.text
    contract = client.get(f"/api/contracts/{res.json()['contract_id']}").json()
    assert contract["title"] == "Nordmark Autobank – Leasing"
    assert contract["provider_name"] == "Nordmark Autobank"
    assert contract["holder_person_id"] == str(holder.id)
    assert contract["contract_number"] == "5000236422"
    assert contract["contract_date"] == "2022-02-17"
    assert contract["min_term_months"] == 48
    assert contract["custom_fields"] == {"free_km": 50000}
    assert contract["prices"][0]["valid_from"] == "2022-09-05"
    assert float(contract["monthly_cost"]) == 497.71
    assert contract["field_sources"]["contract_number"] == "document_confirmed"
    # The document moved from the intake to the contract.
    assert client.get("/api/intake").json()["documents"] == []
    docs = client.get(f"/api/contracts/{contract['id']}/documents").json()
    assert [d["paperless_id"] for d in docs] == [41]
    # A second create for the same document is refused.
    again = client.post(
        f"/api/intake/{doc['id']}/contract",
        json={"extraction_id": extraction["id"], "title": "x", "keys": []},
    )
    assert again.status_code == 409


def test_restricted_users_have_no_intake(client, db, env, admin):
    from app.models import Household

    household = db.get(Household, admin.household_id)
    restricted = make_user(db, household, "kind@example.org", role=Role.RESTRICTED)
    doc = Document(household_id=admin.household_id, paperless_id=41, role="contract")
    db.add(doc)
    db.commit()
    sign_in(client, restricted)
    assert client.get("/api/intake").status_code == 403
    assert client.get(f"/api/documents/{doc.id}/extractions/latest").status_code == 404


def test_remove_from_intake(client, env):
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    assert client.delete(f"/api/intake/{doc['id']}").status_code == 204
    assert client.get("/api/intake").json()["documents"] == []


def test_type_dates_are_checked_against_dates_of_the_first_pass(client, env):
    _, models = env
    answer = {
        **ANSWER,
        "custom_fields.term_end": field("2022-02-17", "Leasingvertrag vom 17.02.2022"),
    }
    models.append(FakeExtractor("ollama:test", answer))
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    client.post(f"/api/documents/{doc['id']}/extractions")
    fields = {
        f["key"]: f
        for f in client.get(f"/api/documents/{doc['id']}/extractions/latest").json()["fields"]
    }
    assert fields["custom_fields.term_end"]["note"] is not None
    assert fields["custom_fields.term_end"]["confidence"] <= 0.3


def test_notice_unit_without_number_is_dropped(client, env):
    _, models = env
    answer = {**ANSWER, "notice_unit": field("Monate", "Laufzeit 48 Monate")}
    models.append(FakeExtractor("ollama:test", answer))
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    client.post(f"/api/documents/{doc['id']}/extractions")
    extraction = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    res = client.post(
        f"/api/intake/{doc['id']}/contract",
        json={
            "extraction_id": extraction["id"],
            "title": "Leasing",
            "contract_type_id": _types(client)["Leasing/Finanzierung"],
            "keys": ["contract_number", "notice_unit"],
        },
    )
    assert res.status_code == 201, res.text
    contract = client.get(f"/api/contracts/{res.json()['contract_id']}").json()
    assert contract["notice_unit"] is None
    assert "notice_unit" not in contract["field_sources"] or (
        contract["field_sources"]["notice_unit"] != "document_confirmed"
    )


def test_create_fills_only_empty_provider_fields(client, db, env):
    from app.models import Provider

    admin_household = db.query(Person).first().household_id
    provider = Provider(
        household_id=admin_household, name="Nordmark Autobank", email="alt@nma.example"
    )
    db.add(provider)
    db.commit()
    _, models = env
    models.append(FakeExtractor("ollama:test", ANSWER))
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    client.post(f"/api/documents/{doc['id']}/extractions")
    extraction = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    res = client.post(
        f"/api/intake/{doc['id']}/contract",
        json={
            "extraction_id": extraction["id"],
            "title": "Leasing",
            "keys": ["provider_name", "provider.email", "provider.creditor_id"],
        },
    )
    assert res.status_code == 201, res.text
    db.refresh(provider)
    assert provider.email == "alt@nma.example"  # kept: Stammdaten are not overwritten here
    assert provider.creditor_id == "DE98ZZZ09999999999"


def test_scan_photos_are_removed_once_the_contract_exists(client, db, env, admin):
    from app.models import ScanBatch, ScanPage

    _, models = env
    models.append(FakeExtractor("ollama:test", ANSWER))
    doc = client.post("/api/intake/link", json={"paperless_id": 41}).json()
    # As if the document came from a scan whose photos are still kept.
    batch = ScanBatch(
        household_id=admin.household_id,
        role="contract",
        document_id=doc["id"],
        created_by_id=admin.id,
    )
    batch.pages.append(
        ScanPage(
            household_id=admin.household_id,
            position=0,
            content_type="image/jpeg",
            original=b"x",
            preview=b"x",
            result=b"x",
            detected_corners=[],
            confidence=0,
        )
    )
    db.add(batch)
    db.commit()
    client.post(f"/api/documents/{doc['id']}/extractions")
    extraction = client.get(f"/api/documents/{doc['id']}/extractions/latest").json()
    res = client.post(
        f"/api/intake/{doc['id']}/contract",
        json={"extraction_id": extraction["id"], "title": "Leasing", "keys": []},
    )
    assert res.status_code == 201, res.text
    db.expire_all()
    assert db.query(ScanBatch).count() == 0
    assert db.query(ScanPage).count() == 0
