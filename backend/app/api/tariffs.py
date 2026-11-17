"""Tariff comparison on a contract (8.24): preview what is sent, start, latest result."""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.contracts import Context, _load
from app.api.deps import AdminUser, CurrentUser, DbSession
from app.api.extractions import get_session_factory
from app.integrations.hermes import HermesClient
from app.models import TariffSearch
from app.models.contracts import ExtractionStatus
from app.services import tariffs as service

router = APIRouter(prefix="/api/contracts", tags=["tariffs"])

# One Hermes run takes about five minutes; a run older than this is dead.
STALE_AFTER = timedelta(minutes=20)


def get_hermes() -> HermesClient | None:
    return service.client_from_settings()


Hermes = Annotated[HermesClient | None, Depends(get_hermes)]
SessionFactory = Annotated[
    Callable[[], AbstractContextManager[Session]], Depends(get_session_factory)
]


class SearchOut(BaseModel):
    id: uuid.UUID
    status: ExtractionStatus
    error: str | None
    query: dict
    offers: list[dict]
    current_yearly: Decimal | None
    created_at: datetime
    finished_at: datetime | None


class TariffsOut(BaseModel):
    available: bool  # Hermes configured
    can_start: bool  # admins only: each run costs Claude tokens
    postcode: str | None  # suggestion from the household's sender address
    preview: dict  # exactly what would be sent
    latest: SearchOut | None


class StartIn(BaseModel):
    postcode: str | None = Field(default=None, pattern=r"^\d{5}$")
    # Yearly consumption from the last bill, when Kontor has no meter readings.
    yearly_kwh: int | None = Field(default=None, ge=100, le=200_000)


def _out(search: TariffSearch | None) -> SearchOut | None:
    if search is None:
        return None
    return SearchOut(
        id=search.id,
        status=search.status,
        error=search.error,
        query=search.query or {},
        offers=search.offers or [],
        current_yearly=search.current_yearly,
        created_at=search.created_at,
        finished_at=search.finished_at,
    )


def _latest(db: Session, contract_id: uuid.UUID) -> TariffSearch | None:
    return db.scalar(
        select(TariffSearch)
        .where(TariffSearch.contract_id == contract_id)
        .order_by(TariffSearch.created_at.desc())
        .limit(1)
    )


@router.get("/{contract_id}/tariffs", response_model=TariffsOut)
def tariffs(contract_id: uuid.UUID, user: CurrentUser, db: DbSession, hermes: Hermes):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    postcode = service.default_postcode(db, user.household_id)
    query = service.query_for(db, contract, postcode, date.today())
    return TariffsOut(
        available=hermes is not None,
        can_start=user.role == "admin",
        postcode=postcode,
        preview=query.sent(),
        latest=_out(_latest(db, contract.id)),
    )


def _run(factory, search_id: uuid.UUID, hermes: HermesClient) -> None:
    with factory() as db:
        service.run(db, search_id, hermes)


@router.post(
    "/{contract_id}/tariffs", response_model=SearchOut, status_code=status.HTTP_202_ACCEPTED
)
def start_search(
    contract_id: uuid.UUID,
    data: StartIn,
    user: AdminUser,
    db: DbSession,
    hermes: Hermes,
    factory: SessionFactory,
    background: BackgroundTasks,
):
    if hermes is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Hermes ist nicht angebunden")
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    running = _latest(db, contract.id)
    if running is not None and running.status == ExtractionStatus.RUNNING:
        if datetime.now(UTC) - running.created_at < STALE_AFTER:
            return _out(running)
        running.status = ExtractionStatus.FAILED
        running.error = "Abgebrochen (Server wurde neu gestartet)"
    query = service.query_for(db, contract, data.postcode, date.today())
    if data.yearly_kwh:
        query = replace(query, yearly_kwh=Decimal(data.yearly_kwh))
    search = service.start(db, user.id, contract, query, date.today())
    db.commit()
    background.add_task(_run, factory, search.id, hermes)
    return _out(search)
