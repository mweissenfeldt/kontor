"""Contracts with derived deadline, cost and check hints."""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.domain import payments
from app.domain.custom_fields import FieldDefinition, FieldValidationError, clean
from app.domain.deadlines import NoticeBasis, NoticeUnit, TrafficLight
from app.domain.tax import TaxCategory
from app.models import (
    CheckRuleRecord,
    Contract,
    ContractObject,
    ContractParty,
    ContractType,
    Decision,
    HouseholdObject,
    Person,
    PricePeriod,
    Provider,
    Role,
    User,
)
from app.models.contracts import ContractStatus, DecisionKind, PartyRole, PriceKind
from app.services import contracts as svc
from app.services import optimization as opt_svc
from app.services import sync
from app.services.access import can_edit, can_view, own_person_ids

router = APIRouter(prefix="/api/contracts", tags=["contracts"])


# --- schemas -----------------------------------------------------------------


class PartyIn(BaseModel):
    person_id: uuid.UUID
    role: PartyRole


class ContractIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    provider_id: uuid.UUID | None = None
    contract_type_id: uuid.UUID | None = None
    contract_number: str | None = Field(default=None, max_length=100)
    customer_number: str | None = Field(default=None, max_length=100)
    holder_person_id: uuid.UUID | None = None
    status: ContractStatus = ContractStatus.ACTIVE
    start_date: date | None = None
    min_term_months: int = Field(default=0, ge=0, le=600)
    renewal_months: int | None = Field(default=None, ge=1, le=600)
    notice_amount: int | None = Field(default=None, ge=1, le=730)
    notice_unit: NoticeUnit | None = None
    notice_basis: NoticeBasis = NoticeBasis.TERM_END
    cancelled_to: date | None = None
    contract_date: date | None = None
    payment_frequency_months: int | None = Field(default=None, ge=1, le=120)
    payment_due_date: date | None = None
    tax_category: TaxCategory | None = None
    tax_share_percent: int = Field(default=100, ge=0, le=100)
    payment_method: str | None = Field(default=None, max_length=50)
    mandate_reference: str | None = Field(default=None, max_length=35)
    responsible_user_id: uuid.UUID | None = None
    is_private: bool = False
    notes: str | None = None
    custom_fields: dict[str, object] = Field(default_factory=dict)
    parties: list[PartyIn] = Field(default_factory=list)
    object_ids: list[uuid.UUID] = Field(default_factory=list)


class PriceIn(BaseModel):
    valid_from: date
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=4)
    interval_months: int = Field(default=1, ge=1, le=120)
    kind: PriceKind = PriceKind.PREMIUM
    unit: str | None = Field(default=None, max_length=20)
    last_checked_at: date | None = None


