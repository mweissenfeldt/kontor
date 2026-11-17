"""Hermes agent (NousResearch hermes-agent) via its OpenAI-compatible API server.

Hermes runs on the VPS with Claude as main model and Brave as web search. One
request is a full agent run with web research: minutes, not seconds.
"""

from __future__ import annotations

import httpx


class HermesError(RuntimeError):
    pass


class HermesClient:
    def __init__(
        self,
        url: str,
        key: str,
        timeout: float = 600,
        transport: httpx.BaseTransport | None = None,
    ):
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
            transport=transport,
        )

    def ask(self, prompt: str) -> str:
        body = {
            "model": "hermes-agent",
            "stream": False,
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            res = self._http.post("/chat/completions", json=body)
        except httpx.HTTPError as exc:
            raise HermesError(f"Hermes nicht erreichbar: {exc.__class__.__name__}") from exc
        if res.status_code != 200:
            raise HermesError(f"Hermes antwortet mit HTTP {res.status_code}")
        try:
            return res.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise HermesError("Unerwartete Antwort von Hermes") from exc
