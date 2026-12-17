"""Scanning with the phone camera: pages, corners, order, PDF to Paperless."""

import cv2
import pytest
from sqlalchemy import select

from app.api.documents import get_paperless
from app.models import Document, Household, Role, ScanBatch, ScanPage
from app.services import scan as images
from tests import scan_samples as samples

from .helpers import make_household, make_user, sign_in

HEADERS = {"X-Requested-With": "kontor"}


class FakePaperless:
    def __init__(self):
        self.uploads = []

    def upload(self, filename, content, content_type, title, tag=None, document_type=None):
        self.uploads.append(
            {
                "filename": filename,
                "content": content,
                "type": content_type,
                "title": title,
                "document_type": document_type,
            }
        )
        return "task-9"

    def task_document(self, task_id):
        return None


def _photo(name: str) -> bytes:
    sample = next(s for s in samples.samples() if s.name == name)
    ok, data = cv2.imencode(".jpg", sample.image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert ok
    return data.tobytes()


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "erika@example.org")


@pytest.fixture
def paperless(client, admin):
    sign_in(client, admin)
    fake = FakePaperless()
    client.app.dependency_overrides[get_paperless] = lambda: fake
    return fake


def _scan(client, **body) -> dict:
    res = client.post("/api/scans", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _add(client, scan_id, name="hell_auf_dunkel", filename="seite.jpg", content=None):
    return client.post(
        f"/api/scans/{scan_id}/pages",
        files={"file": (filename, content or _photo(name), "image/jpeg")},
        headers=HEADERS,
    )


def test_clear_photo_is_cropped_on_upload(client, paperless):
    scan = _scan(client)
    res = _add(client, scan["id"])
    assert res.status_code == 201, res.text
    page = res.json()
    assert page["auto"] and not page["needs_review"]
    assert page["corners"] == page["detected_corners"]
    assert float(page["confidence"]) >= scan["threshold"]

    result = client.get(f"/api/scans/pages/{page['id']}/result")
    assert result.headers["content-type"] == "image/jpeg"
    image = images.decode(result.content)
    assert image.shape[0] / image.shape[1] == pytest.approx(297 / 210, rel=0.01)


def test_unsure_photo_waits_for_corners_and_blocks_finish(client, paperless):
    scan = _scan(client)
    page = _add(client, scan["id"], "blatt_angeschnitten").json()
    assert page["needs_review"] and page["corners"] is None
    assert len(page["detected_corners"]) == 4  # best guess for the editor

    res = client.post(f"/api/scans/{scan['id']}/finish")
    assert res.status_code == 409
    assert "Seite 1" in res.json()["detail"]

    corners = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    res = client.put(f"/api/scans/pages/{page['id']}", json={"corners": corners})
    assert res.status_code == 200, res.text
    assert res.json()["corners"] == corners
    assert not res.json()["needs_review"] and not res.json()["auto"]


def test_corners_are_validated_and_reordered(client, paperless):
    scan = _scan(client)
    page = _add(client, scan["id"]).json()
    dart = [[0.1, 0.1], [0.5, 0.35], [0.9, 0.1], [0.5, 0.9]]
    res = client.put(f"/api/scans/pages/{page['id']}", json={"corners": dart})
    assert res.status_code == 422
    shuffled = [[0.9, 0.9], [0.1, 0.1], [0.1, 0.9], [0.9, 0.1]]
    res = client.put(f"/api/scans/pages/{page['id']}", json={"corners": shuffled})
    assert res.json()["corners"] == [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


def test_whole_photo_and_original_switch(client, paperless):
    scan = _scan(client)
    page = _add(client, scan["id"]).json()
    before = client.get(f"/api/scans/pages/{page['id']}/result").content
    res = client.put(f"/api/scans/pages/{page['id']}", json={"enhanced": False})
    assert res.json()["enhanced"] is False and res.json()["corners"] is not None
    assert client.get(f"/api/scans/pages/{page['id']}/result").content != before
    res = client.put(f"/api/scans/pages/{page['id']}", json={"whole": True})
    assert res.json()["corners"] is None and not res.json()["needs_review"]
    assert res.json()["version"] != page["version"]


def test_order_delete_and_finish_builds_one_pdf(client, db, paperless):
    scan = _scan(client)
    first = _add(client, scan["id"], "hell_auf_dunkel").json()
    second = _add(client, scan["id"], "querformat_quer_blatt").json()
    third = _add(client, scan["id"], "schraeg").json()

    res = client.put(
        f"/api/scans/{scan['id']}/order",
        json={"page_ids": [third["id"], first["id"], second["id"]]},
    )
    assert [p["id"] for p in res.json()["pages"]] == [third["id"], first["id"], second["id"]]
    assert client.delete(f"/api/scans/pages/{first['id']}").status_code == 204
    pages = client.get(f"/api/scans/{scan['id']}").json()["pages"]
    assert [(p["id"], p["position"]) for p in pages] == [(third["id"], 0), (second["id"], 1)]

    res = client.post(f"/api/scans/{scan['id']}/finish", json={"title": "Hausrat Police"})
    assert res.status_code == 200, res.text
    upload = paperless.uploads[0]
    assert upload["type"] == "application/pdf" and upload["title"] == "Hausrat Police"
    assert upload["content"].startswith(b"%PDF")
    assert upload["content"].count(b"/MediaBox") == 2

    document = db.get(Document, res.json()["document_id"])
    assert document.contract_id is None  # into the intake
    assert document.paperless_task_id == "task-9"
    # Photos stay until the contract is confirmed; the scan is closed.
    assert db.scalar(select(ScanBatch.document_id)) == document.id
    assert client.get("/api/scans/open").json() is None
    assert _add(client, scan["id"]).status_code == 409


def test_scan_for_contract_links_document(client, db, paperless):
    contract = client.post("/api/contracts", json={"title": "Hausrat"}).json()
    scan = _scan(client, contract_id=contract["id"], role="policy")
    _add(client, scan["id"])
    assert client.get(f"/api/scans/open?contract_id={contract['id']}").json()["id"] == scan["id"]
    assert client.get("/api/scans/open").json() is None
    res = client.post(f"/api/scans/{scan['id']}/finish")
    document = db.get(Document, res.json()["document_id"])
    assert document.contract_id is not None
    assert paperless.uploads[0]["title"].startswith("Hausrat – Scan vom ")
    assert paperless.uploads[0]["document_type"] == "Versicherung"
    docs = client.get(f"/api/contracts/{contract['id']}/documents").json()
    assert [d["id"] for d in docs] == [str(document.id)]


def test_heic_photo_is_accepted(client, paperless):
    from PIL import Image

    sample = next(s for s in samples.samples() if s.name == "hell_auf_dunkel")
    img = Image.fromarray(cv2.cvtColor(sample.image, cv2.COLOR_BGR2RGB))
    import io

    buf = io.BytesIO()
    try:
        img.save(buf, "HEIF")
    except (KeyError, OSError) as exc:  # pragma: no cover
        pytest.skip(f"HEIC-Encoder fehlt: {exc}")
    scan = _scan(client)
    res = client.post(
        f"/api/scans/{scan['id']}/pages",
        files={"file": ("IMG_0001.HEIC", buf.getvalue(), "")},
        headers=HEADERS,
    )
    assert res.status_code == 201, res.text
    assert res.json()["auto"]


def test_rejects_non_images_and_uploads_without_header(client, paperless):
    scan = _scan(client)
    res = client.post(
        f"/api/scans/{scan['id']}/pages",
        files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")},
        headers=HEADERS,
    )
    assert res.status_code == 400
    res = client.post(
        f"/api/scans/{scan['id']}/pages",
        files={"file": ("a.jpg", b"kaputt", "image/jpeg")},
        headers=HEADERS,
    )
    assert res.status_code == 400
    assert "nicht lesen" in res.json()["detail"]
    res = client.post(
        f"/api/scans/{scan['id']}/pages",
        files={"file": ("a.jpg", _photo("hell_auf_dunkel"), "image/jpeg")},
    )
    assert res.status_code == 400


def test_images_need_sign_in_and_same_household(client, db, paperless):
    scan = _scan(client)
    page = _add(client, scan["id"]).json()
    for variant in ("original", "preview", "result", "thumb"):
        assert client.get(f"/api/scans/pages/{page['id']}/{variant}").status_code == 200

    other = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, other)
    assert client.get(f"/api/scans/pages/{page['id']}/original").status_code == 404
    assert client.get(f"/api/scans/{scan['id']}").status_code == 404

    client.cookies.clear()
    assert client.get(f"/api/scans/pages/{page['id']}/original").status_code == 401


def test_restricted_member_cannot_scan_into_intake(client, db, admin, paperless):
    kid = make_user(
        db, db.get(Household, admin.household_id), "kind@example.org", role=Role.RESTRICTED
    )
    sign_in(client, kid)
    assert client.post("/api/scans", json={}).status_code == 403


def test_discard_removes_photos(client, db, paperless):
    scan = _scan(client)
    _add(client, scan["id"])
    assert client.delete(f"/api/scans/{scan['id']}").status_code == 204
    assert db.scalar(select(ScanPage)) is None
