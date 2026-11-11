"""Derived contract values: current price, deadline, hints, audit trail."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import checks, deadlines
from app.models import AuditLog, CheckRuleRecord, Contract, ContractType, Deadline, PricePeriod
from app.models.contracts import DeadlineKind, DeadlineStatus, PriceKind
from app.services import sync

# Price kinds that make up the monthly cost; unit prices need a consumption first.
_FIXED_KINDS = (PriceKind.PREMIUM, PriceKind.INSTALLMENT, PriceKind.BASE_PRICE)

# Scalar contract fields recorded in the audit log.
AUDITED_FIELDS = (
    "title",
    "provider_id",
    "contract_type_id",
    "contract_number",
    "customer_number",
    "holder_person_id",
    "status",
    "start_date",
    "min_term_months",
    "renewal_months",
    "notice_amount",
    "notice_unit",
    "notice_basis",
    "cancelled_to",
    "contract_date",
    "payment_frequency_months",
    "payment_due_date",
    "tax_category",
    "tax_share_percent",
    "dismissed_hints",
    "payment_method",
    "mandate_reference",
    "responsible_user_id",
    "is_private",
    "notes",
    "custom_fields",
    "cancellation_sent_on",
    "cancellation_confirmed_on",
)


def terms_of(contract: Contract) -> deadlines.ContractTerms:
    notice = (
        deadlines.Notice(contract.notice_amount, contract.notice_unit)
        if contract.notice_amount and contract.notice_unit
        else None
    )
    return deadlines.ContractTerms(
        start=contract.start_date,
        min_term_months=contract.min_term_months or 0,
        renewal_months=contract.renewal_months,
        notice=notice,
        basis=contract.notice_basis,
        cancelled_to=contract.cancelled_to,
        payment_months=contract.payment_frequency_months,
        payment_due=contract.payment_due_date,
    )


def current_prices(prices: list[PricePeriod], today: date) -> list[PricePeriod]:
    """Latest valid price per kind."""
    latest: dict[PriceKind, PricePeriod] = {}
    for price in sorted(prices, key=lambda p: p.valid_from):
        if price.valid_from <= today:
            latest[price.kind] = price
    return list(latest.values())


def period_cost(prices: list[PricePeriod], at: date, months: int) -> Decimal | None:
    """Fixed cost for `months` months at the prices valid on `at` (rounded once)."""
    fixed = [p for p in current_prices(prices, at) if p.kind in _FIXED_KINDS]
    if not fixed:
        return None
    total = sum((p.amount * months / p.interval_months for p in fixed), Decimal(0))
    return total.quantize(Decimal("0.01"))


def period_cost_backfilled(prices: list[PricePeriod], at: date, months: int) -> Decimal | None:
    """Like period_cost, but before the first recorded price the earliest one is assumed.

    Imported contracts often have their first price dated on the import day although
    the contract was paid before; for past years that price is the best estimate.
    """
    cost = period_cost(prices, at, months)
    if cost is None and prices:
        cost = period_cost(prices, min(p.valid_from for p in prices), months)
    return cost


def monthly_cost(prices: list[PricePeriod], today: date) -> Decimal | None:
    return period_cost(prices, today, 1)


@dataclass
class Derived:
    deadline: deadlines.DeadlineResult
    monthly_cost: Decimal | None
    cost_of_inaction: Decimal | None
    hints: list[str]


def derive(
    contract: Contract,
    contract_type: ContractType | None,
    rules: list[CheckRuleRecord],
    today: date,
) -> Derived:
    terms = terms_of(contract)
    result = deadlines.compute_deadline(terms, today)
    monthly = monthly_cost(contract.prices, today)
    # Missing the deadline costs one renewal period, or the next prepaid period.
    renewal = contract.renewal_months or (terms.prepaid_months if result.prepaid else None)
    inaction = (
        period_cost(contract.prices, today, renewal or 1)
        if result.last_cancellation_day is not None
        else None
    )
    facts = facts_of(contract, contract_type)
    domain_rules = [rule_of(r) for r in rules]
    return Derived(result, monthly, inaction, checks.evaluate(domain_rules, facts))


def facts_of(contract: Contract, contract_type: ContractType | None) -> checks.ContractFacts:
    return checks.ContractFacts(
        contract_date=contract.contract_date,
        start=contract.start_date,
        renewal_months=contract.renewal_months,
        notice=terms_of(contract).notice,
        area=contract_type.area if contract_type else None,
    )


def rule_of(record: CheckRuleRecord) -> checks.CheckRule:
    return checks.CheckRule(
        record.kind, record.label, record.message, record.params, record.enabled
    )


def sync_calculated_deadline(db: Session, contract: Contract, today: date) -> None:
    """Keep exactly one calculated cancellation deadline per contract."""
    result = deadlines.compute_deadline(terms_of(contract), today)
    existing = db.scalar(
        select(Deadline).where(
            Deadline.contract_id == contract.id,
            Deadline.kind == DeadlineKind.CANCELLATION,
            Deadline.is_calculated.is_(True),
        )
    )
    if result.last_cancellation_day is None:
        if existing is not None:
            sync.deadline_removed(db, contract.household_id, existing)
            db.delete(existing)
        return
    if existing is None:
        existing = Deadline(
            contract_id=contract.id, kind=DeadlineKind.CANCELLATION, is_calculated=True
        )
        db.add(existing)
    if existing.due_date != result.last_cancellation_day:
        existing.status = DeadlineStatus.OPEN
    changed = existing.due_date != result.last_cancellation_day or existing.rule != result.rule
    existing.due_date = result.last_cancellation_day
    existing.rule = result.rule
    if changed:
        db.flush()
        sync.deadline_changed(db, contract, existing)


def snapshot(contract: Contract) -> dict[str, object]:
    return {field: getattr(contract, field) for field in AUDITED_FIELDS}


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def audit(
    db: Session,
    household_id: uuid.UUID,
    user_id: uuid.UUID,
    entity: str,
    entity_id: uuid.UUID,
    before: dict[str, object] | None,
    after: dict[str, object] | None,
) -> None:
    """One audit row per changed field; creation and deletion as a single row."""
    if before is None or after is None:
        db.add(
            AuditLog(
                household_id=household_id,
                user_id=user_id,
                entity=entity,
                entity_id=entity_id,
                field=None,
                old_value=None,
                new_value="angelegt" if before is None else "gelöscht",
            )
        )
        return
    for field, old in before.items():
        new = after.get(field)
        if old != new:
            db.add(
                AuditLog(
                    household_id=household_id,
                    user_id=user_id,
                    entity=entity,
                    entity_id=entity_id,
                    field=field,
                    old_value=_text(old),
                    new_value=_text(new),
                )
            )
