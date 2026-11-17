import httpx
import pytest

from app.integrations.hermes import HermesClient, HermesError


def test_ask_sends_bearer_and_returns_content():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["path"] = request.url.path
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = HermesClient("http://hermes:8642/v1/", "k", transport=httpx.MockTransport(handler))
    assert client.ask("Frage") == "{}"
    assert seen == {"auth": "Bearer k", "path": "/v1/chat/completions"}


def test_errors_become_hermes_error():
    bad = HermesClient(
        "http://h/v1", "k", transport=httpx.MockTransport(lambda r: httpx.Response(401))
    )
    with pytest.raises(HermesError, match="401"):
        bad.ask("x")

    def boom(request):
        raise httpx.ConnectError("nope")

    down = HermesClient("http://h/v1", "k", transport=httpx.MockTransport(boom))
    with pytest.raises(HermesError, match="nicht erreichbar"):
        down.ask("x")
