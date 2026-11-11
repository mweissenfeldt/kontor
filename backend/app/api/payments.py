"""Liquidity preview: which payments fall due in which month."""

import uuid
from datetime import date
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.domain import payments
from app.models import Contract
from app.models.contracts import ContractStatus
from app.services import contracts as svc
from app.services.access import can_view

router = APIRouter(prefix="/api", tags=["payments"])

_PAYING = (ContractStatus.ACTIVE, ContractStatus.CANCELLED)


class PaymentOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    due: date
    amount: Decimal
    every_months: int
    estimated: bool  # monthly payment without a due date: assumed on the 1st


class MonthOut(BaseModel):
    month: str  # YYYY-MM
    total: Decimal
    payments: list[PaymentOut]


class UnscheduledOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    every_months: int
    amount: Decimal  # one payment


class ForecastOut(BaseModel):
    start: date
    end: date
    months: list[MonthOut]
    total: Decimal
    unscheduled: list[UnscheduledOut]
    without_price: int


@router.get("/payments", response_model=ForecastOut)
def payment_forecast(user: CurrentUser, db: DbSession, months: int = Query(12, ge=1, le=36)):
    ctx = Context(db, user)
    start = ctx.today.replace(day=1)
    end = start + relativedelta(months=months) - relativedelta(days=1)
    contracts = db.scalars(
        select(Contract)
        .where(Contract.household_id == user.household_id, Contract.status.in_(_PAYING))
        .options(selectinload(Contract.prices))
        .order_by(Contract.title)
    ).all()

    buckets: dict[str, list[PaymentOut]] = {}
    unscheduled: list[UnscheduledOut] = []
    without_price = 0
    for contract in contracts:
        if not can_view(user, contract, ctx.person_ids):
            continue
        every = contract.payment_frequency_months or 1
        last = min(end, contract.cancelled_to) if contract.cancelled_to else end
        dates = payments.due_dates(every, contract.payment_due_date, start, last)
        if dates is None:
            amount = svc.period_cost(contract.prices, ctx.today, every)
            if amount is None:
                without_price += 1
            else:
                unscheduled.append(
                    UnscheduledOut(
                        contract_id=contract.id,
                        title=contract.title,
                        every_months=every,
                        amount=amount,
                    )
                )
            continue
        priced = False
        for due in dates:
            # Price valid on the due date (future price changes count), else today's.
            amount = svc.period_cost(contract.prices, max(due, ctx.today), every)
            if amount is None:
                continue
            priced = True
            buckets.setdefault(due.strftime("%Y-%m"), []).append(
                PaymentOut(
                    contract_id=contract.id,
                    title=contract.title,
                    due=due,
                    amount=amount,
                    every_months=every,
                    estimated=contract.payment_due_date is None,
                )
            )
        if dates and not priced:
            without_price += 1

    month_list = []
    cursor = start
    while cursor <= end:
        key = cursor.strftime("%Y-%m")
        items = sorted(buckets.get(key, []), key=lambda p: (-p.amount, p.title))
        month_list.append(
            MonthOut(month=key, total=sum((p.amount for p in items), Decimal(0)), payments=items)
        )
        cursor += relativedelta(months=1)
    return ForecastOut(
        start=start,
        end=end,
        months=month_list,
        total=sum((m.total for m in month_list), Decimal(0)),
        unscheduled=sorted(unscheduled, key=lambda u: -u.amount),
        without_price=without_price,
    )
