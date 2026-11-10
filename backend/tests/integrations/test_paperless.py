import json

import httpx
import pytest

from app.integrations.paperless import PaperlessClient, PaperlessError


def make(handler):
    return PaperlessClient(
        "http://paperless:8000", "secret", transport=httpx.MockTransport(handler)
    )


def test_upload_sets_tag_type_and_returns_task():
    posted = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/tags/":
            return httpx.Response(200, json={"results": [{"id": 7, "name": "Vertrag"}]})
        if path == "/api/document_types/":
            return httpx.Response(200, json={"results": [{"id": 3, "name": "Vertrag"}]})
        if path == "/api/documents/post_document/":
            posted["body"] = request.content
            posted["auth"] = request.headers["authorization"]
            return httpx.Response(200, text=json.dumps("task-uuid"))
        return httpx.Response(404)

    task = make(handler).upload(
        "police.pdf", b"%PDF", "application/pdf", "Hausrat", tag="Vertrag", document_type="Vertrag"
    )
    assert task == "task-uuid"
    assert posted["auth"] == "Token secret"
    body = posted["body"]
    assert b'name="tags"\r\n\r\n7' in body and b'name="document_type"\r\n\r\n3' in body
    assert b'filename="police.pdf"' in body


def test_task_states():
    responses = iter(
        [
            [],
            [{"status": "STARTED", "related_document": None}],
            [{"status": "SUCCESS", "related_document": "42"}],
            [{"status": "FAILURE", "result": "Duplikat"}],
        ]
    )
    client = make(lambda request: httpx.Response(200, json=next(responses)))
    assert client.task_document("t") is None
    assert client.task_document("t") is None
    assert client.task_document("t") == 42
    with pytest.raises(PaperlessError, match="Duplikat"):
        client.task_document("t")


def test_task_states_api_v10():
    responses = iter(
        [
            {"count": 0, "results": []},
            {"count": 1, "results": [{"status": "started", "related_document_ids": []}]},
            {"count": 1, "results": [{"status": "success", "related_document_ids": [99]}]},
            {"count": 1, "results": [{"status": "failure", "result_data": "Duplikat von 12"}]},
        ]
    )
    client = make(lambda request: httpx.Response(200, json=next(responses)))
    assert client.task_document("t") is None
    assert client.task_document("t") is None
    assert client.task_document("t") == 99
    with pytest.raises(PaperlessError, match="Duplikat"):
        client.task_document("t")


def test_document_and_search():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/documents/5/":
            return httpx.Response(200, json={"id": 5, "title": "Police", "created": "2024-01-02"})
        assert request.url.params["query"] == "hausrat"
        return httpx.Response(200, json={"results": [{"id": 5, "title": "Police"}]})

    client = make(handler)
    assert client.document(5).title == "Police"
    assert [d.id for d in client.search("hausrat")] == [5]


def test_errors_are_raised():
    with pytest.raises(PaperlessError):
        make(lambda request: httpx.Response(500)).document(1)
