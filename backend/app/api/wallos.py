"""Wallos: compare an export with the contracts and import the missing ones (ADR-002).

`compare` returns one row per active subscription with a ready-made proposal
(provider, contract type, person, numbers, payment, price). `import` takes the
same file plus the rows the user selected (optionally with corrected type,
provider or person) and creates contracts, or fills empty fields of contracts
that already exist. Missing providers and persons are created on the way.
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.contracts import Context, ContractIn, insert_contract
from app.api.deps import CurrentUser, DbSession
from app.domain import wallos
from app.domain.custom_fields import FieldDefinition, FieldValidationError, clean
from app.models import Contract, Person, PricePeriod, Provider, Role, User
from app.models.contracts import PriceKind
from app.services import contracts as svc
from app.services.access import can_edit, can_view

router = APIRouter(prefix="/api/wallos", tags=["wallos"])

_TERM_FIELDS = ("min_term_months", "renewal_months", "notice_amount", "notice_unit", "notice_basis")


class WallosFile(BaseModel):
    filename: str = Field(max_length=255)
    content: str = Field(max_length=2_000_000)


class Suggestion(BaseModel):
    contract_type_id: uuid.UUID | None
    contract_type_name: str
    provider_name: str | None
    provider_exists: bool
    person_name: str | None
    person_exists: bool
    contract_number: str | None
    customer_number: str | None
    payment_method: str | None
    notes: str | None
    custom_fields: dict


class WallosRow(BaseModel):
    index: int
    name: str
    price: Decimal
    currency: str
    interval_months: int
    monthly_cost: Decimal
    category: str | None
    next_payment: str | None
    contract_id: uuid.UUID | None
    contract_title: str | None
    can_enrich: bool
    suggestion: Suggestion


class Selection(BaseModel):
    index: int
    action: str = Field(pattern="^(create|enrich)$")
    contract_type_id: uuid.UUID | None = None
    provider_name: str | None = Field(default=None, max_length=200)
    person_name: str | None = Field(default=None, max_length=200)


class ImportIn(WallosFile):
    rows: list[Selection]


class ImportResult(BaseModel):
    index: int
    name: str
    action: str
    contract_id: uuid.UUID


# --- helpers ---------------------------------------------------------------------


class _Lookup:
    """Household data needed to resolve proposals."""

    def __init__(self, db: DbSession, user: User):
        hh = user.household_id
        self.types = Context(db, user).types
        self.types_by_name = {t.name: t for t in self.types.values()}
        self.providers = {
            p.name.lower(): p
            for p in db.scalars(select(Provider).where(Provider.household_id == hh))
        }
        self.persons = list(db.scalars(select(Person).where(Person.household_id == hh)))

    def person(self, name: str | None) -> Person | None:
        if not name:
            return None
        name = name.lower()
        return next(
            (
                p
                for p in self.persons
                if p.name.lower() == name or p.name.lower().split()[0] == name
            ),
            None,
        )

    def first_names(self) -> set[str]:
        return {p.name.split()[0] for p in self.persons}


def _parse(data: WallosFile) -> list[wallos.WallosItem]:
    try:
        return wallos.parse_export(data.content, data.filename)
    except wallos.WallosFormatError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


def _known_names(items: list[wallos.WallosItem], lookup: _Lookup) -> set[str]:
    payers = {i.paid_by.replace("_", " ").split()[0] for i in items if i.paid_by}
    return lookup.first_names() | payers


def _person_name(proposal: wallos.Proposal, lookup: _Lookup) -> str | None:
    existing = next((h for h in proposal.person_hints if lookup.person(h)), None)
    if existing:
        return lookup.person(existing).name
    return proposal.person_hints[0] if proposal.person_hints else None


def _visible(db: DbSession, user: User) -> list[Contract]:
    ctx = Context(db, user)
    return [
        c
        for c in db.scalars(select(Contract).where(Contract.household_id == user.household_id))
        if can_view(user, c, ctx.person_ids)
    ]


def _matches(items, contracts) -> dict[int, Contract]:
    existing = [wallos.ExistingContract(str(c.id), c.title, c.contract_number) for c in contracts]
    by_id = {str(c.id): c for c in contracts}
    result = {}
    active = [(i, item) for i, item in enumerate(items) if item.active]
    for (index, _), match in zip(
        active, wallos.compare([it for _, it in active], existing), strict=True
    ):
        if match.contract_id:
            result[index] = by_id[match.contract_id]
    return result


def _has_gaps(contract: Contract, proposal: wallos.Proposal, lookup: _Lookup) -> bool:
    """True if Wallos can fill at least one empty field or the missing price."""
    if not contract.prices:
        return True
    offered = {
        "provider_id": proposal.provider_name,
        "contract_type_id": lookup.types_by_name.get(proposal.contract_type_name),
        "holder_person_id": proposal.person_hints or None,
        "contract_number": proposal.contract_number,
        "customer_number": proposal.customer_number,
        "payment_method": proposal.payment_method,
        "payment_frequency_months": proposal.payment_frequency_months,
        "notes": proposal.notes,
    }
    return any(getattr(contract, k) is None and v for k, v in offered.items())


def _clean_custom(ctype, values: dict) -> dict:
    if not ctype or not values:
        return {}
    definitions = [FieldDefinition.from_json(d) for d in ctype.field_definitions]
    keys = {d.key for d in definitions}
    try:
        return clean(definitions, {k: v for k, v in values.items() if k in keys})
    except FieldValidationError:
        return {}


# --- endpoints -----------------------------------------------------------------------


@router.post("/compare", response_model=list[WallosRow])
def compare(data: WallosFile, user: CurrentUser, db: DbSession):
    items = _parse(data)
    lookup = _Lookup(db, user)
    names = _known_names(items, lookup)
    contracts = _visible(db, user)
    matches = _matches(items, contracts)
    person_ids = Context(db, user).person_ids
    rows = []
    for index, item in enumerate(items):
        if not item.active:
            continue
        proposal = wallos.propose(item, names)
        ctype = lookup.types_by_name.get(proposal.contract_type_name)
        person_name = _person_name(proposal, lookup)
        match = matches.get(index)
        rows.append(
            WallosRow(
                index=index,
                name=item.name,
                price=proposal.price,
                currency=item.currency,
                interval_months=proposal.interval_months,
                monthly_cost=item.monthly_cost,
                category=item.category,
                next_payment=item.next_payment,
                contract_id=match.id if match else None,
                contract_title=match.title if match else None,
                can_enrich=bool(match)
                and can_edit(user, match, person_ids)
                and _has_gaps(match, proposal, lookup),
                suggestion=Suggestion(
                    contract_type_id=ctype.id if ctype else None,
                    contract_type_name=proposal.contract_type_name,
                    provider_name=proposal.provider_name,
                    provider_exists=(proposal.provider_name or "").lower() in lookup.providers,
                    person_name=person_name,
                    person_exists=lookup.person(person_name) is not None,
                    contract_number=proposal.contract_number,
                    customer_number=proposal.customer_number,
                    payment_method=proposal.payment_method,
                    notes=proposal.notes,
                    custom_fields=proposal.custom_fields,
                ),
            )
        )
    return rows


@router.post("/import", response_model=list[ImportResult])
def import_rows(data: ImportIn, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    items = _parse(data)
    lookup = _Lookup(db, user)
    names = _known_names(items, lookup)
    ctx = Context(db, user)
    matches = _matches(items, _visible(db, user))
    today = date.today()
    results = []

    for row in data.rows:
        if not 0 <= row.index < len(items) or not items[row.index].active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Zeile {row.index} unbekannt")
        item = items[row.index]
        proposal = wallos.propose(item, names)

        provider_name = (row.provider_name or proposal.provider_name or "").strip()
        provider = None
        if provider_name:
            provider = lookup.providers.get(provider_name.lower())
            if provider is None:
                provider = Provider(
                    household_id=user.household_id,
                    name=provider_name,
                    portal_url=proposal.portal_url,
                )
                db.add(provider)
                db.flush()
                lookup.providers[provider_name.lower()] = provider
                ctx.providers[provider.id] = provider.name

        person_name = (row.person_name or _person_name(proposal, lookup) or "").strip()
        person = lookup.person(person_name)
        if person is None and person_name:
            person = Person(household_id=user.household_id, name=person_name)
            db.add(person)
            db.flush()
            lookup.persons.append(person)
            ctx.persons[person.id] = person.name

        ctype = (
            ctx.types.get(row.contract_type_id)
            if row.contract_type_id
            else lookup.types_by_name.get(proposal.contract_type_name)
        )
        custom = _clean_custom(ctype, proposal.custom_fields)
        price = PricePeriod(
            valid_from=today,
            amount=proposal.price,
            interval_months=proposal.interval_months,
            kind=PriceKind(proposal.price_kind),
        )
        values = {
            "provider_id": provider.id if provider else None,
            "contract_type_id": ctype.id if ctype else None,
            "holder_person_id": person.id if person else None,
            "contract_number": proposal.contract_number,
            "customer_number": proposal.customer_number,
            "payment_method": proposal.payment_method,
            "payment_frequency_months": proposal.payment_frequency_months,
            "notes": proposal.notes,
        }

        if row.action == "create":
            terms = {
                k: v for k, v in (ctype.default_terms if ctype else {}).items() if k in _TERM_FIELDS
            }
            contract = insert_contract(
                db,
                user,
                ContractIn(title=item.name, custom_fields=custom, **values, **terms),
                ctx,
                source="wallos",
            )
            contract.field_sources = {
                **contract.field_sources,
                **{k: "type_default" for k in terms},
            }
            contract.prices.append(price)
        else:
            contract = matches.get(row.index)
            if contract is None or not can_edit(user, contract, ctx.person_ids):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, f"„{item.name}“ kann nicht ergänzt werden"
                )
            before = svc.snapshot(contract)
            sources = dict(contract.field_sources or {})
            for key, value in values.items():
                if getattr(contract, key) is None and value is not None:
                    setattr(contract, key, value)
                    sources[key] = "wallos"
            contract.custom_fields = {**custom, **(contract.custom_fields or {})}
            contract.field_sources = sources
            if not contract.prices:
                contract.prices.append(price)
            svc.sync_calculated_deadline(db, contract, today)
            svc.audit(
                db,
                user.household_id,
                user.id,
                "contract",
                contract.id,
                before,
                svc.snapshot(contract),
            )
        results.append(
            ImportResult(
                index=row.index, name=item.name, action=row.action, contract_id=contract.id
            )
        )

    db.commit()
    return results