class PriceOut(PriceIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class DeadlineOut(BaseModel):
    term_end: date | None
    last_cancellation_day: date | None
    days_left: int | None
    traffic_light: TrafficLight
    rule: str
    cancelled: bool
    prepaid: bool = False
    assumed_start: bool = False
    not_cancellable: bool = False


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    decision: DecisionKind
    decided_on: date
    note: str | None
    follow_up_on: date | None
    decided_by_name: str | None = None


class ContractOut(ContractIn):
    id: uuid.UUID
    provider_name: str | None
    contract_type_name: str | None
    area: str | None
    holder_name: str | None
    prices: list[PriceOut]
    monthly_cost: Decimal | None
    cost_of_inaction: Decimal | None
    next_payment_due: date | None = None
    next_payment_amount: Decimal | None = None
    deadline: DeadlineOut
    hints: list[str]
    field_sources: dict
    decision: DecisionOut | None
    can_edit: bool
    cancellation_sent_on: date | None = None
    cancellation_confirmed_on: date | None = None
    optimizations: list["OptimizationOut"] = []


class RelatedOut(BaseModel):
    id: uuid.UUID
    title: str


class OptimizationOut(BaseModel):
    kind: str
    label: str
    message: str
    detail: str
    saving: Decimal | None
    related: list[RelatedOut] = []


ContractOut.model_rebuild()


# --- helpers -----------------------------------------------------------------


class Context:
    """Lookups needed to render contracts of one household."""

    def __init__(self, db: DbSession, user: User):
        hh = user.household_id
        self._db, self._user = db, user
        self._optimizations: dict[str, list[OptimizationOut]] | None = None
        self.today = date.today()
        self.person_ids = own_person_ids(db, user)
        self.types = {
            t.id: t for t in db.scalars(select(ContractType).where(ContractType.household_id == hh))
        }
        self.providers = {
            p.id: p.name for p in db.scalars(select(Provider).where(Provider.household_id == hh))
        }
        self.persons = {
            p.id: p.name for p in db.scalars(select(Person).where(Person.household_id == hh))
        }
        self.rules = list(
            db.scalars(select(CheckRuleRecord).where(CheckRuleRecord.household_id == hh))
        )
        self.users = {u.id: u.name for u in db.scalars(select(User).where(User.household_id == hh))}


def _next_payment(contract: Contract, today: date) -> dict:
    every = contract.payment_frequency_months or 1
    due = payments.next_due(every, contract.payment_due_date, today)
    amount = svc.period_cost(contract.prices, due, every) if due else None
    if due is None or amount is None:
        return {}
    return {"next_payment_due": due, "next_payment_amount": amount}


def optimizations_by_contract(ctx: Context) -> dict[str, list[OptimizationOut]]:
    """Optimization hints per contract id, computed once per request."""
    if ctx._optimizations is None:
        rules = {r.kind: r for r in ctx.rules}
        found = opt_svc.findings(ctx._db, ctx._user, ctx.person_ids, ctx.today)
        titles = {}
        if found:
            ids = {uuid.UUID(i) for f in found for i in f.related}
            titles = {
                str(c.id): c.title
                for c in ctx._db.scalars(select(Contract).where(Contract.id.in_(ids)))
            }
        result: dict[str, list[OptimizationOut]] = {}
        for f in found:
            rule = rules.get(f.kind)
            result.setdefault(f.contract_id, []).append(
                OptimizationOut(
                    kind=f.kind,
                    label=rule.label if rule else f.kind,
                    message=rule.message if rule else "",
                    detail=f.detail,
                    saving=f.saving,
                    related=[
                        RelatedOut(id=uuid.UUID(i), title=titles.get(i, "")) for i in f.related
                    ],
                )
            )
        ctx._optimizations = result
    return ctx._optimizations


def contract_out(
    contract: Contract, ctx: Context, user: User, object_ids: list[uuid.UUID]
) -> ContractOut:
    ctype = ctx.types.get(contract.contract_type_id)
    derived = svc.derive(contract, ctype, ctx.rules, ctx.today)
    data = {
        field: getattr(contract, field)
        for field in ContractIn.model_fields
        if hasattr(contract, field)
    }
    data.update(
        id=contract.id,
        parties=[PartyIn(person_id=p.person_id, role=p.role) for p in contract.parties],
        object_ids=object_ids,
        provider_name=ctx.providers.get(contract.provider_id),
        contract_type_name=ctype.name if ctype else None,
        area=ctype.area if ctype else None,
        holder_name=ctx.persons.get(contract.holder_person_id),
        prices=sorted(contract.prices, key=lambda p: p.valid_from, reverse=True),
        monthly_cost=derived.monthly_cost,
        cost_of_inaction=derived.cost_of_inaction,
        **_next_payment(contract, ctx.today),
        deadline=DeadlineOut(**derived.deadline.__dict__),
        hints=derived.hints,
        field_sources=contract.field_sources or {},
        decision=_decision_out(contract.decisions[0], ctx) if contract.decisions else None,
        can_edit=can_edit(user, contract, ctx.person_ids),
        cancellation_sent_on=contract.cancellation_sent_on,
        cancellation_confirmed_on=contract.cancellation_confirmed_on,
        optimizations=optimizations_by_contract(ctx).get(str(contract.id), []),
    )
    return ContractOut(**data)


def _decision_out(decision: Decision, ctx: Context) -> DecisionOut:
    out = DecisionOut.model_validate(decision)
    out.decided_by_name = ctx.users.get(decision.decided_by_id)
    return out


def object_ids_of(db: DbSession, contract_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    result: dict[uuid.UUID, list[uuid.UUID]] = {cid: [] for cid in contract_ids}
    if contract_ids:
        for link in db.scalars(
            select(ContractObject).where(ContractObject.contract_id.in_(contract_ids))
        ):
            result[link.contract_id].append(link.object_id)
    return result


def _load(db: DbSession, user: User, contract_id: uuid.UUID, ctx: Context) -> Contract:
    contract = db.get(Contract, contract_id)
    if contract is None or not can_view(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertrag nicht gefunden")
    return contract


def _check_refs(db: DbSession, user: User, data: ContractIn, ctx: Context) -> dict[str, object]:
    """References must belong to the household; custom fields must match the type."""
    hh = user.household_id
    if data.provider_id and data.provider_id not in ctx.providers:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anbieter nicht gefunden")
    person_refs = [data.holder_person_id, *(p.person_id for p in data.parties)]
    if any(pid and pid not in ctx.persons for pid in person_refs):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Person nicht gefunden")
    if data.responsible_user_id:
        responsible = db.get(User, data.responsible_user_id)
        if responsible is None or responsible.household_id != hh:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Zuständiges Konto nicht gefunden")
    if data.object_ids:
        found = set(
            db.scalars(
                select(HouseholdObject.id).where(
                    HouseholdObject.household_id == hh, HouseholdObject.id.in_(data.object_ids)
                )
            )
        )
        if found != set(data.object_ids):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Objekt nicht gefunden")
    if (data.notice_amount is None) != (data.notice_unit is None):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Kündigungsfrist: Zahl und Einheit angeben"
        )

    definitions: list[FieldDefinition] = []
    if data.contract_type_id:
        ctype = ctx.types.get(data.contract_type_id)
        if ctype is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vertragsart nicht gefunden")
        definitions = [FieldDefinition.from_json(d) for d in ctype.field_definitions]
    try:
        return clean(definitions, data.custom_fields)
    except FieldValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Zusatzfelder prüfen", "fields": exc.errors},
        ) from exc


def _apply(
    db: DbSession,
    contract: Contract,
    data: ContractIn,
    custom: dict[str, object],
    source: str = "manual",
) -> None:
    scalar = data.model_dump(exclude={"parties", "object_ids", "custom_fields"})
    for key, value in scalar.items():
        setattr(contract, key, value)
    contract.custom_fields = custom
    sources = dict(contract.field_sources or {})
    for key in scalar:
        sources.setdefault(key, source)
    contract.field_sources = sources

    contract.parties = [ContractParty(person_id=p.person_id, role=p.role) for p in data.parties]
    db.flush()
    current = {
        link.object_id: link
        for link in db.scalars(
            select(ContractObject).where(ContractObject.contract_id == contract.id)
        )
    }
    for object_id, link in current.items():
        if object_id not in data.object_ids:
            db.delete(link)
    for object_id in data.object_ids:
        if object_id not in current:
            db.add(ContractObject(contract_id=contract.id, object_id=object_id))


def insert_contract(
    db: DbSession, user: User, data: ContractIn, ctx: Context, source: str = "manual"
) -> Contract:
    """Validate and add a contract incl. calculated deadline and audit entry (no commit)."""
    custom = _check_refs(db, user, data, ctx)
    contract = Contract(household_id=user.household_id, title=data.title)
    db.add(contract)
    db.flush()
    _apply(db, contract, data, custom, source)
    if user.role == Role.MEMBER and contract.responsible_user_id is None:
        contract.responsible_user_id = user.id
    svc.sync_calculated_deadline(db, contract, ctx.today)
    svc.audit(db, user.household_id, user.id, "contract", contract.id, None, svc.snapshot(contract))
    return contract


# --- endpoints -----------------------------------------------------------------


@router.get("", response_model=list[ContractOut])
def list_contracts(
    user: CurrentUser,
    db: DbSession,
    person_id: uuid.UUID | None = None,
    contract_type_id: uuid.UUID | None = None,
    area: str | None = None,
    contract_status: ContractStatus | None = None,
):
    ctx = Context(db, user)
    query = (
        select(Contract)
        .where(Contract.household_id == user.household_id)
        .options(
            selectinload(Contract.parties),
            selectinload(Contract.prices),
            selectinload(Contract.decisions),
        )
        .order_by(Contract.title)
    )
    if contract_type_id:
        query = query.where(Contract.contract_type_id == contract_type_id)
    if contract_status:
        query = query.where(Contract.status == contract_status)
    contracts = [c for c in db.scalars(query) if can_view(user, c, ctx.person_ids)]
    if person_id:
        contracts = [
            c
            for c in contracts
            if c.holder_person_id == person_id or any(p.person_id == person_id for p in c.parties)
        ]
    if area:
        contracts = [
            c
            for c in contracts
            if (t := ctx.types.get(c.contract_type_id)) is not None and t.area == area
        ]
    objects = object_ids_of(db, [c.id for c in contracts])
    return [contract_out(c, ctx, user, objects[c.id]) for c in contracts]


@router.post("", response_model=ContractOut, status_code=status.HTTP_201_CREATED)
def create_contract(data: ContractIn, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    ctx = Context(db, user)
    contract = insert_contract(db, user, data, ctx)
    db.commit()
    return contract_out(contract, ctx, user, data.object_ids)


@router.get("/{contract_id}", response_model=ContractOut)
def get_contract(contract_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])


@router.put("/{contract_id}", response_model=ContractOut)
def update_contract(contract_id: uuid.UUID, data: ContractIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    if not can_edit(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    custom = _check_refs(db, user, data, ctx)
    before = svc.snapshot(contract)
    _apply(db, contract, data, custom)
    # Saving the form confirms every shown value, including suggestions (Wallos,
    # contract type defaults).
    contract.field_sources = {
        **(contract.field_sources or {}),
        **{key: "manual" for key in data.model_dump(exclude={"parties", "object_ids"})},
    }
    svc.sync_calculated_deadline(db, contract, ctx.today)
    svc.audit(
        db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
    )
    db.commit()
    return contract_out(contract, ctx, user, data.object_ids)


@router.delete("/{contract_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contract(contract_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nur Verwalter dürfen löschen")
    svc.audit(db, user.household_id, user.id, "contract", contract.id, svc.snapshot(contract), None)
    for deadline in contract.deadlines:
        sync.deadline_removed(db, user.household_id, deadline)
    db.delete(contract)
    db.commit()


@router.post(
    "/{contract_id}/prices", response_model=ContractOut, status_code=status.HTTP_201_CREATED
)
def add_price(contract_id: uuid.UUID, data: PriceIn, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    if not can_edit(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    contract.prices.append(PricePeriod(**data.model_dump()))
    svc.audit(
        db,
        user.household_id,
        user.id,
        "contract",
        contract.id,
        {"price": None},
        {"price": f"{data.amount} je {data.interval_months} Monat(e) ab {data.valid_from}"},
    )
    db.commit()
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])


@router.delete("/{contract_id}/prices/{price_id}", response_model=ContractOut)
def delete_price(contract_id: uuid.UUID, price_id: uuid.UUID, user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    contract = _load(db, user, contract_id, ctx)
    if not can_edit(user, contract, ctx.person_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    price = next((p for p in contract.prices if p.id == price_id), None)
    if price is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Preisstand nicht gefunden")
    contract.prices.remove(price)
    svc.audit(
        db,
        user.household_id,
        user.id,
        "contract",
        contract.id,
        {"price": f"{price.amount} ab {price.valid_from}"},
        {"price": None},
    )
    db.commit()
    return contract_out(contract, ctx, user, object_ids_of(db, [contract.id])[contract.id])
