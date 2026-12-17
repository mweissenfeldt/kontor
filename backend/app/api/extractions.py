"""Read a linked document with a language model and take over confirmed fields.

Reading takes from seconds (Claude API) to a few minutes (Ollama on the VPS), so
the start endpoint returns at once and the model runs as a background task. The
client polls the latest extraction of the document.
"""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.api.documents import Paperless, document_access
from app.api.scans import discard_photos
from app.config import get_settings
from app.db import SessionLocal
from app.integrations.llm import Extractor
from app.integrations.paperless import PaperlessClient
from app.models import Contract, Extraction
from app.models.contracts import ExtractionStatus
from app.services import extraction as service

router = APIRouter(prefix="/api", tags=["extractions"])

# Ollama on the VPS needs up to a few minutes; a run older than this is dead.
STALE_AFTER = timedelta(minutes=15)


def get_extractors() -> list[Extractor]:
    return service.extractors_from_settings()


def get_session_factory() -> Callable[[], AbstractContextManager[Session]]:
    return SessionLocal


Extractors = Annotated[list[Extractor], Depends(get_extractors)]
SessionFactory = Annotated[
    Callable[[], AbstractContextManager[Session]], Depends(get_session_factory)
]


class FieldOut(BaseModel):
    key: str
    label: str
    current: object | None
    value: object | None
    source_text: str | None
    confidence: float
    verified: bool
    note: str | None = None
    status: str


class ExtractionOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    status: ExtractionStatus
    error: str | None
    model: str
    confidence: Decimal | None
    created_at: datetime
    accepted_at: datetime | None
    fields: list[FieldOut]
    # Intake: household member whose name appears in the document.
    holder_name: str | None = None


class StartIn(BaseModel):
    # Intake only: read the fields of this type instead of letting the model choose.
    contract_type_id: uuid.UUID | None = None
    # False keeps the document text in the own network (no Claude API fallback).
    allow_cloud: bool = True


class ApplyIn(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=60)
    price_valid_from: date | None = None


class ApplyOut(BaseModel):
    changed: list[str]
    extraction: ExtractionOut


def _document(db: DbSession, user, document_id: uuid.UUID, edit: bool = False):
    return document_access(db, user, document_id, edit=edit)


def _out(db: Session, extraction: Extraction, contract: Contract | None) -> ExtractionOut:
    fields = []
    if extraction.status == ExtractionStatus.DONE:
        for d in service.diffs(db, extraction, contract, date.today()):
            fields.append(
                FieldOut(
                    key=d.key,
                    label=d.label,
                    current=d.current,
                    value=d.suggestion.value,
                    source_text=d.suggestion.source_text,
                    confidence=d.suggestion.confidence,
                    verified=d.suggestion.verified,
                    note=d.suggestion.note,
                    status=d.status.value,
                )
            )
    return ExtractionOut(
        id=extraction.id,
        document_id=extraction.document_id,
        status=extraction.status,
        error=extraction.error,
        model=extraction.model,
        confidence=extraction.confidence,
        created_at=extraction.created_at,
        accepted_at=extraction.accepted_at,
        fields=fields,
        holder_name=((extraction.suggested_fields or {}).get(service.HOLDER_KEY) or {}).get(
            "value"
        ),
    )


def _run(
    factory: Callable[[], AbstractContextManager[Session]],
    extraction_id: uuid.UUID,
    paperless: PaperlessClient,
    extractors: list[Extractor],
    contract_type_id: uuid.UUID | None = None,
) -> None:
    with factory() as db:
        service.run(
            db,
            extraction_id,
            paperless,
            extractors,
            get_settings().extraction_threshold,
            contract_type_id,
        )


@router.post(
    "/documents/{document_id}/extractions",
    response_model=ExtractionOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_extraction(
    document_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    paperless: Paperless,
    extractors: Extractors,
    factory: SessionFactory,
    background: BackgroundTasks,
    data: StartIn | None = None,
):
    data = data or StartIn()
    document, contract = _document(db, user, document_id, edit=True)
    if not data.allow_cloud:
        extractors = [e for e in extractors if not e.name.startswith("claude:")]
    if not extractors:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Kein Sprachmodell angebunden")
    if document.paperless_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Paperless verarbeitet das Dokument noch")
    running = db.scalar(
        select(Extraction).where(
            Extraction.document_id == document.id,
            Extraction.status == ExtractionStatus.RUNNING,
        )
    )
    if running is not None:
        # A restart of the backend ends background tasks; such runs never finish.
        if datetime.now(UTC) - running.created_at < STALE_AFTER:
            return _out(db, running, contract)
        running.status = ExtractionStatus.FAILED
        running.error = "Abgebrochen (Server wurde neu gestartet)"
    extraction = service.start(db, user, document)
    db.commit()
    background.add_task(_run, factory, extraction.id, paperless, extractors, data.contract_type_id)
    return _out(db, extraction, contract)


@router.get("/documents/{document_id}/extractions/latest", response_model=ExtractionOut | None)
def latest_extraction(document_id: uuid.UUID, user: CurrentUser, db: DbSession):
    document, contract = _document(db, user, document_id)
    extraction = db.scalar(
        select(Extraction)
        .where(Extraction.document_id == document.id)
        .order_by(Extraction.created_at.desc())
        .limit(1)
    )
    return _out(db, extraction, contract) if extraction else None


@router.post("/extractions/{extraction_id}/apply", response_model=ApplyOut)
def apply_extraction(extraction_id: uuid.UUID, data: ApplyIn, user: CurrentUser, db: DbSession):
    extraction = db.get(Extraction, extraction_id)
    if extraction is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Auslesung nicht gefunden")
    _, contract = _document(db, user, extraction.document_id, edit=True)
    if contract is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Dokument gehört noch zu keinem Vertrag; bitte Vertrag anlegen",
        )
    if extraction.status != ExtractionStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Auslesung ist nicht abgeschlossen")
    try:
        changed = service.apply(
            db,
            user,
            extraction,
            contract,
            data.keys,
            Context(db, user).today,
            data.price_valid_from,
        )
    except service.ApplyError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    discard_photos(db, extraction.document_id)
    db.commit()
    db.refresh(contract)
    return ApplyOut(changed=changed, extraction=_out(db, extraction, contract))
