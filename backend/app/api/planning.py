"""Decisions, deadlines, change history and activity of other household members."""

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.contracts import Context, ContractOut, contract_out, object_ids_of
from app.api.deps import CurrentUser, DbSession
from app.models import AuditLog, Contract, Deadline, Decision, User
from app.models.contracts import DeadlineKind, DeadlineStatus, DecisionKind
from app.services import contracts as svc
from app.services import sync
from app.services.access import can_edit, can_view

router = APIRouter(prefix="/api", tags=["planning"])

ACTIVITY_WINDOW_DAYS = 30

DECISION_TEXT = {
    DecisionKind.KEEP: "Entscheidung: behalten",
    DecisionKind.CANCEL: "Entscheidung: kündigen",
    DecisionKind.LATER: "Entscheidung: später",
}


# --- schemas ---------------------------------------------------------------------


class DecisionIn(BaseModel):
    decision: DecisionKind
    note: str | None = Field(default=None, max_length=2000)
    follow_up_on: date | None = None


class DecisionItem(BaseModel):
    id: uuid.UUID
    decision: DecisionKind
    decided_on: date
    note: str | None
    follow_up_on: date | None
    decided_by_name: str | None


class DeadlineIn(BaseModel):
    kind: DeadlineKind
    due_date: date
    rule: str | None = Field(default=None, max_length=500)


class DeadlineUpdate(BaseModel):
    status: DeadlineStatus
    due_date: date | None = None
    rule: str | None = Field(default=None, max_length=500)


class DeadlineItem(BaseModel):
    id: uuid.UUID
    contract_id: uuid.UUID
    contract_title: str
    kind: DeadlineKind
    due_date: date
    is_calculated: bool
    rule: str | None
    status: DeadlineStatus
    can_edit: bool


class HistoryItem(BaseModel):
    at: datetime
    user_name: str | None
    field: str | None
    old_value: str | None
    new_value: str | None


class ActivityItem(HistoryItem):
    contract_id: uuid.UUID
    contract_title: str


class ActivityOut(BaseModel):
    since: datetime
    items: list[ActivityItem]


# --- helpers -----------------------------------------------------------------------


