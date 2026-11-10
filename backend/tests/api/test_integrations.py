from datetime import date, timedelta

import httpx
import pytest

from app.api.documents import get_paperless
from app.config import get_settings
from app.integrations.caldav import CalDavClient
from app.integrations.paperless import PaperlessClient
from app.models import Deadline, Document, SyncJob
from app.services import sync
from tests.api.helpers import make_household, make_user, sign_in


class FakeRadicale:
    """In-memory CalDAV collection behind an httpx MockTransport."""

    def __init__(self):
        self.items: dict[str, str] = {}
        self.fail = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            return httpx.Response(503)
        name = request.url.path.rsplit("/", 1)[-1]
        if request.method == "PUT":
            self.items[name] = request.content.decode()
            return httpx.Response(201)
        if request.method == "GET":
            return (
                httpx.Response(200, text=self.items[name])
                if name in self.items
                else httpx.Response(404)
            )
        if request.method == "DELETE":
            self.items.pop(name, None)
            return httpx.Response(204)
        return httpx.Response(405)


class FakePaperless:
    def __init__(self):
        self.task_result = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path in ("/api/tags/", "/api/document_types/"):
            return httpx.Response(200, json={"results": [{"id": 1}]})
        if path == "/api/documents/post_document/":
            return httpx.Response(200, json="task-1")
        if path == "/api/tasks/":
            return httpx.Response(
                200,
                json=[{"status": "SUCCESS", "related_document": self.task_result}]
                if self.task_result
                else [],
            )
        if path == "/api/documents/":
            return httpx.Response(200, json={"results": [{"id": 77, "title": "Police Hausrat"}]})
        if path.startswith("/api/documents/") and path.endswith("/thumb/"):
            return httpx.Response(200, content=b"img", headers={"content-type": "image/webp"})
        if path.startswith("/api/documents/"):
            doc_id = int(path.strip("/").split("/")[-1])
            return httpx.Response(200, json={"id": doc_id, "title": f"Dokument {doc_id}"})
        return httpx.Response(404)


@pytest.fixture
def radicale():
    return FakeRadicale()


@pytest.fixture
def paperless_fake():
    return FakePaperless()


@pytest.fixture
def integrations(monkeypatch, client, radicale, paperless_fake):
    settings = get_settings()
    for key, value in {
        "caldav_url": "https://cal.test",
        "caldav_user": "marco",
        "caldav_password": "pw",
        "caldav_collection": "abc",
        "paperless_url": "http://paperless",
        "paperless_token": "t",
        "paperless_public_url": "https://archiv.test",
        "service_token": "s3cret",
    }.items():
        monkeypatch.setattr(settings, key, value)
    clients = sync.Clients(
        caldav=CalDavClient(
            "https://cal.test", "marco", "pw", "abc", transport=httpx.MockTransport(radicale)
        ),
        paperless=PaperlessClient(
            "http://paperless", "t", transport=httpx.MockTransport(paperless_fake)
        ),
    )
    monkeypatch.setattr(sync, "clients_from_settings", lambda settings=None: clients)
    client.app.dependency_overrides[get_paperless] = lambda: clients.paperless
    return clients


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


