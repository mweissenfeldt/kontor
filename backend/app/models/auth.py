"""Household, users and everything needed for login with mandatory 2FA."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, HouseholdMixin, IdMixin, TimestampMixin


def str_enum(enum_cls: type[StrEnum]) -> Enum:
    """Store enums as plain strings so new values need no type migration."""
    return Enum(
        enum_cls, native_enum=False, length=32, values_callable=lambda e: [m.value for m in e]
    )


class Role(StrEnum):
    ADMIN = "admin"  # Verwalter
    MEMBER = "member"  # Mitglied
    RESTRICTED = "restricted"  # Eingeschränkt


class Household(IdMixin, TimestampMixin, Base):
    __tablename__ = "household"

    name: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    sender_address: Mapped[str | None] = mapped_column(Text)
    # Free text for the emergency overview: where folders, access and documents are.
    emergency_notes: Mapped[str | None] = mapped_column(Text)


class User(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "user_account"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(str_enum(Role), default=Role.MEMBER)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    oidc_subject: Mapped[str | None] = mapped_column(String(255), unique=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Changes by others after this point are shown on the start page.
    activity_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    passkeys: Mapped[list["Passkey"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def has_second_factor(self) -> bool:
        return self.totp_confirmed_at is not None or bool(self.passkeys)


class Passkey(IdMixin, TimestampMixin, Base):
    __tablename__ = "passkey"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(100), default="Passkey")
    transports: Mapped[list[str]] = mapped_column(JSONB, default=list)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="passkeys")


class RecoveryCode(IdMixin, Base):
    __tablename__ = "recovery_code"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(255))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessionState(StrEnum):
    PENDING_2FA = "pending_2fa"  # password ok, second factor outstanding
    ENROLL_2FA = "enroll_2fa"  # password ok, no second factor set up yet
    ACTIVE = "active"


class UserSession(IdMixin, Base):
    __tablename__ = "user_session"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    state: Mapped[SessionState] = mapped_column(str_enum(SessionState))
    # Pending WebAuthn challenge for this session (registration or login).
    challenge: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    user_agent: Mapped[str | None] = mapped_column(String(500))

    user: Mapped[User] = relationship()


class LoginAttempt(IdMixin, Base):
    __tablename__ = "login_attempt"

    email: Mapped[str] = mapped_column(String(320), index=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    success: Mapped[bool] = mapped_column(Boolean)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ApiToken(IdMixin, Base):
    """Device token for read-only machine access (MCP server for Claude, SPEC 7.7).

    One token per device; only the hash is stored. The token acts as its user, so
    the same visibility rules apply as in the app.
    """

    __tablename__ = "api_token"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
