"""Kontoabgleich by file import (SPEC.md, Stufe 4; FinTS later).

`analyze` reads exports, matches debits to contracts and proposes payment
rhythm, due date, mandate reference and price changes. It stores nothing.
`apply` writes the accepted proposals and keeps only the matched bookings
(table `bank_match`); unmatched transactions are never stored.
"""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.domain import banking, payments
from app.models import BankMatch, Contract, PricePeriod, Provider, Role
from app.models.contracts import BankMatchResult, ContractStatus, PriceKind
from app.services import contracts as svc
from app.services.access import can_edit, can_view

router = APIRouter(prefix="/api/bank", tags=["banking"])

MAX_FILE_CHARS = 5_000_000
MULTI_PRICE_NOTE = (
    "Mehrere Preisarten (z. B. Grundpreis und Abschlag): Preise bitte von Hand prüfen."
)


class BankFile(BaseModel):
    filename: str = Field(max_length=200)
    content: str = Field(max_length=MAX_FILE_CHARS)


class AnalyzeIn(BaseModel):
    files: list[BankFile] = Field(min_length=1, max_length=10)
    # Manual assignment of an unmatched group (RecurringOut.key) to a contract.
    assignments: dict[str, uuid.UUID] = Field(default_factory=dict)


class BookingOut(BaseModel):
    booked_on: date
    amount: Decimal
    counterparty: str
    creditor_id: str | None
    mandate_reference: str | None


class PriceProposal(BaseModel):
    valid_from: date
    amount: Decimal
    interval_months: int
    kind: PriceKind


class SuggestionOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    status: ContractStatus
    can_edit: bool
    methods: list[str]
    count: int
    first_booking: date
    last_booking: date
    last_amount: Decimal
    expected_payment: Decimal | None
    amount_differs: bool
    current_frequency: int | None
    proposed_frequency: int | None
    current_due_date: date | None
    proposed_due_date: date | None
    current_mandate: str | None
    proposed_mandate: str | None
    proposed_creditor_id: str | None  # for the provider
    price: PriceProposal | None
    price_note: str | None
    after_cancellation: int
    bookings: list[BookingOut]


class RecurringOut(BaseModel):
    key: str
    counterparty: str
    count: int
    every_months: int | None
    last_booking: date
    last_amount: Decimal
    mandate_reference: str | None


class FileOut(BaseModel):
    filename: str
    transactions: int
    first: date | None
    last: date | None


class AnalyzeOut(BaseModel):
    files: list[FileOut]
    transactions: int
    debits: int
    matched: int
    suggestions: list[SuggestionOut]
    unmatched: list[RecurringOut]


def _contracts(db: DbSession, user, ctx: Context) -> list[Contract]:
    rows = db.scalars(
        select(Contract)
        .where(Contract.household_id == user.household_id)
        .options(selectinload(Contract.prices))
    ).all()
    return [c for c in rows if can_view(user, c, ctx.person_ids)]


def _ref(contract: Contract, providers: dict[uuid.UUID, Provider], today: date):
    provider = providers.get(contract.provider_id) if contract.provider_id else None
    return banking.ContractRef(
        id=str(contract.id),
        title=contract.title,
        provider_name=provider.name if provider else None,
        provider_iban=provider.iban if provider else None,
        provider_creditor_id=provider.creditor_id if provider else None,
        mandate_reference=contract.mandate_reference,
        payment_frequency_months=contract.payment_frequency_months,
        payment_due_date=contract.payment_due_date,
        expected_amount=svc.period_cost(contract.prices, today, 12),
        expected_months=12,
        cancelled_to=contract.cancelled_to,
    )