def contract_with_deadline(client, start=None):
    start = start or (date.today() - timedelta(days=300)).isoformat()
    res = client.post(
        "/api/contracts",
        json={
            "title": "Strom",
            "start_date": start,
            "min_term_months": 12,
            "renewal_months": 12,
            "notice_amount": 1,
            "notice_unit": "months",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_deadline_becomes_reminder_task_and_completion_is_read_back(
    client, db, admin, integrations, radicale
):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    assert db.query(SyncJob).filter_by(kind="caldav_deadline").count() == 1

    assert sync.process(db, integrations)["done"] == 1
    [(name, ics)] = radicale.items.items()
    assert "SUMMARY:Kündigen bis" in ics and "Strom" in ics
    deadline = db.query(Deadline).filter_by(contract_id=contract["id"]).one()
    assert deadline.caldav_uid.startswith("kontor-")

    # Ticked off in Super Productivity -> done in Kontor after the next refresh.
    radicale.items[name] = ics.replace("STATUS:NEEDS-ACTION", "STATUS:COMPLETED")
    sync.refresh_reminders(db)
    sync.process(db, integrations)
    db.refresh(deadline)
    assert deadline.status == "done"


def test_deleting_the_contract_removes_the_task(client, db, admin, integrations, radicale):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    sync.process(db, integrations)
    assert len(radicale.items) == 1
    assert client.delete(f"/api/contracts/{contract['id']}").status_code == 204
    sync.process(db, integrations)
    assert radicale.items == {}


def test_failures_are_retried_and_reported(client, db, admin, integrations, radicale):
    sign_in(client, admin)
    contract_with_deadline(client)
    radicale.fail = True
    assert sync.process(db, integrations)["failed"] == 1
    job = db.query(SyncJob).one()
    assert job.attempts == 1 and "503" in job.last_error and job.done_at is None
    status = client.get("/api/integrations/status").json()
    assert status["caldav"] is True and status["open_jobs"] == 1


def test_follow_up_decision_creates_reminder_deadline(client, db, admin, integrations):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    follow = (date.today() + timedelta(days=20)).isoformat()
    client.post(
        f"/api/contracts/{contract['id']}/decisions",
        json={"decision": "later", "note": "Angebote holen", "follow_up_on": follow},
    )
    kinds = {d["kind"]: d for d in client.get("/api/deadlines").json()}
    assert kinds["follow_up"]["due_date"] == follow
    assert "Angebote holen" in kinds["follow_up"]["rule"]
    # A newer follow-up replaces the old one.
    client.post(f"/api/contracts/{contract['id']}/decisions", json={"decision": "keep"})
    assert "follow_up" not in {d["kind"] for d in client.get("/api/deadlines").json()}


def test_due_endpoint_for_n8n(client, db, admin, integrations):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    deadline = db.query(Deadline).filter_by(contract_id=contract["id"]).one()
    assert client.get("/api/integrations/due").status_code == 401
    on = (deadline.due_date - timedelta(days=7)).isoformat()
    res = client.get(f"/api/integrations/due?on={on}", headers={"Authorization": "Bearer s3cret"})
    assert res.status_code == 200
    [item] = res.json()["items"]
    assert item["kind"] == "reminder" and item["days_left"] == 7
    assert item["url"].endswith(f"/vertraege/{contract['id']}")


def test_decision_question_60_days_ahead_for_expensive_contracts(client, db, admin, integrations):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={"valid_from": "2020-01-01", "amount": "30", "interval_months": 1},
    )
    deadline = db.query(Deadline).filter_by(contract_id=contract["id"]).one()
    on = (deadline.due_date - timedelta(days=60)).isoformat()
    items = client.get(
        f"/api/integrations/due?on={on}", headers={"Authorization": "Bearer s3cret"}
    ).json()["items"]
    assert [i["kind"] for i in items] == ["decision_question"]
    assert "behalten oder kündigen" in items[0]["text"]


def test_upload_link_thumbnail_and_search(client, db, admin, integrations, paperless_fake):
    sign_in(client, admin)
    contract = contract_with_deadline(client)
    url = f"/api/contracts/{contract['id']}/documents"
    files = {"file": ("police.pdf", b"%PDF-1.4", "application/pdf")}
    assert (
        client.post(url, files=files, data={"role": "policy"}).status_code == 400
    )  # header missing
    res = client.post(
        url, files=files, data={"role": "policy"}, headers={"X-Requested-With": "kontor"}
    )
    assert res.status_code == 201, res.text
    uploaded = res.json()
    assert uploaded["pending"] is True and uploaded["paperless_url"] is None

    sync.process(db, integrations)  # Paperless still busy
    paperless_fake.task_result = 55
    db.query(SyncJob).update({SyncJob.next_attempt_at: SyncJob.created_at})
    db.commit()
    sync.process(db, integrations)
    [doc] = client.get(url).json()
    assert (
        doc["paperless_id"] == 55
        and doc["paperless_url"] == "https://archiv.test/documents/55/details"
    )

    hits = client.get("/api/paperless/search?q=hausrat").json()
    assert hits == [
        {"paperless_id": 77, "title": "Police Hausrat", "created": None, "linked": False}
    ]
    linked = client.post(f"{url}/link", json={"paperless_id": 77, "role": "contract"}).json()
    assert linked["title"] == "Dokument 77"
    assert client.get("/api/paperless/search?q=hausrat").json()[0]["linked"] is True

    thumb = client.get(f"/api/documents/{doc['id']}/thumb")
    assert thumb.status_code == 200 and thumb.content == b"img"
    assert client.delete(f"/api/documents/{linked['id']}").status_code == 204
    assert db.query(Document).count() == 1
