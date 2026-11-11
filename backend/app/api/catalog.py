"""Contract types and check rules."""

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.domain.contract_types import TermsError, check_default_terms, field_changes
from app.domain.custom_fields import FieldDefinition
from app.models import CheckRuleRecord, Contract, ContractArea, ContractType

router = APIRouter(prefix="/api", tags=["catalog"])


# --- contract types ------------------------------------------------------------


class ContractTypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    area: str = Field(min_length=1, max_length=32)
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

    @field_validator("default_terms")
    @classmethod
    def _valid_terms(cls, value: dict) -> dict:
        try:
            return check_default_terms(value)
        except TermsError as exc:
            raise ValueError(str(exc)) from exc


class ContractTypeOut(ContractTypeIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    contract_count: int = 0


def _counts(db: DbSession, household_id: uuid.UUID) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Contract.contract_type_id, func.count())
        .where(Contract.household_id == household_id, Contract.contract_type_id.is_not(None))
        .group_by(Contract.contract_type_id)
    )
    return dict(rows.all())


def _out(item: ContractType, count: int) -> ContractTypeOut:
    return ContractTypeOut.model_validate(item).model_copy(update={"contract_count": count})


def _own(db: DbSession, admin, type_id: uuid.UUID) -> ContractType:
    item = db.get(ContractType, type_id)
    if item is None or item.household_id != admin.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vertragsart nicht gefunden")
    return item


def _check_area(db: DbSession, household_id: uuid.UUID, key: str) -> None:
    found = db.scalar(
        select(ContractArea.id).where(
            ContractArea.household_id == household_id, ContractArea.key == key
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bereich nicht gefunden")


def _check_name(db: DbSession, household_id: uuid.UUID, name: str, own_id=None) -> None:
    clash = db.scalar(
        select(ContractType.id).where(
            ContractType.household_id == household_id,
            func.lower(ContractType.name) == name.strip().lower(),
            ContractType.id != own_id if own_id else True,
        )
    )
    if clash is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Vertragsart „{name}“ gibt es schon")


@router.get("/contract-types", response_model=list[ContractTypeOut])
def list_contract_types(user: CurrentUser, db: DbSession):
    counts = _counts(db, user.household_id)
    items = db.scalars(
        select(ContractType)
        .where(ContractType.household_id == user.household_id)
        .order_by(ContractType.name)
    )
    return [_out(t, counts.get(t.id, 0)) for t in items]


@router.post("/contract-types", response_model=ContractTypeOut, status_code=201)
def create_contract_type(data: ContractTypeIn, admin: AdminUser, db: DbSession):
    _check_name(db, admin.household_id, data.name)
    _check_area(db, admin.household_id, data.area)
    item = ContractType(household_id=admin.household_id, **data.model_dump())
    item.name = item.name.strip()
    db.add(item)
    db.commit()
    return _out(item, 0)


@router.put("/contract-types/{type_id}", response_model=ContractTypeOut)
def update_contract_type(type_id: uuid.UUID, data: ContractTypeIn, admin: AdminUser, db: DbSession):
    item = _own(db, admin, type_id)
    _check_name(db, admin.household_id, data.name, item.id)
    _check_area(db, admin.household_id, data.area)
    changes = field_changes(item.field_definitions or [], data.field_definitions)
    blocked = []
    for definition in [*changes.removed, *changes.retyped]:
        used = db.scalar(
            select(func.count())
            .select_from(Contract)
            .where(
                Contract.contract_type_id == item.id,
                Contract.custom_fields.has_key(definition.key),
            )
        )
        if used:
            what = "entfernt" if definition in changes.removed else "im Typ geändert"
            blocked.append(f"„{definition.label}“ ({used} Verträge) kann nicht {what} werden")
    if blocked:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "; ".join(blocked) + ". Erst die Werte in den Verträgen leeren.",
        )
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    item.name = item.name.strip()
    db.commit()
    return _out(item, _counts(db, admin.household_id).get(item.id, 0))


@router.delete("/contract-types/{type_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contract_type(type_id: uuid.UUID, admin: AdminUser, db: DbSession):
    item = _own(db, admin, type_id)
    used = _counts(db, admin.household_id).get(item.id, 0)
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Vertragsart wird von {used} Verträgen genutzt und kann nicht gelöscht werden",
        )
    db.delete(item)
    db.commit()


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
