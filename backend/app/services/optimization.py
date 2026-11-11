"""Collect the data the optimization hints need (app/domain/optimization.py)."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.domain import consumption as cons
from app.domain import optimization as opt
from app.models import (
    CheckRuleRecord,
    Contract,
    ContractObject,
    ContractType,
    Decision,
    HouseholdObject,
    MeterReading,
    User,
)
from app.models.contracts import DecisionKind, MeterMedium, ObjectKind, PriceKind
from app.services import contracts as svc
from app.services.access import can_view

_FIXED = (PriceKind.PREMIUM, PriceKind.INSTALLMENT, PriceKind.BASE_PRICE)


def rules(db: Session, household_id: uuid.UUID, all_on: bool = False) -> dict[str, dict | None]:
    """kind -> params for enabled optimization rules (all_on: ignore the switch)."""
    found: dict[str, dict | None] = {}
    for record in db.scalars(
        select(CheckRuleRecord).where(
            CheckRuleRecord.household_id == household_id, CheckRuleRecord.kind.in_(opt.KINDS)
        )
    ):
        found[record.kind] = record.params if (record.enabled or all_on) else None
    return found


def _history(contract: Contract) -> list[tuple[date, Decimal]]:
    dates = sorted({p.valid_from for p in contract.prices if p.kind in _FIXED})
    history = []
    for valid_from in dates:
        monthly = svc.period_cost(contract.prices, valid_from, 1)
        if monthly is not None and (not history or history[-1][1] != monthly):
            history.append((valid_from, monthly))
    return history


def _unit_price(contract: Contract, today: date) -> Decimal | None:
    for price in svc.current_prices(contract.prices, today):
        if price.kind == PriceKind.UNIT_PRICE:
            return price.amount
    return None


def _consumption_kwh(db: Session, household_id: uuid.UUID, today: date) -> dict[uuid.UUID, Decimal]:
    """Last complete year's consumption per meter, in kWh (gas converted from m³)."""
    meters = {
        m.id: m
        for m in db.scalars(
            select(HouseholdObject).where(
                HouseholdObject.household_id == household_id,
                HouseholdObject.kind == ObjectKind.METER,
            )
        )
    }
    readings: dict[uuid.UUID, list[cons.Reading]] = defaultdict(list)
    for r in db.scalars(
        select(MeterReading)
        .where(MeterReading.object_id.in_(meters))
        .order_by(MeterReading.read_on, MeterReading.new_meter)
    ):
        readings[r.object_id].append(cons.Reading(r.read_on, r.value, r.new_meter))
    result = {}
    for meter_id, rows in readings.items():
        complete = [y for y in cons.yearly(rows, today) if y.complete]
        if not complete:
            continue
        value = complete[-1].consumption
        medium = meters[meter_id].medium
        if medium == MeterMedium.GAS:
            value *= cons.GAS_KWH_PER_M3
        elif medium not in (MeterMedium.ELECTRICITY, MeterMedium.HEAT):
            continue
        result[meter_id] = value
    return result


def contract_infos(
    db: Session, user: User, person_ids: set[uuid.UUID], today: date
) -> list[opt.ContractInfo]:
    hh = user.household_id
    contracts = [
        c
        for c in db.scalars(
            select(Contract)
            .where(Contract.household_id == hh)
            .options(selectinload(Contract.prices), selectinload(Contract.parties))
        )
        if can_view(user, c, person_ids)
    ]
    ids = [c.id for c in contracts]
    types = {
        t.id: t for t in db.scalars(select(ContractType).where(ContractType.household_id == hh))
    }
    objects: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for link in db.scalars(select(ContractObject).where(ContractObject.contract_id.in_(ids))):
        objects[link.contract_id].add(link.object_id)
    keeps = dict(
        db.execute(
            select(Decision.contract_id, func.max(Decision.decided_on))
            .where(Decision.contract_id.in_(ids), Decision.decision == DecisionKind.KEEP)
            .group_by(Decision.contract_id)
        ).all()
    )
    kwh = _consumption_kwh(db, hh, today)

    infos = []
    for c in contracts:
        ctype = types.get(c.contract_type_id)
        persons = {str(p.person_id) for p in c.parties}
        if c.holder_person_id:
            persons.add(str(c.holder_person_id))
        consumption = next((kwh[o] for o in objects[c.id] if o in kwh), None)
        dismissed = {}
        for kind, value in (c.dismissed_hints or {}).items():
            try:
                dismissed[kind] = date.fromisoformat(value)
            except (TypeError, ValueError):
                continue
        infos.append(
            opt.ContractInfo(
                id=str(c.id),
                title=c.title,
                type_id=str(c.contract_type_id) if c.contract_type_id else None,
                area=ctype.area if ctype else None,
                type_name=ctype.name if ctype else None,
                status=c.status.value,
                persons=frozenset(persons),
                objects=frozenset(str(o) for o in objects[c.id]),
                monthly_cost=svc.monthly_cost(c.prices, today),
                monthly_history=_history(c),
                unit_price=_unit_price(c, today),
                yearly_consumption_kwh=consumption,
                benchmark_monthly=ctype.benchmark_monthly if ctype else None,
                benchmark_unit_price=ctype.benchmark_unit_price if ctype else None,
                last_keep=keeps.get(c.id),
                dismissed=dismissed,
            )
        )
    return infos


def findings(
    db: Session,
    user: User,
    person_ids: set[uuid.UUID],
    today: date,
    all_on: bool = False,
    respect_dismissed: bool = True,
) -> list[opt.Finding]:
    return opt.find_all(
        contract_infos(db, user, person_ids, today),
        rules(db, user.household_id, all_on=all_on),
        today,
        respect_dismissed=respect_dismissed,
    )
