"""User management for administrators (Verwalter)."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.api.deps import AdminUser, DbSession
from app.models import Role, User
from app.services import security

router = APIRouter(prefix="/api/users", tags=["users"])


class UserIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=200)
    role: Role = Role.MEMBER
    password: str = Field(min_length=security.MIN_PASSWORD_LENGTH)


class UserListItem(BaseModel):
    id: str
    email: str
    name: str
    role: Role
    is_active: bool
    has_second_factor: bool


def _item(user: User) -> UserListItem:
    return UserListItem(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role,
        is_active=user.is_active,
        has_second_factor=user.has_second_factor,
    )


@router.get("", response_model=list[UserListItem])
def list_users(admin: AdminUser, db: DbSession):
    users = db.scalars(
        select(User).where(User.household_id == admin.household_id).order_by(User.name)
    )
    return [_item(u) for u in users]


@router.post("", response_model=UserListItem, status_code=status.HTTP_201_CREATED)
def create_user(data: UserIn, admin: AdminUser, db: DbSession):
    email = data.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "E-Mail-Adresse ist bereits vergeben")
    user = User(
        household_id=admin.household_id,
        email=email,
        name=data.name,
        role=data.role,
        password_hash=security.hash_password(data.password),
    )
    db.add(user)
    db.commit()
    return _item(user)
