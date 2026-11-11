"""Persons, objects and providers: simple household-scoped CRUD."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models import HouseholdObject, Person, Provider, Role, User
from app.models.contracts import MeterMedium, ObjectKind
from app.services.access import can_write_master_data

# --- schemas -----------------------------------------------------------------


class PersonIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    birth_date: date | None = None
    relationship_label: str | None = Field(default=None, max_length=100)
    user_id: uuid.UUID | None = None


class PersonOut(PersonIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class ObjectIn(BaseModel):
    kind: ObjectKind
    label: str = Field(min_length=1, max_length=200)
    identifier: str | None = Field(default=None, max_length=100)
    medium: MeterMedium | None = None  # meters only


class ObjectOut(ObjectIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class ProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = None
    cancellation_address: str | None = None
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    portal_url: str | None = Field(default=None, max_length=500)
    iban: str | None = Field(default=None, max_length=34)
    creditor_id: str | None = Field(default=None, max_length=35)


class ProviderOut(ProviderIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


# --- generic CRUD --------------------------------------------------------------


def _crud_router(
    prefix: str,
    tag: str,
    model: Any,
    schema_in: type[BaseModel],
    schema_out: type[BaseModel],
    order_by: Any,
    validate: Any = None,
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag])

    def load(db: DbSession, user: CurrentUser, item_id: uuid.UUID):
        item = db.get(model, item_id)
        if item is None or item.household_id != user.household_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden")
        return item

    def require_write(user: CurrentUser) -> None:
        if not can_write_master_data(user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")

    @router.get("", response_model=list[schema_out])
    def list_items(user: CurrentUser, db: DbSession):
        return db.scalars(
            select(model).where(model.household_id == user.household_id).order_by(order_by)
        ).all()

    @router.post("", response_model=schema_out, status_code=status.HTTP_201_CREATED)
    def create_item(data: schema_in, user: CurrentUser, db: DbSession):  # type: ignore[valid-type]
        require_write(user)
        if validate:
            validate(db, user, data, None)
        item = model(household_id=user.household_id, **data.model_dump())
        db.add(item)
        db.commit()
        return item

    @router.get("/{item_id}", response_model=schema_out)
    def get_item(item_id: uuid.UUID, user: CurrentUser, db: DbSession):
        return load(db, user, item_id)

    @router.put("/{item_id}", response_model=schema_out)
    def update_item(item_id: uuid.UUID, data: schema_in, user: CurrentUser, db: DbSession):  # type: ignore[valid-type]
        require_write(user)
        item = load(db, user, item_id)
        if validate:
            validate(db, user, data, item)
        for key, value in data.model_dump().items():
            setattr(item, key, value)
        db.commit()
        return item

    @router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_item(item_id: uuid.UUID, user: CurrentUser, db: DbSession):
        if user.role != Role.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Nur Verwalter dürfen löschen")
        db.delete(load(db, user, item_id))
        db.commit()

    return router


def _validate_person(db, user, data: PersonIn, existing: Person | None) -> None:
    """Linking a person to a login grants access to their contracts: admins only."""
    current = existing.user_id if existing else None
    if data.user_id == current:
        return
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nur Verwalter dürfen Konten verknüpfen")
    if data.user_id is not None:
        linked = db.get(User, data.user_id)
        if linked is None or linked.household_id != user.household_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Konto nicht gefunden")


persons = _crud_router(
    "/api/persons", "persons", Person, PersonIn, PersonOut, Person.name, _validate_person
)
objects = _crud_router(
    "/api/objects", "objects", HouseholdObject, ObjectIn, ObjectOut, HouseholdObject.label
)
providers = _crud_router(
    "/api/providers", "providers", Provider, ProviderIn, ProviderOut, Provider.name
)
