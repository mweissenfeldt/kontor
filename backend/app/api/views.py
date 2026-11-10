"""Saved views of the contract table (filters, grouping, columns), per user."""

import json
import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models import SavedView

router = APIRouter(prefix="/api/views", tags=["views"])


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    config: dict

    @field_validator("config")
    @classmethod
    def _small(cls, value: dict) -> dict:
        if len(json.dumps(value)) > 10_000:
            raise ValueError("Ansicht ist zu groß")
        return value


class ViewOut(ViewIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


def _own(db: DbSession, user, view_id: uuid.UUID) -> SavedView:
    view = db.get(SavedView, view_id)
    if view is None or view.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ansicht nicht gefunden")
    return view


@router.get("", response_model=list[ViewOut])
def list_views(user: CurrentUser, db: DbSession):
    return db.scalars(
        select(SavedView).where(SavedView.user_id == user.id).order_by(SavedView.name)
    ).all()


@router.post("", response_model=ViewOut, status_code=status.HTTP_201_CREATED)
def save_view(data: ViewIn, user: CurrentUser, db: DbSession):
    """Create a view, or overwrite the one with the same name."""
    view = db.scalar(
        select(SavedView).where(SavedView.user_id == user.id, SavedView.name == data.name)
    )
    if view is None:
        view = SavedView(user_id=user.id, name=data.name)
        db.add(view)
    view.config = data.config
    db.commit()
    return view


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_view(view_id: uuid.UUID, user: CurrentUser, db: DbSession):
    db.delete(_own(db, user, view_id))
    db.commit()
