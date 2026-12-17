"""Scanning paper documents with the phone camera.

A scan collects photos page by page. Every photo is cropped on upload when the
detection is sure enough (app/domain/scan.py); otherwise the page waits for
the user to place the four corners or to keep the whole photo. Finishing
builds one PDF, hands it to Paperless (which does the text recognition) and
links the new document to the contract, or puts it into the intake. From
there the usual reading with the language model takes over.

The photos stay in the database until the contract is confirmed: a contract
is created from the intake document, or a reading of the document is applied
(see `discard_photos`). Discarding the scan removes them at once.

Photo uploads are multipart like document uploads (see documents.py) and need
the X-Requested-With header.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Header, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, undefer

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.api.documents import (
    PAPERLESS_TYPE,
    Paperless,
    _audit,
    _confirmation_received,
    _contract,
)
from app.domain import scan as domain
from app.integrations.paperless import PaperlessError
from app.models import Contract, Document, Role, ScanBatch, ScanPage, User
from app.models.contracts import DocumentRole, SyncKind
from app.services import scan as images
from app.services import sync

router = APIRouter(prefix="/api/scans", tags=["scans"])

MAX_PHOTO_BYTES = 30 * 1024 * 1024
MAX_PAGES = 40
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp")

Point = Annotated[list[float], Field(min_length=2, max_length=2)]


class ScanIn(BaseModel):
    contract_id: uuid.UUID | None = None
    role: DocumentRole = DocumentRole.CONTRACT


class PageOut(BaseModel):
    id: uuid.UUID
    position: int
    confidence: Decimal
    # Corners found by the detection (best guess even when unsure).
    detected_corners: list[list[float]]
    # Applied crop; empty = whole photo.
    corners: list[list[float]] | None
    auto: bool  # cropped by the detection without help
    needs_review: bool  # detection unsure and the user has not decided yet
    enhanced: bool
    version: str  # changes with every new result (cache key for the images)


class ScanOut(BaseModel):
    id: uuid.UUID
    contract_id: uuid.UUID | None
    role: DocumentRole
    document_id: uuid.UUID | None
    threshold: float = domain.AUTO_THRESHOLD
    pages: list[PageOut]


class PageIn(BaseModel):
    # Four points (0..1); null keeps the whole photo.
    corners: list[Point] | None = Field(default=None, min_length=4, max_length=4)
    whole: bool = False
    enhanced: bool | None = None


class OrderIn(BaseModel):
    page_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_PAGES)


class FinishIn(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class FinishOut(BaseModel):
    document_id: uuid.UUID


def _may_scan(db: Session, user: User, contract_id: uuid.UUID | None) -> Contract | None:
    if contract_id is not None:
        return _contract(db, user, contract_id, edit=True)
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    return None


def _batch(db: Session, user: User, scan_id: uuid.UUID) -> ScanBatch:
    batch = db.get(ScanBatch, scan_id)
    if batch is None or batch.household_id != user.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan nicht gefunden")
    try:
        _may_scan(db, user, batch.contract_id)
    except HTTPException as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan nicht gefunden") from exc
    return batch


def _open_batch(db: Session, user: User, scan_id: uuid.UUID) -> ScanBatch:
    batch = _batch(db, user, scan_id)
    if batch.document_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Scan ist schon abgeschlossen")
    return batch


def _page(db: Session, user: User, page_id: uuid.UUID) -> ScanPage:
    page = db.get(ScanPage, page_id)
    if page is None or page.household_id != user.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Seite nicht gefunden")
    _batch(db, user, page.batch_id)
    return page


def _page_out(page: ScanPage) -> PageOut:
    return PageOut(
        id=page.id,
        position=page.position,
        confidence=page.confidence,
        detected_corners=page.detected_corners,
        corners=page.corners,
        auto=page.corners is not None and not page.manual,
        needs_review=page.corners is None and not page.manual,
        enhanced=page.enhanced,
        version=f"{page.updated_at.timestamp():.3f}" if page.updated_at else "0",
    )


def _out(batch: ScanBatch) -> ScanOut:
    return ScanOut(
        id=batch.id,
        contract_id=batch.contract_id,
        role=batch.role,
        document_id=batch.document_id,
        pages=[_page_out(p) for p in batch.pages],
    )


def _renumber(batch: ScanBatch) -> None:
    for i, page in enumerate(sorted(batch.pages, key=lambda p: p.position)):
        page.position = i


@router.post("", response_model=ScanOut, status_code=status.HTTP_201_CREATED)
def create_scan(data: ScanIn, user: CurrentUser, db: DbSession):
    contract = _may_scan(db, user, data.contract_id)
    batch = ScanBatch(
        household_id=user.household_id,
        contract_id=contract.id if contract else None,
        role=data.role if contract else DocumentRole.CONTRACT,
        created_by_id=user.id,
    )
    db.add(batch)
    db.commit()
    return _out(batch)


@router.get("/open", response_model=ScanOut | None)
def open_scan(user: CurrentUser, db: DbSession, contract_id: uuid.UUID | None = None):
    """The user's unfinished scan for the intake or a contract, to continue it."""
    _may_scan(db, user, contract_id)
    query = select(ScanBatch).where(
        ScanBatch.household_id == user.household_id,
        ScanBatch.created_by_id == user.id,
        ScanBatch.document_id.is_(None),
        ScanBatch.contract_id == contract_id
        if contract_id is not None
        else ScanBatch.contract_id.is_(None),
    )
    batch = db.scalar(query.order_by(ScanBatch.created_at.desc()).limit(1))
    return _out(batch) if batch else None


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return _out(_batch(db, user, scan_id))


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_scan(scan_id: uuid.UUID, user: CurrentUser, db: DbSession):
    """Delete the photos; a finished document stays in Paperless and Kontor."""
    db.delete(_batch(db, user, scan_id))
    db.commit()


