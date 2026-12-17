"""Intake: new contracts from documents (SPEC.md "Erfassen in einer Minute").

A document enters the intake by upload, by picking it from Paperless, or by the
Paperless tag `vertrag-neu`. It is read like a linked document (see
extractions.py); without a contract the model also suggests the contract type.
`create` builds the contract from the fields the user confirmed and attaches
the document.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, File, Header, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.contracts import Context, ContractIn, insert_contract
from app.api.deps import CurrentUser, DbSession
from app.api.documents import (
    ALLOWED_TYPES,
    MAX_UPLOAD_BYTES,
    Paperless,
    document_access,
)
from app.api.scans import discard_photos
from app.domain import extraction as ex
from app.integrations.paperless import PaperlessError
from app.models import ContractType, Document, Extraction, PricePeriod, Role, User
from app.models.contracts import DocumentRole, ExtractionStatus, PriceKind, SyncKind
from app.services import contracts as svc
from app.services import extraction as service
from app.services import sync

router = APIRouter(prefix="/api/intake", tags=["intake"])

INTAKE_TAG = "vertrag-neu"
_TERM_FIELDS = ("min_term_months", "renewal_months", "notice_amount", "notice_unit", "notice_basis")


class IntakeDocument(BaseModel):
    id: uuid.UUID
    title: str | None
    paperless_id: int | None
    pending: bool
    created_at: datetime
    extraction_status: ExtractionStatus | None


class TaggedDocument(BaseModel):
    paperless_id: int
    title: str
    created: str | None


class IntakeOut(BaseModel):
    documents: list[IntakeDocument]
    tagged: list[TaggedDocument]
    tag: str = INTAKE_TAG
    tag_error: str | None = None


class LinkIn(BaseModel):
    paperless_id: int


class CreateIn(BaseModel):
    extraction_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    contract_type_id: uuid.UUID | None = None
    holder_person_id: uuid.UUID | None = None
    keys: list[str] = Field(default_factory=list, max_length=60)
    price_valid_from: date | None = None


class CreateOut(BaseModel):
    contract_id: uuid.UUID


def _may_create(user: User) -> None:
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")


def _intake_documents(db: DbSession, user: User) -> list[Document]:
    return list(
        db.scalars(
            select(Document)
            .where(Document.household_id == user.household_id, Document.contract_id.is_(None))
            .order_by(Document.created_at.desc())
        )
    )


def _refresh_pending(db: DbSession, documents: list[Document], paperless) -> None:
    """Ask Paperless right away instead of waiting for the background worker."""
    for document in documents:
        if document.paperless_id is None and document.paperless_task_id:
            try:
                found = paperless.task_document(document.paperless_task_id)
                if found is not None:
                    document.paperless_id = found
                    document.title = paperless.document(found).title
            except PaperlessError:
                pass  # the worker retries and reports the error


@router.get("", response_model=IntakeOut)
def intake(user: CurrentUser, db: DbSession, paperless: Paperless):
    _may_create(user)
    documents = _intake_documents(db, user)
    _refresh_pending(db, documents, paperless)
    db.commit()
    latest: dict[uuid.UUID, ExtractionStatus] = {}
    for doc_id, state in db.execute(
        select(Extraction.document_id, Extraction.status)
        .where(Extraction.document_id.in_([d.id for d in documents]))
        .order_by(Extraction.created_at)
    ):
        latest[doc_id] = state
    known = set(
        db.scalars(select(Document.paperless_id).where(Document.household_id == user.household_id))
    )
    tagged, tag_error = [], None
    try:
        tagged = [
            TaggedDocument(paperless_id=d.id, title=d.title, created=d.created)
            for d in paperless.tagged(INTAKE_TAG)
            if d.id not in known
        ]
    except PaperlessError as exc:
        tag_error = str(exc)
    return IntakeOut(
        documents=[
            IntakeDocument(
                id=d.id,
                title=d.title,
                paperless_id=d.paperless_id,
                pending=d.paperless_id is None,
                created_at=d.created_at,
                extraction_status=latest.get(d.id),
            )
            for d in documents
        ],
        tagged=tagged,
        tag_error=tag_error,
    )


@router.post("/upload", response_model=IntakeDocument, status_code=status.HTTP_201_CREATED)
async def upload(
    user: CurrentUser,
    db: DbSession,
    paperless: Paperless,
    file: Annotated[UploadFile, File()],
    x_requested_with: Annotated[str | None, Header()] = None,
):
    _may_create(user)
    if x_requested_with != "kontor":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload nur aus Kontor")
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nur PDF oder Fotos (JPG, PNG, HEIC)")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Datei ist größer als 30 MB")
    title = (file.filename or "Vertrag").rsplit(".", 1)[0][:128]
    try:
        task_id = paperless.upload(
            file.filename or "dokument",
            content,
            file.content_type,
            title=title,
            tag="Vertrag",
            document_type="Vertrag",
        )
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc
    document = Document(
        household_id=user.household_id,
        paperless_task_id=task_id,
        title=title,
        role=DocumentRole.CONTRACT,
        uploaded_by_id=user.id,
    )
    db.add(document)
    db.flush()
    sync.enqueue(db, user.household_id, SyncKind.PAPERLESS_TASK, str(document.id))
    db.commit()
    return IntakeDocument(
        id=document.id,
        title=document.title,
        paperless_id=None,
        pending=True,
        created_at=document.created_at,
        extraction_status=None,
    )


@router.post("/link", response_model=IntakeDocument, status_code=status.HTTP_201_CREATED)
def link(data: LinkIn, user: CurrentUser, db: DbSession, paperless: Paperless):
    _may_create(user)
    existing = db.scalar(
        select(Document).where(
            Document.household_id == user.household_id, Document.paperless_id == data.paperless_id
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dokument ist schon in Kontor")
    try:
        found = paperless.document(data.paperless_id)
    except PaperlessError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Dokument in Paperless nicht gefunden"
        ) from exc
    document = Document(
        household_id=user.household_id,
        paperless_id=found.id,
        title=found.title,
        role=DocumentRole.CONTRACT,
        uploaded_by_id=user.id,
    )
    db.add(document)
    db.commit()
    return IntakeDocument(
        id=document.id,
        title=document.title,
        paperless_id=document.paperless_id,
        pending=False,
        created_at=document.created_at,
        extraction_status=None,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(document_id: uuid.UUID, user: CurrentUser, db: DbSession):
    """Take a document out of the intake; it stays in Paperless."""
    _may_create(user)
    document, contract = document_access(db, user, document_id)
    if contract is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dokument gehört schon zu einem Vertrag")
    db.delete(document)
    db.commit()


@router.post("/{document_id}/contract", response_model=CreateOut, status_code=201)
def create_contract(document_id: uuid.UUID, data: CreateIn, user: CurrentUser, db: DbSession):
    _may_create(user)
    document, contract = document_access(db, user, document_id, edit=True)
    if contract is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dokument gehört schon zu einem Vertrag")
    extraction = db.get(Extraction, data.extraction_id)
    if extraction is None or extraction.document_id != document.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Auslesung nicht gefunden")
    if extraction.status != ExtractionStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Auslesung ist nicht abgeschlossen")

    ctx = Context(db, user)
    by_key = {d.key: d for d in service.diffs(db, extraction, None, ctx.today)}
    unknown = [k for k in data.keys if k not in by_key or k == ex.TYPE_KEY]
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unbekannte Felder: {', '.join(unknown)}"
        )
    chosen = {
        k: by_key[k].suggestion.value for k in data.keys if by_key[k].suggestion.value is not None
    }
    ctype = db.get(ContractType, data.contract_type_id) if data.contract_type_id else None
    if data.contract_type_id and (ctype is None or ctype.household_id != user.household_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vertragsart nicht gefunden")

    values: dict[str, object] = {
        k: service.column_value(k, v) for k, v in chosen.items() if k in service.COLUMNS
    }
    custom = service.custom_values(
        {
            k.removeprefix(ex.CUSTOM_PREFIX): v
            for k, v in chosen.items()
            if k.startswith(ex.CUSTOM_PREFIX)
        },
        ctype,
    )
    if ctype is None:
        custom = {}  # type-specific fields only exist with a type
    if "provider_name" in chosen:
        provider = service.provider_by_name(db, user.household_id, str(chosen["provider_name"]))
        values["provider_id"] = provider.id
        service.update_provider(
            db,
            user,
            provider,
            {
                k.removeprefix(ex.PROVIDER_PREFIX): v
                for k, v in chosen.items()
                if k.startswith(ex.PROVIDER_PREFIX)
            },
            only_empty=True,
        )
    terms = {
        k: v
        for k, v in (ctype.default_terms if ctype else {}).items()
        if k in _TERM_FIELDS and k not in values and v is not None
    }
    notice = ("notice_amount", "notice_unit")
    if sum(k in values for k in notice) == 1:
        # The deadline engine needs both; take the missing half from the type if it has one,
        # otherwise drop the lonely half (e.g. "Monate" without a number).
        for k in notice:
            if k not in values and k in terms:
                values[k] = terms.pop(k)
        if sum(k in values for k in notice) == 1:
            for k in notice:
                values.pop(k, None)
                if k in chosen:
                    del chosen[k]

    ctx = Context(db, user)  # reload: a new provider may have been added above
    contract = insert_contract(
        db,
        user,
        ContractIn(
            title=data.title,
            contract_type_id=data.contract_type_id,
            holder_person_id=data.holder_person_id,
            custom_fields=custom,
            **values,
            **terms,
        ),
        ctx,
        source="manual",
    )
    sources = dict(contract.field_sources or {})
    for key in chosen:
        if not key.startswith(ex.PROVIDER_PREFIX):  # provider data lives on the provider
            sources[key] = service.SOURCE
    sources.update({k: "type_default" for k in terms})
    contract.field_sources = sources

    if "price_amount" in chosen:
        interval = chosen.get("payment_frequency_months") or 1
        contract.prices.append(
            PricePeriod(
                valid_from=data.price_valid_from or values.get("start_date") or ctx.today,
                amount=chosen["price_amount"],
                interval_months=int(float(str(interval))),
                kind=PriceKind.PREMIUM,
            )
        )
    document.contract_id = contract.id
    discard_photos(db, document.id)
    extraction.accepted_by_id = user.id
    extraction.accepted_at = datetime.now(UTC)
    svc.sync_calculated_deadline(db, contract, ctx.today)
    db.commit()
    return CreateOut(contract_id=contract.id)
