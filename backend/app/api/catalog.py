"""Contract types and check rules."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.api.contracts import Context
from app.api.deps import AdminUser, CurrentUser, DbSession
from app.domain import checks
from app.domain import optimization as opt
from app.domain.contract_types import TermsError, check_default_terms, field_changes
from app.domain.custom_fields import FieldDefinition
from app.models import CheckRuleRecord, Contract, ContractArea, ContractType, User
from app.models.contracts import ContractStatus
from app.services import contracts as contract_svc
from app.services import optimization as opt_svc
from app.services.access import can_view
from app.services.defaults import DEFAULT_RULES

router = APIRouter(prefix="/api", tags=["catalog"])


# --- contract types ------------------------------------------------------------


class ContractTypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    area: str = Field(min_length=1, max_length=32)
    field_definitions: list[dict] = Field(default_factory=list)
    default_terms: dict = Field(default_factory=dict)
    benchmark_monthly: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    benchmark_unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=10, decimal_places=4
    )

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

# Contracts still running; ended or cancelled ones need no hint.
_CHECKED_STATUSES = (ContractStatus.DRAFT, ContractStatus.ACTIVE)


class CheckRuleUpdate(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=2000)
    params: dict
    enabled: bool


class MatchedContract(BaseModel):
    id: uuid.UUID
    title: str


class CheckRuleOut(CheckRuleUpdate):
    id: uuid.UUID
    kind: str
    description: str
    has_default: bool
    matches: list[MatchedContract]


def _rules_out(db: DbSession, user: User, rules: list[CheckRuleRecord]) -> list[CheckRuleOut]:
    ctx = Context(db, user)
    contracts = [
        c
        for c in db.scalars(
            select(Contract)
            .where(
                Contract.household_id == user.household_id,
                Contract.status.in_(_CHECKED_STATUSES),
            )
            .order_by(Contract.title)
        )
        if can_view(user, c, ctx.person_ids)
    ]
    facts = [(c, contract_svc.facts_of(c, ctx.types.get(c.contract_type_id))) for c in contracts]
    by_kind: dict[str, set[str]] = {}
    if any(r.kind in opt.KINDS for r in rules):
        # Optimization kinds span several contracts; matches ignore the switch and
        # dismissed hints, like the other rules.
        for f in opt_svc.findings(
            db, user, ctx.person_ids, ctx.today, all_on=True, respect_dismissed=False
        ):
            by_kind.setdefault(f.kind, set()).add(f.contract_id)
    out = []
    for rule in rules:
        domain_rule = contract_svc.rule_of(rule)
        out.append(
            CheckRuleOut(
                id=rule.id,
                kind=rule.kind,
                label=rule.label,
                message=rule.message,
                params=rule.params,
                enabled=rule.enabled,
                description=checks.describe(rule.kind, rule.params),
                has_default=rule.kind in DEFAULT_RULES,
                matches=[
                    MatchedContract(id=c.id, title=c.title)
                    for c, f in facts
                    if (
                        str(c.id) in by_kind.get(rule.kind, set())
                        if rule.kind in opt.KINDS
                        else checks.matches(domain_rule, f)
                    )
                ],
            )
        )
    return out


def _rule(db: DbSession, admin: User, rule_id: uuid.UUID) -> CheckRuleRecord:
    rule = db.get(CheckRuleRecord, rule_id)
    if rule is None or rule.household_id != admin.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Regel nicht gefunden")
    return rule


@router.get("/check-rules", response_model=list[CheckRuleOut])
def list_check_rules(user: CurrentUser, db: DbSession):
    rules = db.scalars(
        select(CheckRuleRecord)
        .where(CheckRuleRecord.household_id == user.household_id)
        .order_by(CheckRuleRecord.label)
    ).all()
    return _rules_out(db, user, list(rules))


@router.put("/check-rules/{rule_id}", response_model=CheckRuleOut)
def update_check_rule(rule_id: uuid.UUID, data: CheckRuleUpdate, admin: AdminUser, db: DbSession):
    rule = _rule(db, admin, rule_id)
    try:
        params = checks.check_params(rule.kind, data.params)
    except checks.ParamsError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    for key in [*params.get("exempt_areas", []), *params.get("areas", [])]:
        _check_area(db, admin.household_id, key)
    rule.label = data.label.strip()
    rule.message = data.message.strip()
    rule.params = params
    rule.enabled = data.enabled
    db.commit()
    return _rules_out(db, admin, [rule])[0]


@router.post("/check-rules/{rule_id}/reset", response_model=CheckRuleOut)
def reset_check_rule(rule_id: uuid.UUID, admin: AdminUser, db: DbSession):
    """Back to the shipped wording and parameters; `enabled` stays as it is."""
    rule = _rule(db, admin, rule_id)
    default = DEFAULT_RULES.get(rule.kind)
    if default is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Für diese Regel gibt es keine Vorgabe")
    rule.label = default["label"]
    rule.message = default["message"]
    rule.params = dict(default["params"])
    db.commit()
    return _rules_out(db, admin, [rule])[0]
