"""Contract documents in Paperless: upload, link existing ones, thumbnails, search.

Uploads are the one place where the API accepts multipart form data instead of
JSON. Cross-site form posts still carry no session cookie (SameSite=Lax), and
the endpoint additionally requires the X-Requested-With header.
"""

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy import select

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.config import get_settings
from app.integrations.paperless import PaperlessClient, PaperlessError
from app.models import Contract, Document, Role, SyncJob, User
from app.models.contracts import DocumentRole, SyncKind
from app.services import contracts as svc
from app.services import sync
from app.services.access import can_edit, can_view

router = APIRouter(prefix="/api", tags=["documents"])

MAX_UPLOAD_BYTES = 30 * 1024 * 1024
ALLOWED_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/heic", "image/webp"}

# Paperless metadata for uploads by document role.
PAPERLESS_TYPE = {
    DocumentRole.CONTRACT: "Vertrag",
    DocumentRole.POLICY: "Versicherung",
    DocumentRole.INVOICE: "Rechnung",
    DocumentRole.PREMIUM_ADJUSTMENT: "Vertrag",
    DocumentRole.CANCELLATION_CONFIRMATION: "Kündigung",
    DocumentRole.CANCELLATION_LETTER: "Kündigung",
}


def get_paperless() -> PaperlessClient:
    client = sync.clients_from_settings().paperless
    if client is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Paperless ist nicht angebunden")
    return client


Paperless = Annotated[PaperlessClient, Depends(get_paperless)]


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str | None
    role: DocumentRole
    paperless_id: int | None
    pending: bool
    paperless_url: str | None
    error: str | None


class LinkIn(BaseModel):
    paperless_id: int
    role: DocumentRole = DocumentRole.CONTRACT


class SearchHit(BaseModel):
    paperless_id: int
    title: str
    created: str | None
    linked: bool


