"""Collect what one person may see for the monthly mail (app/domain/digest.py)."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain import deadlines, payments
from app.domain import digest as dg
from app.models import CheckRuleRecord, Contract, Deadline, User
from app.models.auth import Role
from app.models.contracts import ContractStatus, DeadlineKind, DeadlineStatus, DecisionKind
from app.services import contracts as svc
from app.services import optimization as opt_svc
from app.services.access import can_view, own_person_ids
from app.services.sync import KIND_TEXT

_PAYING = (ContractStatus.ACTIVE, ContractStatus.CANCELLED)
_DECIDE = (DeadlineKind.CANCELLATION, DeadlineKind.SPECIAL_CANCELLATION)
DECISION_TEXT = {
    DecisionKind.KEEP: "behalten",
    DecisionKind.CANCEL: "kündigen",
    DecisionKind.LATER: "später entscheiden",
}


def _decision(contract: Contract) -> str | None:
    if contract.status != ContractStatus.ACTIVE:
        return None
    if not contract.decisions:
        return "Entscheidung offen"
    latest = max(contract.decisions, key=lambda d: (d.decided_on, d.created_at))
    return f"entschieden: {DECISION_TEXT[latest.decision]}"


def for_user(db: Session, user: User, today: date, base_url: str) -> dg.Digest:
    base = base_url.rstrip("/")
    url = lambda c: f"{base}/vertraege/{c.id}"  # noqa: E731
    person_ids = own_person_ids(db, user)
    contracts = [
        c
        for c in db.scalars(
            select(Contract)
            .where(Contract.household_id == user.household_id)
            .options(selectinload(Contract.prices), selectinload(Contract.decisions))
            .order_by(Contract.title)
        )
        if can_view(user, c, person_ids)
    ]
    by_id = {c.id: c for c in contracts}

    pay_until = today + timedelta(days=dg.PAYMENT_DAYS)
    due_payments = []
    for c in contracts:
        every = c.payment_frequency_months or 1
        if c.status not in _PAYING or every == 1:
            continue
        last = min(pay_until, c.cancelled_to) if c.cancelled_to else pay_until
        for due in payments.due_dates(every, c.payment_due_date, today, last) or []:
            amount = svc.period_cost(c.prices, due, every)
            if amount is not None:
                due_payments.append(dg.Payment(c.title, due, amount, url(c), every))

    dues = []
    for d in db.scalars(
        select(Deadline).where(
            Deadline.contract_id.in_(by_id),
            Deadline.status == DeadlineStatus.OPEN,
            Deadline.due_date >= today,
            Deadline.due_date <= today + timedelta(days=dg.DUE_DAYS),
        )
    ):
        c = by_id[d.contract_id]
        decision = _decision(c) if d.kind in _DECIDE else None
        dues.append(dg.Due(c.title, d.due_date, KIND_TEXT.get(d.kind, "Termin"), url(c), decision))

    labels = {
        r.kind: r.label
        for r in db.scalars(
            select(CheckRuleRecord).where(CheckRuleRecord.household_id == user.household_id)
        )
    }
    savings, groups = [], set()
    for f in opt_svc.findings(db, user, person_ids, today):
        if f.group:  # double insurance: once per group
            if f.group in groups:
                continue
            groups.add(f.group)
        c = next((x for x in contracts if str(x.id) == f.contract_id), None)
        if c is not None:
            savings.append(dg.Saving(c.title, labels.get(f.kind, f.kind), f.saving, url(c)))

    care = []
    for c in contracts:
        result = deadlines.compute_deadline(svc.terms_of(c), today)
        reason = dg.care_reason(
            status=c.status.value,
            not_cancellable=result.not_cancellable,
            cancelled=result.cancelled,
            term_end=result.term_end,
            notice_amount=c.notice_amount,
            start_date=c.start_date,
            every_months=c.payment_frequency_months or 1,
            monthly_cost=svc.monthly_cost(c.prices, today),
            payment_due_date=c.payment_due_date,
        )
        if reason:
            care.append(dg.Care(c.title, reason, url(c)))

    return dg.build(user.name.split()[0], today, due_payments, dues, savings, care, base_url=base)


def recipients(db: Session) -> list[User]:
    """Everyone with a login except restricted accounts (children, guests)."""
    return list(
        db.scalars(
            select(User)
            .where(User.is_active.is_(True), User.role != Role.RESTRICTED)
            .order_by(User.name)
        )
    )
