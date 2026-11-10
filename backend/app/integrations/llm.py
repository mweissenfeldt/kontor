"""Language models for reading contract documents (SPEC.md: "Modellanbindung").

One small interface, two backends:

- `OllamaExtractor`: the shared Ollama on the VPS; data stays in the own network.
- `ClaudeExtractor`: Claude API via the Anthropic SDK; used as fallback or on request.

Both receive the same system prompt, user prompt and JSON schema and return the
parsed JSON object. Choosing between them is up to `app/services/extraction.py`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

import anthropic
import httpx


class ModelError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelAnswer:
    model: str
    raw: str
    data: dict


class Extractor(Protocol):
    name: str
    text_budget: int  # characters of document text the model can take

    def extract(self, system: str, prompt: str, schema: dict) -> ModelAnswer: ...


def _parse(model: str, raw: str) -> ModelAnswer:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ModelError(f"{model}: Antwort ist kein gültiges JSON") from exc
    if not isinstance(data, dict):
        raise ModelError(f"{model}: Antwort ist kein JSON-Objekt")
    return ModelAnswer(model=model, raw=raw, data=data)


class OllamaExtractor:
    def __init__(
        self,
        base_url: str,
        model: str,
        num_ctx: int = 8192,
        text_budget: int = 12_000,
        timeout: float = 300,
        transport: httpx.BaseTransport | None = None,
    ):
        self.name = f"ollama:{model}"
        self._model = model
        self._num_ctx = num_ctx
        self.text_budget = text_budget
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def extract(self, system: str, prompt: str, schema: dict) -> ModelAnswer:
        try:
            res = self._http.post(
                "/api/chat",
                json={
                    "model": self._model,
                    "stream": False,
                    "format": schema,
                    "options": {"temperature": 0, "num_ctx": self._num_ctx},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
        except httpx.HTTPError as exc:
            raise ModelError(f"Ollama nicht erreichbar: {exc.__class__.__name__}") from exc
        if res.is_error:
            raise ModelError(f"Ollama: {res.status_code}")
        content = res.json().get("message", {}).get("content", "")
        return _parse(self.name, content)


class ClaudeExtractor:
    def __init__(
        self,
        api_key: str,
        model: str = "claude-opus-5-5",
        text_budget: int = 400_000,
        client: anthropic.Anthropic | None = None,
    ):
        self.name = f"claude:{model}"
        self._model = model
        self.text_budget = text_budget
        self._client = client or anthropic.Anthropic(api_key=api_key, timeout=300, max_retries=2)

    def extract(self, system: str, prompt: str, schema: dict) -> ModelAnswer:
        try:
            response = self._client.beta.messages.create(
                model=self._model,
                max_tokens=16_000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": schema},
                },
                # Re-run on another model if a safety classifier declines.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise ModelError("Claude-API: Schlüssel ungültig") from exc
        except anthropic.RateLimitError as exc:
            raise ModelError("Claude-API: Limit erreicht, später erneut versuchen") from exc
        except anthropic.APIStatusError as exc:
            raise ModelError(f"Claude-API: {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelError("Claude-API nicht erreichbar") from exc
        if response.stop_reason == "refusal":
            raise ModelError("Claude-API hat das Dokument abgelehnt")
        if response.stop_reason == "max_tokens":
            raise ModelError("Claude-API: Antwort abgeschnitten")
        text = next((b.text for b in response.content if b.type == "text"), "")
        return _parse(f"claude:{response.model}", text)