@router.post("/{scan_id}/pages", response_model=PageOut, status_code=status.HTTP_201_CREATED)
def add_page(
    scan_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    x_requested_with: Annotated[str | None, Header()] = None,
):
    # A plain (sync) endpoint on purpose: FastAPI runs it in a worker thread, so the
    # image processing does not block other requests.
    if x_requested_with != "kontor":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload nur aus Kontor")
    batch = _open_batch(db, user, scan_id)
    if len(batch.pages) >= MAX_PAGES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Höchstens {MAX_PAGES} Seiten je Scan")
    content_type = (file.content_type or "").lower()
    name = (file.filename or "").lower()
    # Some browsers send HEIC photos without a type; the decoder decides.
    if not (content_type.startswith("image/") or name.endswith(IMAGE_SUFFIXES)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nur Fotos (JPG, PNG, HEIC)")
    content = file.file.read(MAX_PHOTO_BYTES + 1)
    if len(content) > MAX_PHOTO_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Foto ist größer als 30 MB")
    try:
        analysed = images.analyse(content)
    except images.ScanImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    detection = analysed.detection
    page = ScanPage(
        household_id=batch.household_id,
        batch_id=batch.id,
        position=len(batch.pages),
        filename=(file.filename or "")[:200] or None,
        content_type=content_type or "image/unknown",
        original=content,
        preview=analysed.preview,
        result=analysed.result,
        detected_corners=[list(p) for p in detection.corners],
        confidence=Decimal(str(detection.confidence)),
        corners=[list(p) for p in analysed.corners] if analysed.corners else None,
        manual=False,
        enhanced=True,
    )
    batch.pages.append(page)
    db.commit()
    return _page_out(page)


@router.put("/pages/{page_id}", response_model=PageOut)
def update_page(page_id: uuid.UUID, data: PageIn, user: CurrentUser, db: DbSession):
    """Set the corners by hand, keep the whole photo, or switch original / enhanced."""
    page = _page(db, user, page_id)
    _open_batch(db, user, page.batch_id)
    corners = page.corners
    if data.corners is not None:
        points = tuple((float(x), float(y)) for x, y in data.corners)
        if not domain.valid_corners(points):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Die Ecken ergeben kein Blatt"
            )
        ordered = domain.order_corners(points)
        corners = [[round(float(x), 4), round(float(y), 4)] for x, y in ordered]
        page.manual = True
    elif data.whole:
        corners = None
        page.manual = True
    enhanced = page.enhanced if data.enhanced is None else data.enhanced
    try:
        result = images.render(
            page.original, tuple(map(tuple, corners)) if corners else None, enhanced
        )
    except images.ScanImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    page.corners = corners
    page.enhanced = enhanced
    page.result = result
    db.commit()
    db.refresh(page)
    return _page_out(page)


