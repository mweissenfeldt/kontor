"""Optimization hints (SPEC.md, Stufe 3): overview list and dismissing a hint."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Path, status
from pydantic import BaseModel
from sqlalchemy import select

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.domain import optimization as opt
from app.models import CheckRuleRecord, Contract
from app.services import contracts as svc
from app.services import optimization as opt_svc
from app.services.access import can_edit

router = APIRouter(prefix="/api", tags=["optimizations"])

Kind = Path(pattern="^(" + "|".join(opt.KINDS) + ")$")


class ItemOut(BaseModel):
    contract_id: uuid.UUID
    title: str
    kind: str
    label: str
    detail: str
    saving: Decimal | None
    related_titles: list[str]


class OverviewOut(BaseModel):
    total_saving: Decimal
    items: list[ItemOut]


@router.get("/optimizations", response_model=OverviewOut)
def overview(user: CurrentUser, db: DbSession):
    """All hints, double insurance once per group, largest saving first."""
    ctx = Context(db, user)
    found = opt_svc.findings(db, user, ctx.person_ids, ctx.today)
    ids = {uuid.UUID(f.contract_id) for f in found} | {
        uuid.UUID(i) for f in found for i in f.related
    }
    titles = {str(c.id): c.title for c in db.scalars(select(Contract).where(Contract.id.in_(ids)))}
    labels = {
        r.kind: r.label
        for r in db.scalars(
            select(CheckRuleRecord).where(CheckRuleRecord.household_id == user.household_id)
        )
    }
    items, seen_groups = [], set()
    for f in found:
        if f.group:
            if f.group in seen_groups:
                continue
            seen_groups.add(f.group)
        items.append(
            ItemOut(
                contract_id=uuid.UUID(f.contract_id),
                title=titles.get(f.contract_id, ""),
                kind=f.kind,
                label=labels.get(f.kind, f.kind),
                detail=f.detail,
                saving=f.saving,
                related_titles=[titles.get(i, "") for i in f.related],
            )
        )
    items.sort(key=lambda i: (-(i.saving or Decimal(0)), i.title))
    return OverviewOut(
        total_saving=sum((i.saving or Decimal(0) for i in items), Decimal(0)), items=items
    )


def _editable(db: DbSession, user, contract_id: uuid.UUID) -> Contract:
    ctx = Context(db, user)
    contract = db.get(Contract, contract_id)
    if (
        contract is None
        or contract.household_id != user.household_id
        or not can_edit(user, contract, ctx.person_ids)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
    return contract


@router.post("/contracts/{contract_id}/hints/{kind}/dismiss", status_code=204)
def dismiss(contract_id: uuid.UUID, user: CurrentUser, db: DbSession, kind: str = Kind):
    """Hide a hint; price hints come back when the price changes afterwards."""
    contract = _editable(db, user, contract_id)
    before = svc.snapshot(contract)
    contract.dismissed_hints = {
        **(contract.dismissed_hints or {}),
        kind: str(Context(db, user).today),
    }
    svc.audit(
        db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
    )
    db.commit()


@router.delete("/contracts/{contract_id}/hints/{kind}/dismiss", status_code=204)
def restore(contract_id: uuid.UUID, user: CurrentUser, db: DbSession, kind: str = Kind):
    contract = _editable(db, user, contract_id)
    hints = dict(contract.dismissed_hints or {})
    if hints.pop(kind, None) is not None:
        contract.dismissed_hints = hints
        db.commit()
