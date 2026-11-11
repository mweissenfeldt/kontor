"""Areas (Bereiche) as master data: names and order for reports.

Contract types store the area key; renaming an area changes every report at
once. An area can only be deleted while no contract type uses it.
"""

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.domain.contract_types import make_key
from app.models import ContractArea, ContractType

router = APIRouter(prefix="/api/areas", tags=["catalog"])


class AreaIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    position: int | None = Field(default=None, ge=0, le=999)


class AreaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    key: str
    name: str
    position: int
    type_count: int = 0


def _usage(db: DbSession, household_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(ContractType.area, func.count())
        .where(ContractType.household_id == household_id)
        .group_by(ContractType.area)
    )
    return dict(rows.all())


def _out(area: ContractArea, usage: dict[str, int]) -> AreaOut:
    return AreaOut.model_validate(area).model_copy(update={"type_count": usage.get(area.key, 0)})


def _own(db: DbSession, admin, area_id: uuid.UUID) -> ContractArea:
    area = db.get(ContractArea, area_id)
    if area is None or area.household_id != admin.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bereich nicht gefunden")
    return area


def _check_name(db: DbSession, household_id: uuid.UUID, name: str, own_id=None) -> None:
    query = select(ContractArea.id).where(
        ContractArea.household_id == household_id,
        func.lower(ContractArea.name) == name.strip().lower(),
    )
    if own_id is not None:
        query = query.where(ContractArea.id != own_id)
    if db.scalar(query) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Bereich „{name.strip()}“ gibt es schon")


@router.get("", response_model=list[AreaOut])
def list_areas(user: CurrentUser, db: DbSession):
    usage = _usage(db, user.household_id)
    areas = db.scalars(
        select(ContractArea)
        .where(ContractArea.household_id == user.household_id)
        .order_by(ContractArea.position, ContractArea.name)
    )
    return [_out(a, usage) for a in areas]


@router.post("", response_model=AreaOut, status_code=status.HTTP_201_CREATED)
def create_area(data: AreaIn, admin: AdminUser, db: DbSession):
    _check_name(db, admin.household_id, data.name)
    existing = db.scalars(
        select(ContractArea).where(ContractArea.household_id == admin.household_id)
    ).all()
    position = data.position
    if position is None:
        position = max((a.position for a in existing), default=-1) + 1
    area = ContractArea(
        household_id=admin.household_id,
        key=make_key(data.name, {a.key for a in existing}),
        name=data.name.strip(),
        position=position,
    )
    db.add(area)
    db.commit()
    return _out(area, {})


@router.put("/{area_id}", response_model=AreaOut)
def update_area(area_id: uuid.UUID, data: AreaIn, admin: AdminUser, db: DbSession):
    area = _own(db, admin, area_id)
    _check_name(db, admin.household_id, data.name, area.id)
    area.name = data.name.strip()
    if data.position is not None:
        area.position = data.position
    db.commit()
    return _out(area, _usage(db, admin.household_id))


@router.delete("/{area_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_area(area_id: uuid.UUID, admin: AdminUser, db: DbSession):
    area = _own(db, admin, area_id)
    used = _usage(db, admin.household_id).get(area.key, 0)
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Bereich wird von {used} Vertragsarten genutzt und kann nicht gelöscht werden",
        )
    db.delete(area)
    db.commit()
