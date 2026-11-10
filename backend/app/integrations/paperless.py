"""Paperless-ngx REST API: upload, task status, metadata, thumbnails, search.

Documents stay in Paperless; Kontor only keeps the document id (SPEC.md:
"Nichts doppelt ablegen").
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx


class PaperlessError(RuntimeError):
    pass


@dataclass(frozen=True)
class PaperlessDocument:
    id: int
    title: str
    created: str | None
    correspondent: int | None


class PaperlessClient:
    def __init__(self, base_url: str, token: str, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Token {token}", "Accept": "application/json; version=10"},
            timeout=30,
            transport=transport,
        )
        self._ids: dict[tuple[str, str], int | None] = {}

    def _get(self, path: str, **params) -> httpx.Response:
        try:
            res = self._http.get(path, params=params)
        except httpx.HTTPError as exc:
            raise PaperlessError("Paperless ist nicht erreichbar") from exc
        if res.is_error:
            raise PaperlessError(f"Paperless {path}: {res.status_code}")
        return res

    def _id_by_name(self, kind: str, name: str) -> int | None:
        """Id of a tag or document type by exact name (cached per client)."""
        key = (kind, name)
        if key not in self._ids:
            results = self._get(f"/api/{kind}/", name__iexact=name).json().get("results", [])
            self._ids[key] = results[0]["id"] if results else None
        return self._ids[key]

    def upload(
        self,
        filename: str,
        content: bytes,
        content_type: str,
        title: str,
        tag: str | None = None,
        document_type: str | None = None,
    ) -> str:
        """Hand a file to Paperless; returns the consumption task id."""
        data: dict[str, str | list[str]] = {"title": title}
        if tag and (tag_id := self._id_by_name("tags", tag)):
            data["tags"] = [str(tag_id)]
        if document_type and (type_id := self._id_by_name("document_types", document_type)):
            data["document_type"] = str(type_id)
        res = self._http.post(
            "/api/documents/post_document/",
            data=data,
            files={"document": (filename, content, content_type)},
        )
        if res.is_error:
            raise PaperlessError(f"Upload abgelehnt ({res.status_code})")
        return str(res.json())  # Paperless answers with the task id as a JSON string

    def task_document(self, task_id: str) -> int | None:
        """Document id once the upload is consumed; None while pending.

        Raises PaperlessError if Paperless rejected the file (e.g. duplicate).
        """
        data = self._get("/api/tasks/", task_id=task_id).json()
        # API v10 paginates tasks; older versions return a plain list.
        tasks = data.get("results", []) if isinstance(data, dict) else data
        task = tasks[0] if tasks else None
        if task is None:
            return None
        if str(task.get("status", "")).lower() == "failure":
            detail = task.get("result_data") or task.get("result")
            raise PaperlessError(
                str(detail) if detail else "Paperless konnte das Dokument nicht verarbeiten"
            )
        related = task.get("related_document_ids") or (
            [task["related_document"]] if task.get("related_document") else []
        )
        return int(related[0]) if related else None

    def document(self, document_id: int) -> PaperlessDocument:
        data = self._get(f"/api/documents/{document_id}/").json()
        return PaperlessDocument(
            id=data["id"],
            title=data.get("title") or f"Dokument {document_id}",
            created=data.get("created"),
            correspondent=data.get("correspondent"),
        )

    def content(self, document_id: int) -> str:
        """Text recognised by Paperless (OCR)."""
        return self._get(f"/api/documents/{document_id}/").json().get("content") or ""

    def thumbnail(self, document_id: int) -> tuple[bytes, str]:
        res = self._get(f"/api/documents/{document_id}/thumb/")
        return res.content, res.headers.get("content-type", "image/webp")

    def tagged(self, tag: str, limit: int = 50) -> list[PaperlessDocument]:
        """Documents carrying a tag (e.g. "vertrag-neu"), newest first."""
        results = self._get(
            "/api/documents/", tags__name__iexact=tag, page_size=limit, ordering="-created"
        ).json()["results"]
        return [
            PaperlessDocument(
                r["id"], r.get("title") or "", r.get("created"), r.get("correspondent")
            )
            for r in results
        ]

    def search(self, query: str, limit: int = 15) -> list[PaperlessDocument]:
        results = self._get(
            "/api/documents/", query=query, page_size=limit, ordering="-created"
        ).json()["results"]
        return [
            PaperlessDocument(
                r["id"], r.get("title") or "", r.get("created"), r.get("correspondent")
            )
            for r in results
        ]
