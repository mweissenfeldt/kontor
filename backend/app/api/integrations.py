"""Machine endpoints for n8n and the integration status for the app.

n8n authenticates with `Authorization: Bearer <KONTOR_SERVICE_TOKEN>` and
calls `/api/integrations/due` once a day to send mail or ntfy messages.
"""

import hmac
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.config import get_settings
from app.models import Contract, Deadline, Household, SyncJob
from app.models.contracts import ContractStatus, DeadlineStatus
from app.services import contracts as svc
from app.services import digest as digest_svc
from app.services import sync
from app.services.extraction import extractors_from_settings

router = APIRouter(prefix="/api/integrations", tags=["integrations"])

# SPEC.md: ask for a decision 60 days ahead for contracts above 200 € a year.
DECISION_QUESTION_DAYS = 60
DECISION_QUESTION_MIN_YEARLY = 200


def require_service_token(authorization: Annotated[str | None, Header()] = None) -> None:
    token = get_settings().service_token
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given, token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Ungültiges Service-Token")


ServiceAuth = Annotated[None, Depends(require_service_token)]


class DueItem(BaseModel):
    household: str
    kind: str  # reminder | decision_question
    contract_id: str
    contract_title: str
    due_date: date
    days_left: int
    text: str
    url: str


class DueOut(BaseModel):
    date: date
    items: list[DueItem]
    failed_sync_jobs: int


@router.get("/due", response_model=DueOut)
def due(_: ServiceAuth, db: DbSession, on: date | None = None):
    """What to notify about today: reminder stages and decision questions."""
    settings = get_settings()
    today = on or date.today()
    base = settings.origin.rstrip("/")
    stages = {settings.reminder_days_first, settings.reminder_days_second, 0}
    households = {h.id: h.name for h in db.scalars(select(Household))}
    items: list[DueItem] = []

    rows = db.execute(
        select(Deadline, Contract)
        .join(Contract, Deadline.contract_id == Contract.id)
        .where(Deadline.status == DeadlineStatus.OPEN, Deadline.due_date >= today)
    ).all()
    for deadline, contract in rows:
        days = (deadline.due_date - today).days
        if days in stages:
            label = sync.KIND_TEXT.get(deadline.kind, "Termin")
            items.append(
                DueItem(
                    household=households.get(contract.household_id, ""),
                    kind="reminder",
                    contract_id=str(contract.id),
                    contract_title=contract.title,
                    due_date=deadline.due_date,
                    days_left=days,
                    text=f"{label} {deadline.due_date:%d.%m.%Y}: {contract.title}"
                    + ("" if days == 0 else f" (noch {days} Tage)"),
                    url=f"{base}/vertraege/{contract.id}",
                )
            )

    question_day = today + timedelta(days=DECISION_QUESTION_DAYS)
    candidates = db.execute(
        select(Deadline, Contract)
        .join(Contract, Deadline.contract_id == Contract.id)
        .where(
            Deadline.status == DeadlineStatus.OPEN,
            Deadline.is_calculated.is_(True),
            Deadline.due_date == question_day,
            Contract.status == ContractStatus.ACTIVE,
        )
    ).all()
    for deadline, contract in candidates:
        monthly = svc.monthly_cost(contract.prices, today)
        if monthly is None or monthly * 12 < DECISION_QUESTION_MIN_YEARLY or contract.decisions:
            continue
        items.append(
            DueItem(
                household=households.get(contract.household_id, ""),
                kind="decision_question",
                contract_id=str(contract.id),
                contract_title=contract.title,
                due_date=deadline.due_date,
                days_left=DECISION_QUESTION_DAYS,
                text=f"{contract.title}: behalten oder kündigen? "
                f"Kündigen bis {deadline.due_date:%d.%m.%Y}, "
                f"Kosten rund {monthly * 12:.0f} € im Jahr.",
                url=f"{base}/vertraege/{contract.id}",
            )
        )

    failed = db.scalar(
        select(func.count())
        .select_from(SyncJob)
        .where(SyncJob.done_at.is_(None), SyncJob.attempts >= 3)
    )
    return DueOut(
        date=today, items=sorted(items, key=lambda i: i.days_left), failed_sync_jobs=failed
    )


class MailOut(BaseModel):
    email: str
    name: str
    subject: str
    text: str
    empty: bool


class MonthlyOut(BaseModel):
    date: date
    mails: list[MailOut]


@router.get("/monthly", response_model=MonthlyOut)
def monthly(_: ServiceAuth, db: DbSession, on: date | None = None):
    """Monthly overview mail, one per person, with what that person may see (n8n, 1st)."""
    today = on or date.today()
    base = get_settings().origin
    mails = []
    for user in digest_svc.recipients(db):
        digest = digest_svc.for_user(db, user, today, base)
        mails.append(
            MailOut(
                email=user.email,
                name=user.name,
                subject=digest.subject,
                text=digest.text,
                empty=digest.empty,
            )
        )
    return MonthlyOut(date=today, mails=mails)


class PreviewOut(BaseModel):
    subject: str
    text: str


@router.get("/monthly/preview", response_model=PreviewOut)
def monthly_preview(user: CurrentUser, db: DbSession):
    """The monthly mail as the signed-in person would get it today."""
    digest = digest_svc.for_user(db, user, date.today(), get_settings().origin)
    return PreviewOut(subject=digest.subject, text=digest.text)


@router.post("/run")
def run(_: ServiceAuth, db: DbSession):
    """Process due sync jobs now (n8n, or after a fix on a neighbouring service)."""
    sync.refresh_reminders(db)
    return sync.process(db, sync.clients_from_settings())


class JobOut(BaseModel):
    kind: str
    ref: str
    attempts: int
    last_error: str | None


class StatusOut(BaseModel):
    paperless: bool
    caldav: bool
    # Language models available for reading documents, in the order they are tried.
    models: list[str]
    paperless_public_url: str | None
    open_jobs: int
    failed_jobs: list[JobOut]


@router.get("/status", response_model=StatusOut)
def integration_status(user: CurrentUser, db: DbSession):
    settings = get_settings()
    open_jobs = db.scalar(
        select(func.count())
        .select_from(SyncJob)
        .where(SyncJob.household_id == user.household_id, SyncJob.done_at.is_(None))
    )
    failed = db.scalars(
        select(SyncJob)
        .where(
            SyncJob.household_id == user.household_id,
            SyncJob.done_at.is_(None),
            SyncJob.attempts >= 3,
        )
        .limit(20)
    )
    return StatusOut(
        paperless=settings.paperless_enabled,
        caldav=settings.caldav_enabled,
        models=[m.name for m in extractors_from_settings(settings)],
        paperless_public_url=settings.paperless_public_url,
        open_jobs=open_jobs,
        failed_jobs=[
            JobOut(kind=j.kind, ref=j.ref, attempts=j.attempts, last_error=j.last_error)
            for j in failed
        ],
    )