def _visible_contract(db: DbSession, user: User, contract_id: uuid.UUID, ctx: Context):
    contract = db.get(Contract, contract_id)
    if contract is None or not can_view(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
    return contract


def _editable_contract(db: DbSession, user: User, contract_id: uuid.UUID, ctx: Context):
    contract = _visible_contract(db, user, contract_id, ctx)
    if not can_edit(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    return contract


def _deadline_item(d: Deadline, contract: Contract, user: User, ctx: Context) -> DeadlineItem:
    return DeadlineItem(
        id=d.id,
        contract_id=contract.id,
        contract_title=contract.title,
        kind=d.kind,
        due_date=d.due_date,
        is_calculated=d.is_calculated,
        rule=d.rule,
        status=d.status,
        can_edit=can_edit(user, contract, ctx.person_ids),
    )


# --- decisions -----------------------------------------------------------------------


@router.post(
    "/contracts/{contract_id}/decisions",
    response_model=ContractOut,
    status_code=status.HTTP_201_CREATED,
)
def add_decision(contract_id: uuid.UUID, data: DecisionIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    contract.decisions.insert(
        0,
        Decision(
            decision=data.decision,
            decided_on=ctx.today,
            decided_by_id=user.id,
            note=data.note,
            follow_up_on=data.follow_up_on,
            created_at=datetime.now(UTC),
        ),
    )
    svc.audit(
        db,
        user.household_id,
        user.id,
        "contract",
        contract.id,
        {"decision": None},
        {"decision": data.decision.value},
    )
    # A follow-up date becomes a deadline (and thus a reminder); older ones are superseded.
    for previous in contract.deadlines:
        if previous.kind == DeadlineKind.FOLLOW_UP and previous.status == DeadlineStatus.OPEN:
            previous.status = DeadlineStatus.DISMISSED
            sync.deadline_changed(db, contract, previous)
    if data.follow_up_on:
        follow_up = Deadline(
            contract_id=contract.id,
            kind=DeadlineKind.FOLLOW_UP,
            due_date=data.follow_up_on,
            rule=f"{DECISION_TEXT[data.decision]}: {data.note}"
            if data.note
            else DECISION_TEXT[data.decision],
            is_calculated=False,
        )
        contract.deadlines.append(follow_up)
        db.flush()
        sync.deadline_changed(db, contract, follow_up)
    db.commit()
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])


@router.get("/contracts/{contract_id}/decisions", response_model=list[DecisionItem])
def list_decisions(contract_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _visible_contract(db, user, contract_id, ctx)
    return [
        DecisionItem(
            id=d.id,
            decision=d.decision,
            decided_on=d.decided_on,
            note=d.note,
            follow_up_on=d.follow_up_on,
            decided_by_name=ctx.users.get(d.decided_by_id),
        )
        for d in contract.decisions
    ]


# --- deadlines -------------------------------------------------------------------------


@router.get("/deadlines", response_model=list[DeadlineItem])
def list_deadlines(
    user: CurrentUser,
    db: DbSession,
    deadline_status: DeadlineStatus | None = DeadlineStatus.OPEN,
    until: date | None = None,
):
    """Deadlines of all visible contracts, earliest first."""
    ctx = Context(db, user)
    query = (
        select(Deadline, Contract)
        .join(Contract, Deadline.contract_id == Contract.id)
        .where(Contract.household_id == user.household_id)
        .order_by(Deadline.due_date)
    )
    if deadline_status:
        query = query.where(Deadline.status == deadline_status)
    if until:
        query = query.where(Deadline.due_date <= until)
    return [
        _deadline_item(d, c, user, ctx)
        for d, c in db.execute(query)
        if can_view(user, c, ctx.person_ids)
    ]


@router.post(
    "/contracts/{contract_id}/deadlines",
    response_model=DeadlineItem,
    status_code=status.HTTP_201_CREATED,
)
def add_deadline(contract_id: uuid.UUID, data: DeadlineIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _editable_contract(db, user, contract_id, ctx)
    deadline = Deadline(
        contract_id=contract.id,
        kind=data.kind,
        due_date=data.due_date,
        rule=data.rule,
        is_calculated=False,
    )
    db.add(deadline)
    db.flush()
    sync.deadline_changed(db, contract, deadline)
    db.commit()
    return _deadline_item(deadline, contract, user, ctx)


@router.put("/deadlines/{deadline_id}", response_model=DeadlineItem)
def update_deadline(deadline_id: uuid.UUID, data: DeadlineUpdate, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Termin nicht gefunden")
    contract = _editable_contract(db, user, deadline.contract_id, ctx)
    deadline.status = data.status
    if not deadline.is_calculated:
        # Calculated deadlines follow the contract terms; only their status can change.
        if data.due_date:
            deadline.due_date = data.due_date
        if data.rule is not None:
            deadline.rule = data.rule
    sync.deadline_changed(db, contract, deadline)
    db.commit()
    return _deadline_item(deadline, contract, user, ctx)


@router.delete("/deadlines/{deadline_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deadline(deadline_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Termin nicht gefunden")
    _editable_contract(db, user, deadline.contract_id, ctx)
    if deadline.is_calculated:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Berechnete Kündigungsfristen ändern sich über Laufzeit und Frist des Vertrags",
        )
    sync.deadline_removed(db, user.household_id, deadline)
    db.delete(deadline)
    db.commit()


# --- history and activity ---------------------------------------------------------------


@router.get("/contracts/{contract_id}/history", response_model=list[HistoryItem])
def contract_history(contract_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _visible_contract(db, user, contract_id, ctx)
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.entity_id == contract.id, AuditLog.household_id == user.household_id)
        .order_by(AuditLog.at.desc())
        .limit(200)
    )
    return [
        HistoryItem(
            at=r.at,
            user_name=ctx.users.get(r.user_id),
            field=r.field,
            old_value=r.old_value,
            new_value=r.new_value,
        )
        for r in rows
    ]


@router.get("/activity", response_model=ActivityOut)
def activity(user: CurrentUser, db: DbSession):
    """Changes by other household members since the user last marked them as seen."""
    ctx = Context(db, user)
    window_start = datetime.now(UTC) - timedelta(days=ACTIVITY_WINDOW_DAYS)
    since = max(user.activity_seen_at or window_start, window_start)
    rows = db.execute(
        select(AuditLog, Contract)
        .join(Contract, AuditLog.entity_id == Contract.id)
        .where(
            AuditLog.household_id == user.household_id,
            AuditLog.entity == "contract",
            AuditLog.at > since,
            AuditLog.user_id != user.id,
        )
        .order_by(AuditLog.at.desc())
        .limit(50)
    )
    items = [
        ActivityItem(
            at=log.at,
            user_name=ctx.users.get(log.user_id),
            field=log.field,
            old_value=log.old_value,
            new_value=log.new_value,
            contract_id=contract.id,
            contract_title=contract.title,
        )
        for log, contract in rows
        if can_view(user, contract, ctx.person_ids)
    ]
    return ActivityOut(since=since, items=items)


@router.post("/activity/seen", status_code=status.HTTP_204_NO_CONTENT)
def activity_seen(user: CurrentUser, db: DbSession):
    user.activity_seen_at = datetime.now(UTC)
    db.commit()
