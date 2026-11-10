from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Role, SessionState, User, UserSession
from app.services.security import hash_token

SESSION_COOKIE = "kontor_session"

DbSession = Annotated[Session, Depends(get_db)]


def get_user_session(request: Request, db: DbSession) -> UserSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nicht angemeldet")
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None or session.expires_at <= datetime.now(UTC) or not session.user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sitzung abgelaufen")
    return session


AnySession = Annotated[UserSession, Depends(get_user_session)]


def session_in(*states: SessionState) -> Callable[[UserSession], UserSession]:
    def dependency(session: AnySession) -> UserSession:
        if session.state not in states:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Schritt nicht erlaubt")
        return session

    return dependency


def get_current_user(session: Annotated[UserSession, Depends(session_in(SessionState.ACTIVE))]):
    return session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: Role) -> Callable[[User], User]:
    def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
