"""Cancellation letter and status "gekündigt, Bestätigung offen" (SPEC.md, Stufe 2).

- GET  …/cancellation          draft: addresses, date, default text
- POST …/cancellation/pdf      the letter as PDF (no side effects)
- POST …/cancellation          record the cancellation: status, follow-up deadline,
                               optionally a copy in Paperless and saved addresses
- POST …/cancellation/confirm  confirmation received; closes the follow-up

Sending stays manual (letter, email, provider portal); SPEC stage 4 adds dispatch.
"""

import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api.contracts import Context, ContractOut, contract_out, object_ids_of
from app.api.deps import CurrentUser, DbSession
from app.api.planning import _editable_contract
from app.domain.cancellation import LetterError, build_letter, default_paragraphs
from app.integrations.paperless import PaperlessClient, PaperlessError
from app.models import Contract, Deadline, Document, Household, Provider, Role, User
from app.models.contracts import (
    ContractStatus,
    DeadlineKind,
    DeadlineStatus,
    DocumentRole,
    SyncKind,
)
from app.services import contracts as svc
from app.services import sync
from app.services.letters import render_letter

router = APIRouter(prefix="/api/contracts", tags=["cancellation"])

FOLLOW_UP_DAYS = 14
CONFIRMATION_RULE = "Kündigungsbestätigung prüfen"


def get_paperless_optional() -> PaperlessClient | None:
    return sync.clients_from_settings().paperless


OptionalPaperless = Annotated[PaperlessClient | None, Depends(get_paperless_optional)]


class LetterIn(BaseModel):
    sender_name: str = Field(default="", max_length=200)
    sender_address: str = Field(default="", max_length=500)
    recipient_name: str = Field(default="", max_length=200)
    recipient_address: str = Field(default="", max_length=500)
    cancel_to: date | None = None
    paragraphs: list[str] | None = Field(default=None, max_length=20)


class LetterDraft(LetterIn):
    paragraphs: list[str]
    filename: str
    paperless: bool


class RecordIn(LetterIn):
    mark_cancelled: bool = True
    store_in_paperless: bool = True
    save_sender_address: bool = False
    save_recipient_address: bool = False


class ConfirmIn(BaseModel):
    confirmed_on: date | None = None


def _provider(db: DbSession, contract: Contract) -> Provider | None:
    return db.get(Provider, contract.provider_id) if contract.provider_id else None


def _filename(contract: Contract, today: date) -> str:
    safe = "".join(c if c.isalnum() else "-" for c in contract.title).strip("-")[:60]
    return f"Kuendigung-{safe or 'Vertrag'}-{today:%Y-%m-%d}.pdf"


def _letter(contract: Contract, data: LetterIn, today: date):
    try:
        return build_letter(
            sender_name=data.sender_name,
            sender_address=data.sender_address,
            recipient_name=data.recipient_name,
            recipient_address=data.recipient_address,
            contract_title=contract.title,
            contract_number=contract.contract_number,
            customer_number=contract.customer_number,
            cancel_to=data.cancel_to,
            today=today,
            mandate_reference=contract.mandate_reference,
            paragraphs=data.paragraphs,
        )
    except LetterError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Angaben für das Schreiben fehlen", "fields": exc.errors},
        ) from exc


@router.get("/{contract_id}/cancellation", response_model=LetterDraft)
def draft(contract_id: uuid.UUID, user: CurrentUser, db: DbSession, paperless: OptionalPaperless):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    household = db.get(Household, user.household_id)
    provider = _provider(db, contract)
    ctype = ctx.types.get(contract.contract_type_id)
    deadline = svc.derive(contract, ctype, ctx.rules, ctx.today).deadline
    cancel_to = contract.cancelled_to or (
        deadline.term_end if deadline.term_end and deadline.term_end >= ctx.today else None
    )
    return LetterDraft(
        sender_name=ctx.persons.get(contract.holder_person_id) or user.name,
        sender_address=household.sender_address or "",
        recipient_name=provider.name if provider else "",
        recipient_address=(provider.cancellation_address or provider.address or "")
        if provider
        else "",
        cancel_to=cancel_to,
        paragraphs=default_paragraphs(cancel_to, contract.mandate_reference),
        filename=_filename(contract, ctx.today),
        paperless=paperless is not None,
    )


