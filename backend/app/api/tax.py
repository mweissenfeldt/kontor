"""Tax overview per year (SPEC.md, Stufe 3 "Steuer"): amounts per category and person.

Compiles, does not advise: what is deductible is decided by the user. Amounts come
from matched bank bookings where available, otherwise from prices and the payment
schedule (see app/domain/tax.py).
"""

import csv
import io
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Path, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import extract, select
from sqlalchemy.orm import selectinload

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.domain import payments, tax
from app.models import BankMatch, Contract, Document
from app.models.contracts import ContractStatus
from app.services import contracts as svc
from app.services.access import can_edit, can_view

router = APIRouter(prefix="/api/tax", tags=["tax"])

NO_PERSON = "Ohne Vertragsnehmer"
Year = Path(ge=2000, le=2100)


class RowOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    provider_name: str | None
    contract_number: str | None
    paid: Decimal
    share_percent: int
    deductible: Decimal
    from_bank: int
    calculated: int
    projected: int
    estimated_without_schedule: bool
    documents: int


class PersonOut(BaseModel):
    person: str
    total: Decimal
    rows: list[RowOut]


class CategoryOut(BaseModel):
    key: tax.TaxCategory
    label: str
    form: str
    hint: str
    total: Decimal
    persons: list[PersonOut]


class SuggestionOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    contract_type_name: str | None
    category: tax.TaxCategory
    label: str
    can_edit: bool


class TaxOut(BaseModel):
    year: int
    complete: bool  # year is over
    categories: list[CategoryOut]
    total: Decimal
    suggestions: list[SuggestionOut]
    category_labels: dict[str, str]


def _contracts(db: DbSession, user, ctx: Context) -> list[Contract]:
    rows = db.scalars(
        select(Contract)
        .where(Contract.household_id == user.household_id, Contract.status != ContractStatus.DRAFT)
        .options(selectinload(Contract.prices))
        .order_by(Contract.title)
    ).all()
    return [c for c in rows if can_view(user, c, ctx.person_ids)]


def _suggest(ctype, title: str) -> tax.TaxCategory | None:
    return tax.suggest_category(ctype.name if ctype else None, ctype.area if ctype else None, title)


def _person_order(item: tuple[str, list]) -> tuple[bool, str]:
    return (item[0] == NO_PERSON, item[0])


def _amount(contract: Contract, year: int, bookings: list[tax.Booking], today: date):
    every = contract.payment_frequency_months or 1
    first, last = date(year, 1, 1), date(year, 12, 31)
    end = contract.cancelled_to
    if contract.status == ContractStatus.ENDED and end is None:
        dues: list[date] | None = []  # end unknown: only what the bank shows
    else:
        dues = payments.due_dates(every, contract.payment_due_date, first, last)
    return tax.yearly_amount(
        year,
        dues,
        bookings,
        lambda due: svc.period_cost_backfilled(contract.prices, due, every),
        today=today,
        start=contract.start_date,
        end=end,
        yearly_cost=svc.period_cost_backfilled(contract.prices, date(year, 7, 1), 12),
    )