def _contract(db: DbSession, user: User, contract_id: uuid.UUID, edit: bool = False) -> Contract:
    ctx = Context(db, user)
    contract = db.get(Contract, contract_id)
    if contract is None or not can_view(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
    if edit and not can_edit(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    return contract


def document_access(
    db: DbSession, user: User, document_id: uuid.UUID, edit: bool = False
) -> tuple[Document, Contract | None]:
    """Document with its contract; intake documents (no contract yet) are visible to
    everyone in the household who may create contracts."""
    document = db.get(Document, document_id)
    if document is None or document.household_id != user.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dokument nicht gefunden")
    if document.contract_id is not None:
        return document, _contract(db, user, document.contract_id, edit=edit)
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dokument nicht gefunden")
    return document, None


def _out(db: DbSession, document: Document) -> DocumentOut:
    public = get_settings().paperless_public_url
    error = None
    if document.paperless_id is None:
        job = db.scalar(
            select(SyncJob).where(
                SyncJob.kind == SyncKind.PAPERLESS_TASK, SyncJob.ref == str(document.id)
            )
        )
        if job and job.attempts > 0:
            error = job.last_error
    return DocumentOut(
        id=document.id,
        title=document.title,
        role=document.role,
        paperless_id=document.paperless_id,
        pending=document.paperless_id is None,
        paperless_url=f"{public.rstrip('/')}/documents/{document.paperless_id}/details"
        if public and document.paperless_id
        else None,
        error=error,
    )


def _confirmation_received(db, user: User, contract: Contract, role: DocumentRole) -> None:
    """A confirmation document closes "gekündigt, Bestätigung offen"."""
    from app.api.cancellation import confirm_cancellation

    if (
        role == DocumentRole.CANCELLATION_CONFIRMATION
        and contract.cancellation_sent_on is not None
        and contract.cancellation_confirmed_on is None
    ):
        confirm_cancellation(db, user, contract, Context(db, user).today)


def _audit(db, user: User, contract: Contract, before: str | None, after: str | None) -> None:
    svc.audit(
        db,
        user.household_id,
        user.id,
        "contract",
        contract.id,
        {"document": before},
        {"document": after},
    )


@router.get("/contracts/{contract_id}/documents", response_model=list[DocumentOut])
def list_documents(contract_id: uuid.UUID, user: CurrentUser, db: DbSession):
    contract = _contract(db, user, contract_id)
    documents = db.scalars(
        select(Document).where(Document.contract_id == contract.id).order_by(Document.created_at)
    )
    return [_out(db, d) for d in documents]


@router.post(
    "/contracts/{contract_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    contract_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    paperless: Paperless,
    file: Annotated[UploadFile, File()],
    role: Annotated[DocumentRole, Form()] = DocumentRole.CONTRACT,
    x_requested_with: Annotated[str | None, Header()] = None,
):
    if x_requested_with != "kontor":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload nur aus Kontor")
    contract = _contract(db, user, contract_id, edit=True)
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nur PDF oder Fotos (JPG, PNG, HEIC)")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Datei ist größer als 30 MB")
    title = f"{contract.title} – {file.filename}"
    try:
        task_id = paperless.upload(
            file.filename or "dokument",
            content,
            file.content_type,
            title=title[:128],
            tag="Vertrag",
            document_type=PAPERLESS_TYPE[role],
        )
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc
    document = Document(
        household_id=contract.household_id,
        contract_id=contract.id,
        paperless_task_id=task_id,
        title=title,
        role=role,
        uploaded_by_id=user.id,
    )
    db.add(document)
    db.flush()
    sync.enqueue(db, user.household_id, SyncKind.PAPERLESS_TASK, str(document.id))
    _audit(db, user, contract, None, document.title)
    _confirmation_received(db, user, contract, role)
    db.commit()
    return _out(db, document)


@router.post(
    "/contracts/{contract_id}/documents/link",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def link_document(
    contract_id: uuid.UUID, data: LinkIn, user: CurrentUser, db: DbSession, paperless: Paperless
):
    contract = _contract(db, user, contract_id, edit=True)
    try:
        found = paperless.document(data.paperless_id)
    except PaperlessError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Dokument in Paperless nicht gefunden"
        ) from exc
    document = Document(
        household_id=contract.household_id,
        contract_id=contract.id,
        paperless_id=found.id,
        title=found.title,
        role=data.role,
        uploaded_by_id=user.id,
    )
    db.add(document)
    _audit(db, user, contract, None, found.title)
    _confirmation_received(db, user, contract, data.role)
    db.commit()
    return _out(db, document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession):
    """Remove the link only; the document stays in Paperless."""
    document = db.get(Document, document_id)
    if document is None or document.contract_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dokument nicht gefunden")
    contract = _contract(db, user, document.contract_id, edit=True)
    _audit(db, user, contract, document.title, None)
    db.delete(document)
    db.commit()


@router.get("/documents/{document_id}/thumb")
def thumbnail(document_id: uuid.UUID, user: CurrentUser, db: DbSession, paperless: Paperless):
    document, _ = document_access(db, user, document_id)
    if document.paperless_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Vorschau")
    try:
        content, media_type = paperless.thumbnail(document.paperless_id)
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Vorschau nicht verfügbar") from exc
    return Response(
        content, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"}
    )


class TextOut(BaseModel):
    text: str


@router.get("/documents/{document_id}/text", response_model=TextOut)
def document_text(document_id: uuid.UUID, user: CurrentUser, db: DbSession, paperless: Paperless):
    """Recognised text, so the review can show where a value was found."""
    document, _ = document_access(db, user, document_id)
    if document.paperless_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Text")
    try:
        return TextOut(text=paperless.content(document.paperless_id))
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc


@router.get("/paperless/search", response_model=list[SearchHit])
def search(q: str, user: CurrentUser, db: DbSession, paperless: Paperless):
    if len(q.strip()) < 2:
        return []
    try:
        hits = paperless.search(q.strip())
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc
    linked = set(
        db.scalars(select(Document.paperless_id).where(Document.household_id == user.household_id))
    )
    return [
        SearchHit(paperless_id=h.id, title=h.title, created=h.created, linked=h.id in linked)
        for h in hits
    ]