@router.post("/{contract_id}/cancellation/pdf")
def pdf(contract_id: uuid.UUID, data: LetterIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    content = render_letter(_letter(contract, data, ctx.today))
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{_filename(contract, ctx.today)}"'},
    )


def _open_confirmation(contract: Contract) -> Deadline | None:
    return next(
        (
            d
            for d in contract.deadlines
            if d.kind == DeadlineKind.FOLLOW_UP
            and d.status == DeadlineStatus.OPEN
            and d.rule == CONFIRMATION_RULE
        ),
        None,
    )


@router.post("/{contract_id}/cancellation", response_model=ContractOut)
def record(
    contract_id: uuid.UUID,
    data: RecordIn,
    user: CurrentUser,
    db: DbSession,
    paperless: OptionalPaperless,
):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    letter = _letter(contract, data, ctx.today)
    before = svc.snapshot(contract)

    if data.save_sender_address:
        if user.role != Role.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Absender speichern nur Verwalter")
        db.get(Household, user.household_id).sender_address = data.sender_address.strip()
    if data.save_recipient_address:
        provider = _provider(db, contract)
        if provider is not None:
            provider.cancellation_address = data.recipient_address.strip()

    if data.mark_cancelled:
        contract.status = ContractStatus.CANCELLED
        if data.cancel_to:
            contract.cancelled_to = data.cancel_to
        contract.cancellation_sent_on = ctx.today
        contract.cancellation_confirmed_on = None
        if _open_confirmation(contract) is None:
            follow_up = Deadline(
                contract_id=contract.id,
                kind=DeadlineKind.FOLLOW_UP,
                due_date=ctx.today + timedelta(days=FOLLOW_UP_DAYS),
                rule=CONFIRMATION_RULE,
                is_calculated=False,
            )
            contract.deadlines.append(follow_up)
            db.flush()
            sync.deadline_changed(db, contract, follow_up)
        svc.sync_calculated_deadline(db, contract, ctx.today)

    if data.store_in_paperless and paperless is not None:
        title = f"{contract.title} – Kündigung {ctx.today:%d.%m.%Y}"
        try:
            task_id = paperless.upload(
                _filename(contract, ctx.today),
                render_letter(letter),
                "application/pdf",
                title=title[:128],
                tag="Vertrag",
                document_type="Kündigung",
            )
        except PaperlessError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Paperless: {exc}") from exc
        document = Document(
            household_id=contract.household_id,
            contract_id=contract.id,
            paperless_task_id=task_id,
            title=title,
            role=DocumentRole.CANCELLATION_LETTER,
            uploaded_by_id=user.id,
        )
        db.add(document)
        db.flush()
        sync.enqueue(db, user.household_id, SyncKind.PAPERLESS_TASK, str(document.id))

    svc.audit(
        db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
    )
    db.commit()
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])


def confirm_cancellation(db, user: User, contract: Contract, on: date) -> None:
    """Confirmation received: remember the date and close the follow-up deadline."""
    before = svc.snapshot(contract)
    contract.cancellation_confirmed_on = on
    follow_up = _open_confirmation(contract)
    if follow_up is not None:
        follow_up.status = DeadlineStatus.DONE
        sync.deadline_changed(db, contract, follow_up)
    svc.audit(
        db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
    )


@router.post("/{contract_id}/cancellation/confirm", response_model=ContractOut)
def confirm(contract_id: uuid.UUID, data: ConfirmIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    if contract.cancellation_sent_on is None and contract.status != ContractStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Der Vertrag ist nicht gekündigt")
    confirm_cancellation(db, user, contract, data.confirmed_on or ctx.today)
    db.commit()
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])