def _price(contract: Contract, analysis: banking.Analysis, today: date):
    """New price when the debit differs; only for contracts with one fixed price kind."""
    if analysis.every_months is None:
        return None, None
    current = [
        p
        for p in svc.current_prices(contract.prices, today)
        if p.kind in (PriceKind.PREMIUM, PriceKind.INSTALLMENT, PriceKind.BASE_PRICE)
    ]
    if analysis.expected_payment is not None and not analysis.amount_differs:
        return None, None
    if len(current) > 1:
        return (
            None,
            "Mehrere Preisarten (z. B. Grundpreis und Abschlag): Preise bitte von Hand prüfen.",
        )
    kind = current[0].kind if current else PriceKind.PREMIUM
    return (
        PriceProposal(
            valid_from=analysis.price_since,
            amount=analysis.last_amount,
            interval_months=analysis.every_months,
            kind=kind,
        ),
        None,
    )


@router.post("/analyze", response_model=AnalyzeOut)
def analyze(data: AnalyzeIn, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    ctx = Context(db, user)
    files_out, transactions = [], []
    for file in data.files:
        try:
            txs = banking.parse(file.filename, file.content)
        except banking.BankFileError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
        transactions.extend(txs)
        dates = [t.booked_on for t in txs]
        files_out.append(
            FileOut(
                filename=file.filename,
                transactions=len(txs),
                first=min(dates, default=None),
                last=max(dates, default=None),
            )
        )

    contracts = {str(c.id): c for c in _contracts(db, user, ctx)}
    provider_ids = {c.provider_id for c in contracts.values() if c.provider_id}
    providers = {p.id: p for p in db.scalars(select(Provider).where(Provider.id.in_(provider_ids)))}
    refs = [_ref(c, providers, ctx.today) for c in contracts.values()]
    matches = banking.match(transactions, refs)

    per_contract: dict[str, list[tuple[banking.Transaction, str]]] = defaultdict(list)
    unmatched: list[banking.Transaction] = []
    assigned = {k: str(v) for k, v in data.assignments.items() if str(v) in contracts}
    for t, m in zip(transactions, matches, strict=True):
        if t.amount >= 0:
            continue
        if m is not None:
            per_contract[m.contract_id].append((t, m.method))
        elif (target := assigned.get(banking.group_key(t))) is not None:
            per_contract[target].append((t, "Zuordnung"))
        else:
            unmatched.append(t)

    refs_by_id = {r.id: r for r in refs}
    suggestions = []
    for contract_id, items in per_contract.items():
        contract = contracts[contract_id]
        txs = [t for t, _ in items]
        result = banking.analyze(refs_by_id[contract_id], txs)
        price, note = _price(contract, result, ctx.today)
        proposed_freq = (
            result.every_months
            if result.every_months and result.every_months != contract.payment_frequency_months
            else None
        )
        proposed_due = result.due_date if result.every_months else None
        if proposed_due is not None and contract.payment_due_date is not None:
            # Same schedule already known: no change needed.
            known = payments.due_dates(
                result.every_months, contract.payment_due_date, proposed_due, proposed_due
            )
            if known:
                proposed_due = None
        suggestions.append(
            SuggestionOut(
                contract_id=contract.id,
                title=contract.title,
                status=contract.status,
                can_edit=can_edit(user, contract, ctx.person_ids),
                methods=sorted({m for _, m in items}),
                count=result.count,
                first_booking=result.first_booking,
                last_booking=result.last_booking,
                last_amount=result.last_amount,
                expected_payment=result.expected_payment,
                amount_differs=result.amount_differs,
                current_frequency=contract.payment_frequency_months,
                proposed_frequency=proposed_freq,
                current_due_date=contract.payment_due_date,
                proposed_due_date=proposed_due,
                current_mandate=contract.mandate_reference,
                proposed_mandate=result.mandate_reference,
                proposed_creditor_id=result.creditor_id,
                price=price,
                price_note=note,
                after_cancellation=result.after_cancellation,
                bookings=[
                    BookingOut(
                        booked_on=t.booked_on,
                        amount=t.amount,
                        counterparty=t.counterparty,
                        creditor_id=t.creditor_id,
                        mandate_reference=t.mandate_reference,
                    )
                    for t in sorted(txs, key=lambda t: t.booked_on, reverse=True)
                ],
            )
        )
    suggestions.sort(key=lambda s: s.title.lower())

    return AnalyzeOut(
        files=files_out,
        transactions=len(transactions),
        debits=sum(1 for t in transactions if t.amount < 0),
        matched=sum(len(v) for v in per_contract.values()),
        suggestions=suggestions,
        unmatched=[
            RecurringOut(
                key=g.key,
                counterparty=g.counterparty,
                count=g.count,
                every_months=g.every_months,
                last_booking=g.last_booking,
                last_amount=g.last_amount,
                mandate_reference=g.mandate_reference,
            )
            for g in banking.recurring_unmatched(unmatched)
        ],
    )


class BookingIn(BaseModel):
    booked_on: date
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    creditor_id: str | None = Field(default=None, max_length=35)
    mandate_reference: str | None = Field(default=None, max_length=35)


class ApplyItem(BaseModel):
    contract_id: uuid.UUID
    payment_frequency_months: int | None = Field(default=None, ge=1, le=120)
    payment_due_date: date | None = None
    mandate_reference: str | None = Field(default=None, max_length=35)
    creditor_id: str | None = Field(default=None, max_length=35)
    price: PriceProposal | None = None
    amount_differs: bool = False
    bookings: list[BookingIn] = Field(default_factory=list, max_length=500)


class ApplyIn(BaseModel):
    items: list[ApplyItem] = Field(min_length=1, max_length=500)


class ApplyOut(BaseModel):
    contracts: int
    bookings_saved: int


@router.post("/apply", response_model=ApplyOut)
def apply(data: ApplyIn, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    ctx = Context(db, user)
    changed, saved = 0, 0
    for item in data.items:
        contract = db.get(Contract, item.contract_id)
        if (
            contract is None
            or contract.household_id != user.household_id
            or not can_edit(user, contract, ctx.person_ids)
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
        before = svc.snapshot(contract)
        sources = dict(contract.field_sources or {})
        for key in ("payment_frequency_months", "payment_due_date", "mandate_reference"):
            value = getattr(item, key)
            if value is not None and value != getattr(contract, key):
                setattr(contract, key, value)
                sources[key] = "bank"
        contract.field_sources = sources
        if item.creditor_id and contract.provider_id:
            provider = db.get(Provider, contract.provider_id)
            if provider is not None and not provider.creditor_id:
                provider.creditor_id = item.creditor_id
        if item.price is not None:
            same_day = next(
                (
                    p
                    for p in contract.prices
                    if p.valid_from == item.price.valid_from and p.kind == item.price.kind
                ),
                None,
            )
            if same_day is not None:
                same_day.amount = item.price.amount
                same_day.interval_months = item.price.interval_months
            else:
                contract.prices.append(
                    PricePeriod(
                        valid_from=item.price.valid_from,
                        amount=item.price.amount,
                        interval_months=item.price.interval_months,
                        kind=item.price.kind,
                    )
                )
        after = svc.snapshot(contract)
        if after != before or item.price is not None:
            changed += 1
            svc.sync_calculated_deadline(db, contract, ctx.today)
            svc.audit(db, user.household_id, user.id, "contract", contract.id, before, after)
        existing = {
            (m.booked_on, m.amount)
            for m in db.scalars(select(BankMatch).where(BankMatch.contract_id == contract.id))
        }
        result = BankMatchResult.DEVIATION if item.amount_differs else BankMatchResult.MATCH
        for booking in item.bookings:
            amount = booking.amount.quantize(Decimal("0.01"))
            if (booking.booked_on, amount) in existing:
                continue
            existing.add((booking.booked_on, amount))
            db.add(
                BankMatch(
                    household_id=user.household_id,
                    contract_id=contract.id,
                    booked_on=booking.booked_on,
                    amount=amount,
                    creditor_id=booking.creditor_id,
                    mandate_reference=booking.mandate_reference,
                    result=result,
                )
            )
            saved += 1
    db.commit()
    return ApplyOut(contracts=changed, bookings_saved=saved)