@router.delete("/pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_page(page_id: uuid.UUID, user: CurrentUser, db: DbSession):
    page = _page(db, user, page_id)
    batch = _open_batch(db, user, page.batch_id)
    batch.pages.remove(page)
    _renumber(batch)
    db.commit()


@router.put("/{scan_id}/order", response_model=ScanOut)
def reorder(scan_id: uuid.UUID, data: OrderIn, user: CurrentUser, db: DbSession):
    batch = _open_batch(db, user, scan_id)
    pages = {p.id: p for p in batch.pages}
    if set(data.page_ids) != set(pages) or len(data.page_ids) != len(pages):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Seiten passen nicht zum Scan")
    for i, page_id in enumerate(data.page_ids):
        pages[page_id].position = i
    db.commit()
    db.expire(batch, ["pages"])
    return _out(batch)


Variant = Literal["preview", "result", "thumb", "original"]


@router.get("/pages/{page_id}/{variant}")
def page_image(page_id: uuid.UUID, variant: Variant, user: CurrentUser, db: DbSession):
    """Images only for signed-in members who may see the contract (no public links)."""
    page = _page(db, user, page_id)
    if variant == "original":
        content, media_type = page.original, page.content_type
    elif variant == "preview":
        content, media_type = page.preview, "image/jpeg"
    elif variant == "result":
        content, media_type = page.result, "image/jpeg"
    else:
        content, media_type = images.thumbnail(page.result), "image/jpeg"
    # The client adds the page version to the URL, so caching per URL is safe.
    return Response(
        content, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"}
    )


@router.post("/{scan_id}/finish", response_model=FinishOut)
def finish(
    scan_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    paperless: Paperless,
    data: FinishIn | None = None,
):
    """Build the PDF, hand it to Paperless and link the document."""
    data = data or FinishIn()
    batch = _open_batch(db, user, scan_id)
    pages = db.scalars(
        select(ScanPage)
        .where(ScanPage.batch_id == batch.id)
        .options(undefer(ScanPage.result))
        .order_by(ScanPage.position)
    ).all()
    if not pages:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Noch keine Seite fotografiert")
    unsure = [str(p.position + 1) for p in pages if p.corners is None and not p.manual]
    if unsure:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Bitte die Ecken prüfen: Seite {', '.join(unsure)}",
        )
    pdf = images.build_pdf([p.result for p in pages])
    contract = db.get(Contract, batch.contract_id) if batch.contract_id else None
    today = Context(db, user).today
    stamp = f"Scan vom {today:%d.%m.%Y}"
    title = (data.title or "").strip() or (f"{contract.title} – {stamp}" if contract else stamp)
    try:
        task_id = paperless.upload(
            f"scan-{date.today():%Y%m%d}.pdf",
            pdf,
            "application/pdf",
            title=title[:128],
            tag="Vertrag",
            document_type=PAPERLESS_TYPE[batch.role],
        )
    except PaperlessError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc
    document = Document(
        household_id=batch.household_id,
        contract_id=batch.contract_id,
        paperless_task_id=task_id,
        title=title,
        role=batch.role,
        uploaded_by_id=user.id,
    )
    db.add(document)
    db.flush()
    batch.document_id = document.id
    sync.enqueue(db, user.household_id, SyncKind.PAPERLESS_TASK, str(document.id))
    if contract is not None:
        _audit(db, user, contract, None, document.title)
        _confirmation_received(db, user, contract, batch.role)
    db.commit()
    return FinishOut(document_id=document.id)


def discard_photos(db: Session, document_id: uuid.UUID) -> None:
    """The contract is confirmed: the photos behind this document are no longer needed."""
    db.execute(delete(ScanBatch).where(ScanBatch.document_id == document_id))
