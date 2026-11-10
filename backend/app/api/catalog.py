"""Contract types, check rules and the Wallos comparison."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.domain import wallos
from app.domain.custom_fields import FieldDefinition
from app.models import CheckRuleRecord, Contract, ContractType, Provider
from app.models.contracts import Area
from app.services.access import can_view, own_person_ids

router = APIRouter(prefix="/api", tags=["catalog"])


# --- contract types ------------------------------------------------------------


class ContractTypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    area: Area
    field_definitions: list[dict] = Field(default_factory=list)
    default_terms: dict = Field(default_factory=dict)

    @field_validator("field_definitions")
    @classmethod
    def _valid_definitions(cls, value: list[dict]) -> list[dict]:
        try:
            definitions = [FieldDefinition.from_json(d) for d in value]
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Ungültige Felddefinition: {exc}") from exc
        keys = [d.key for d in definitions]
        if len(keys) != len(set(keys)):
            raise ValueError("Feldschlüssel müssen eindeutig sein")
        return [d.to_json() for d in definitions]


class ContractTypeOut(ContractTypeIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


@router.get("/contract-types", response_model=list[ContractTypeOut])
def list_contract_types(user: CurrentUser, db: DbSession):
    return db.scalars(
        select(ContractType)
        .where(ContractType.household_id == user.household_id)
        .order_by(ContractType.name)
    ).all()


@router.post("/contract-types", response_model=ContractTypeOut, status_code=201)
def create_contract_type(data: ContractTypeIn, admin: AdminUser, db: DbSession):
    item = ContractType(household_id=admin.household_id, **data.model_dump())
    db.add(item)
    db.commit()
    return item


@router.put("/contract-types/{type_id}", response_model=ContractTypeOut)
def update_contract_type(type_id: uuid.UUID, data: ContractTypeIn, admin: AdminUser, db: DbSession):
    item = db.get(ContractType, type_id)
    if item is None or item.household_id != admin.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertragsart nicht gefunden")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    db.commit()
    return item


# --- check rules -----------------------------------------------------------------


class CheckRuleUpdate(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1)
    params: dict
    enabled: bool


class CheckRuleOut(CheckRuleUpdate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str


@router.get("/check-rules", response_model=list[CheckRuleOut])
def list_check_rules(user: CurrentUser, db: DbSession):
    return db.scalars(
        select(CheckRuleRecord).where(CheckRuleRecord.household_id == user.household_id)
    ).all()


@router.put("/check-rules/{rule_id}", response_model=CheckRuleOut)
def update_check_rule(rule_id: uuid.UUID, data: CheckRuleUpdate, admin: AdminUser, db: DbSession):
    rule = db.get(CheckRuleRecord, rule_id)
    if rule is None or rule.household_id != admin.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Regel nicht gefunden")
    for key, value in data.model_dump().items():
        setattr(rule, key, value)
    db.commit()
    return rule


# --- Wallos comparison -------------------------------------------------------------


class WallosIn(BaseModel):
    filename: str = Field(max_length=255)
    content: str = Field(max_length=2_000_000)


class WallosRow(BaseModel):
    name: str
    price: Decimal
    currency: str
    interval_months: Decimal
    monthly_cost: Decimal
    category: str | None
    next_payment: str | None
    contract_id: uuid.UUID | None
    contract_title: str | None


@router.post("/wallos/compare", response_model=list[WallosRow])
def compare_wallos(data: WallosIn, user: CurrentUser, db: DbSession):
    try:
        items = wallos.parse_export(data.content, data.filename)
    except wallos.WallosFormatError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    person_ids = own_person_ids(db, user)
    providers = {
        p.id: p.name
        for p in db.scalars(select(Provider).where(Provider.household_id == user.household_id))
    }
    contracts = [
        c
        for c in db.scalars(select(Contract).where(Contract.household_id == user.household_id))
        if can_view(user, c, person_ids)
    ]
    titles = {str(c.id): c.title for c in contracts}
    existing = [
        wallos.ExistingContract(str(c.id), c.title, providers.get(c.provider_id)) for c in contracts
    ]
    return [
        WallosRow(
            name=r.item.name,
            price=r.item.price,
            currency=r.item.currency,
            interval_months=r.item.interval_months.quantize(Decimal("0.01")),
            monthly_cost=r.item.monthly_cost,
            category=r.item.category,
            next_payment=r.item.next_payment,
            contract_id=uuid.UUID(r.contract_id) if r.contract_id else None,
            contract_title=titles.get(r.contract_id) if r.contract_id else None,
        )
        for r in wallos.compare(items, existing)
    ]
