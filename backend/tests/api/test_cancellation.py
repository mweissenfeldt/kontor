from datetime import date, timedelta

import pytest

from app.api.cancellation import get_paperless_optional
from app.api.documents import get_paperless
from app.integrations.paperless import PaperlessDocument
from app.models import Deadline, Document, Household, Provider, Role

from .helpers import make_household, make_user, sign_in


class FakePaperless:
    def __init__(self):
        self.uploads = []

    def upload(self, filename, content, content_type, title, tag=None, document_type=None):
        self.uploads.append((filename, content[:4], document_type))
        return "task-9"

    def document(self, document_id):
        return PaperlessDocument(document_id, "Bestätigung", None, None)


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


@pytest.fixture
def paperless(client):
    fake = FakePaperless()
    client.app.dependency_overrides[get_paperless_optional] = lambda: fake
    client.app.dependency_overrides[get_paperless] = lambda: fake
    return fake


@pytest.fixture
def contract(client, db, admin):
    sign_in(client, admin)
    db.get(Household, admin.household_id).sender_address = "Bocksberg 20b\n22395 Hamburg"
    provider = Provider(
        household_id=admin.household_id,
        name="Stadtwerke",
        address="Hauptstr. 1\n20095 Hamburg",
        cancellation_address="Postfach 9\n20001 Hamburg",
    )
    db.add(provider)
    db.commit()
    start = date.today() - timedelta(days=300)
    res = client.post(
        "/api/contracts",
        json={
            "title": "Strom",
            "provider_id": str(provider.id),
            "contract_number": "4711",
            "mandate_reference": "M-1",
            "start_date": start.isoformat(),
            "min_term_months": 12,
            "renewal_months": 12,
            "notice_amount": 1,
            "notice_unit": "months",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_draft_prefills_addresses_date_and_text(client, contract, paperless):
    res = client.get(f"/api/contracts/{contract['id']}/cancellation")
    assert res.status_code == 200, res.text
    draft = res.json()
    assert draft["sender_address"] == "Bocksberg 20b\n22395 Hamburg"
    assert draft["recipient_name"] == "Stadtwerke"
    assert draft["recipient_address"] == "Postfach 9\n20001 Hamburg"  # cancellation address first
    assert draft["cancel_to"] == contract["deadline"]["term_end"]
    assert any("M-1" in p for p in draft["paragraphs"])
    assert draft["paperless"] is True
    assert draft["filename"].startswith("Kuendigung-Strom-")


def test_pdf_download_has_no_side_effects(client, contract):
    draft = client.get(f"/api/contracts/{contract['id']}/cancellation").json()
    res = client.post(f"/api/contracts/{contract['id']}/cancellation/pdf", json=draft)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")
    assert client.get(f"/api/contracts/{contract['id']}").json()["status"] == "active"


def test_missing_address_is_reported_per_field(client, contract):
    res = client.post(
        f"/api/contracts/{contract['id']}/cancellation/pdf",
        json={"sender_name": "Marco", "recipient_name": "X"},
    )
    assert res.status_code == 422
    fields = res.json()["detail"]["fields"]
    assert set(fields) == {"sender_address", "recipient_address"}


def test_record_marks_cancelled_with_follow_up_and_paperless_copy(client, db, contract, paperless):
    draft = client.get(f"/api/contracts/{contract['id']}/cancellation").json()
    res = client.post(
        f"/api/contracts/{contract['id']}/cancellation",
        json={**draft, "save_recipient_address": True, "recipient_address": "Neu 1\n1 Ort"},
    )
    assert res.status_code == 200, res.text
    after = res.json()
    assert after["status"] == "cancelled"
    assert after["cancelled_to"] == draft["cancel_to"]
    assert after["cancellation_sent_on"] == date.today().isoformat()
    assert after["cancellation_confirmed_on"] is None
    follow_up = db.query(Deadline).filter(Deadline.rule == "Kündigungsbestätigung prüfen").one()
    assert follow_up.due_date == date.today() + timedelta(days=14)
    assert paperless.uploads[0][1:] == (b"%PDF", "Kündigung")
    doc = db.query(Document).filter(Document.contract_id == contract["id"]).one()
    assert doc.role == "cancellation_letter"
    assert db.query(Provider).one().cancellation_address == "Neu 1\n1 Ort"
    # Recording again does not stack follow-ups.
    client.post(
        f"/api/contracts/{contract['id']}/cancellation", json={**draft, "store_in_paperless": False}
    )
    assert db.query(Deadline).filter(Deadline.rule == "Kündigungsbestätigung prüfen").count() == 1


def test_confirm_closes_follow_up(client, db, contract, paperless):
    draft = client.get(f"/api/contracts/{contract['id']}/cancellation").json()
    client.post(f"/api/contracts/{contract['id']}/cancellation", json=draft)
    res = client.post(f"/api/contracts/{contract['id']}/cancellation/confirm", json={})
    assert res.status_code == 200
    assert res.json()["cancellation_confirmed_on"] == date.today().isoformat()
    follow_up = db.query(Deadline).filter(Deadline.rule == "Kündigungsbestätigung prüfen").one()
    assert follow_up.status == "done"


def test_confirmation_document_confirms_automatically(client, db, contract, paperless):
    draft = client.get(f"/api/contracts/{contract['id']}/cancellation").json()
    client.post(f"/api/contracts/{contract['id']}/cancellation", json=draft)
    res = client.post(
        f"/api/contracts/{contract['id']}/documents/link",
        json={"paperless_id": 77, "role": "cancellation_confirmation"},
    )
    assert res.status_code == 201, res.text
    after = client.get(f"/api/contracts/{contract['id']}").json()
    assert after["cancellation_confirmed_on"] == date.today().isoformat()


def test_confirm_requires_cancellation(client, contract):
    res = client.post(f"/api/contracts/{contract['id']}/cancellation/confirm", json={})
    assert res.status_code == 409


def test_only_admins_save_household_sender(client, db, contract, admin, paperless):
    from app.models import Contract, Person

    household = db.get(Household, admin.household_id)
    member = make_user(db, household, "a@example.org", role=Role.MEMBER)
    person = db.query(Person).filter(Person.user_id == member.id).one()
    db.get(Contract, contract["id"]).holder_person_id = person.id  # member may edit it
    db.commit()
    sign_in(client, member)
    draft = client.get(f"/api/contracts/{contract['id']}/cancellation").json()
    res = client.post(
        f"/api/contracts/{contract['id']}/cancellation",
        json={**draft, "save_sender_address": True},
    )
    assert res.status_code == 403
    ok = client.post(f"/api/contracts/{contract['id']}/cancellation", json=draft)
    assert ok.status_code == 200, ok.text