def _overview(db: DbSession, user, year: int) -> TaxOut:
    ctx = Context(db, user)
    contracts = _contracts(db, user, ctx)
    ids = [c.id for c in contracts]
    bookings: dict[uuid.UUID, list[tax.Booking]] = defaultdict(list)
    for match in db.scalars(
        select(BankMatch).where(
            BankMatch.contract_id.in_(ids), extract("year", BankMatch.booked_on) == year
        )
    ):
        bookings[match.contract_id].append(tax.Booking(match.booked_on, abs(match.amount)))
    doc_counts: dict[uuid.UUID, int] = defaultdict(int)
    for contract_id in db.scalars(
        select(Document.contract_id).where(Document.contract_id.in_(ids))
    ):
        doc_counts[contract_id] += 1

    grouped: dict[tax.TaxCategory, dict[str, list[RowOut]]] = defaultdict(lambda: defaultdict(list))
    suggestions = []
    for contract in contracts:
        ctype = ctx.types.get(contract.contract_type_id)
        if contract.tax_category is None:
            proposal = _suggest(ctype, contract.title)
            if proposal is not None and contract.status != ContractStatus.ENDED:
                suggestions.append(
                    SuggestionOut(
                        contract_id=contract.id,
                        title=contract.title,
                        contract_type_name=ctype.name if ctype else None,
                        category=proposal,
                        label=tax.CATEGORIES[proposal].label,
                        can_edit=can_edit(user, contract, ctx.person_ids),
                    )
                )
            continue
        result = _amount(contract, year, bookings[contract.id], ctx.today)
        if result.amount == 0 and result.from_bank == 0 and result.calculated == 0:
            continue
        share = contract.tax_share_percent
        person = ctx.persons.get(contract.holder_person_id) or NO_PERSON
        grouped[contract.tax_category][person].append(
            RowOut(
                contract_id=contract.id,
                title=contract.title,
                provider_name=ctx.providers.get(contract.provider_id),
                contract_number=contract.contract_number,
                paid=result.amount.quantize(Decimal("0.01")),
                share_percent=share,
                deductible=(result.amount * share / 100).quantize(Decimal("0.01")),
                from_bank=result.from_bank,
                calculated=result.calculated,
                projected=result.projected,
                estimated_without_schedule=result.estimated_without_schedule,
                documents=doc_counts[contract.id],
            )
        )

    categories = []
    for key in tax.TaxCategory:
        if key not in grouped:
            continue
        persons = [
            PersonOut(person=name, total=sum((r.deductible for r in rows), Decimal(0)), rows=rows)
            for name, rows in sorted(
                grouped[key].items(), key=lambda kv: (kv[0] == NO_PERSON, kv[0])
            )
        ]
        meta = tax.CATEGORIES[key]
        categories.append(
            CategoryOut(
                key=key,
                label=meta.label,
                form=meta.form,
                hint=meta.hint,
                total=sum((p.total for p in persons), Decimal(0)),
                persons=persons,
            )
        )
    return TaxOut(
        year=year,
        complete=date(year, 12, 31) < ctx.today,
        categories=categories,
        total=sum((c.total for c in categories), Decimal(0)),
        suggestions=suggestions,
        category_labels={k.value: v.label for k, v in tax.CATEGORIES.items()},
    )


@router.get("/{year}", response_model=TaxOut)
def overview(user: CurrentUser, db: DbSession, year: int = Year):
    return _overview(db, user, year)


def _money(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",")


@router.get("/{year}/csv")
def overview_csv(user: CurrentUser, db: DbSession, year: int = Year):
    data = _overview(db, user, year)
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(
        [
            "Kategorie",
            "Formular",
            "Person",
            "Vertrag",
            "Anbieter",
            "Vertragsnummer",
            "Gezahlt",
            "Anteil %",
            "Steuerlich relevant",
            "Quelle",
        ]
    )
    for category in data.categories:
        for person in category.persons:
            for row in person.rows:
                source = []
                if row.from_bank:
                    source.append(f"{row.from_bank}x laut Konto")
                if row.calculated:
                    source.append(f"{row.calculated}x berechnet")
                writer.writerow(
                    [
                        category.label,
                        category.form,
                        person.person,
                        row.title,
                        row.provider_name or "",
                        row.contract_number or "",
                        _money(row.paid),
                        row.share_percent,
                        _money(row.deductible),
                        ", ".join(source),
                    ]
                )
    body = "﻿" + out.getvalue()  # BOM so Excel reads the umlauts
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="kontor-steuer-{year}.csv"'},
    )


class ApplyIn(BaseModel):
    contract_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


@router.post("/suggestions/apply")
def apply_suggestions(data: ApplyIn, user: CurrentUser, db: DbSession):
    """Set the proposed category on the chosen contracts that have none yet."""
    ctx = Context(db, user)
    changed = 0
    for contract_id in data.contract_ids:
        contract = db.get(Contract, contract_id)
        if (
            contract is None
            or contract.household_id != user.household_id
            or not can_edit(user, contract, ctx.person_ids)
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
        if contract.tax_category is not None:
            continue
        ctype = ctx.types.get(contract.contract_type_id)
        proposal = _suggest(ctype, contract.title)
        if proposal is None:
            continue
        before = svc.snapshot(contract)
        contract.tax_category = proposal
        svc.audit(
            db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
        )
        changed += 1
    db.commit()
    return {"changed": changed}
