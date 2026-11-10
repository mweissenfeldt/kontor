"""Login with password and mandatory second factor (passkey or TOTP).

Flow: password -> session in state `pending_2fa` (factor exists) or
`enroll_2fa` (no factor yet) -> second factor verified or first factor set up
-> session token is rotated and the session becomes `active`.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.api.deps import SESSION_COOKIE, AnySession, DbSession, session_in
from app.config import get_settings
from app.models import LoginAttempt, Passkey, RecoveryCode, SessionState, User, UserSession
from app.services import security

router = APIRouter(prefix="/api/auth", tags=["auth"])

PendingSession = Annotated[UserSession, Depends(session_in(SessionState.PENDING_2FA))]
EnrollingSession = Annotated[
    UserSession, Depends(session_in(SessionState.ENROLL_2FA, SessionState.ACTIVE))
]


# --- schemas -----------------------------------------------------------------


class LoginIn(BaseModel):
    email: str = Field(max_length=320)  # no format check: unknown and invalid look the same
    password: str


class CodeIn(BaseModel):
    code: str


class CredentialIn(BaseModel):
    credential: dict[str, Any]
    name: str | None = None


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str


class SessionOut(BaseModel):
    state: SessionState
    user: UserOut
    has_totp: bool
    passkey_count: int
    recovery_codes: list[str] | None = None


class TotpSetupOut(BaseModel):
    uri: str
    qr_svg: str


# --- helpers -----------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _session_out(session: UserSession, recovery_codes: list[str] | None = None) -> SessionOut:
    user = session.user
    return SessionOut(
        state=session.state,
        user=UserOut(id=str(user.id), email=user.email, name=user.name, role=user.role),
        has_totp=user.totp_confirmed_at is not None,
        passkey_count=len(user.passkeys),
        recovery_codes=recovery_codes,
    )


def _set_cookie(response: Response, token: str, expires_at: datetime) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        expires=expires_at,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
        path="/",
    )


def _ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _check_rate_limit(db: DbSession, email: str) -> None:
    settings = get_settings()
    since = _now() - timedelta(minutes=settings.login_lock_minutes)
    failures = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.email == email, LoginAttempt.success.is_(False), LoginAttempt.at > since
        )
    )
    if failures >= settings.login_max_failures:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Zu viele Fehlversuche. Bitte in {settings.login_lock_minutes} Minuten "
            "erneut versuchen.",
        )


def _record_attempt(db: DbSession, request: Request, email: str, success: bool) -> None:
    db.add(LoginAttempt(email=email, ip=_ip(request), success=success, at=_now()))
    db.commit()


def _activate(db: DbSession, session: UserSession, response: Response) -> None:
    """Upgrade to a full session with a fresh token (prevents session fixation)."""
    token = security.new_session_token()
    session.token_hash = security.hash_token(token)
    session.state = SessionState.ACTIVE
    session.challenge = None
    session.expires_at = _now() + timedelta(days=get_settings().session_days)
    session.user.last_seen_at = _now()
    db.commit()
    _set_cookie(response, token, session.expires_at)


def _issue_recovery_codes(db: DbSession, user: User) -> list[str]:
    for old in db.scalars(select(RecoveryCode).where(RecoveryCode.user_id == user.id)):
        db.delete(old)
    codes = security.new_recovery_codes()
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=security.hash_password(code)))
    return codes


def _after_enrollment(db: DbSession, session: UserSession, response: Response) -> list[str] | None:
    """First factor ever: hand out recovery codes once and activate the session."""
    codes = None
    if session.state == SessionState.ENROLL_2FA:
        codes = _issue_recovery_codes(db, session.user)
        _activate(db, session, response)
    else:
        db.commit()
    return codes


def _verify_failed(db: DbSession, request: Request, user: User, message: str) -> HTTPException:
    _record_attempt(db, request, user.email, success=False)
    return HTTPException(status.HTTP_400_BAD_REQUEST, message)


# --- password step -------------------------------------------------------------


@router.post("/login", response_model=SessionOut)
def login(data: LoginIn, request: Request, response: Response, db: DbSession):
    email = data.email.lower()
    _check_rate_limit(db, email)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    valid = security.verify_password(
        user.password_hash if user else security.DUMMY_PASSWORD_HASH, data.password
    )
    if not user or not valid or not user.is_active:
        _record_attempt(db, request, email, success=False)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-Mail oder Passwort falsch")

    settings = get_settings()
    token = security.new_session_token()
    session = UserSession(
        user_id=user.id,
        user=user,
        token_hash=security.hash_token(token),
        state=SessionState.PENDING_2FA if user.has_second_factor else SessionState.ENROLL_2FA,
        created_at=_now(),
        expires_at=_now() + timedelta(minutes=settings.pending_session_minutes),
        user_agent=(request.headers.get("user-agent") or "")[:500],
    )
    db.add(session)
    db.commit()
    _set_cookie(response, token, session.expires_at)
    return _session_out(session)


@router.get("/me", response_model=SessionOut)
def me(session: AnySession):
    return _session_out(session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: AnySession, response: Response, db: DbSession):
    db.delete(session)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


# --- second factor: verify -----------------------------------------------------


@router.post("/totp/verify", response_model=SessionOut)
def totp_verify(
    data: CodeIn, session: PendingSession, request: Request, response: Response, db: DbSession
):
    user = session.user
    _check_rate_limit(db, user.email)
    if not user.totp_confirmed_at or not security.verify_totp(user.totp_secret, data.code):
        raise _verify_failed(db, request, user, "Code ungültig")
    _record_attempt(db, request, user.email, success=True)
    _activate(db, session, response)
    return _session_out(session)


@router.post("/recovery/verify", response_model=SessionOut)
def recovery_verify(
    data: CodeIn, session: PendingSession, request: Request, response: Response, db: DbSession
):
    user = session.user
    _check_rate_limit(db, user.email)
    code = security.normalize_recovery_code(data.code)
    unused = db.scalars(
        select(RecoveryCode).where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None))
    )
    match = next((rc for rc in unused if security.verify_password(rc.code_hash, code)), None)
    if match is None:
        raise _verify_failed(db, request, user, "Wiederherstellungscode ungültig")
    match.used_at = _now()
    _record_attempt(db, request, user.email, success=True)
    _activate(db, session, response)
    return _session_out(session)


@router.post("/passkey/login/options")
def passkey_login_options(session: PendingSession, db: DbSession):
    settings = get_settings()
    options = generate_authentication_options(
        rp_id=settings.rp_id,
        allow_credentials=[
            PublicKeyCredentialDescriptor(id=pk.credential_id) for pk in session.user.passkeys
        ],
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    session.challenge = options.challenge
    db.commit()
    return json.loads(options_to_json(options))


@router.post("/passkey/login/verify", response_model=SessionOut)
def passkey_login_verify(
    data: CredentialIn, session: PendingSession, request: Request, response: Response, db: DbSession
):
    user = session.user
    _check_rate_limit(db, user.email)
    raw_id = _credential_id(data.credential)
    passkey = next((pk for pk in user.passkeys if pk.credential_id == raw_id), None)
    if passkey is None or session.challenge is None:
        raise _verify_failed(db, request, user, "Passkey unbekannt")
    settings = get_settings()
    try:
        verified = verify_authentication_response(
            credential=data.credential,
            expected_challenge=session.challenge,
            expected_rp_id=settings.rp_id,
            expected_origin=settings.origin,
            credential_public_key=passkey.public_key,
            credential_current_sign_count=passkey.sign_count,
        )
    except WebAuthnException as exc:
        raise _verify_failed(db, request, user, "Passkey-Prüfung fehlgeschlagen") from exc
    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = _now()
    _record_attempt(db, request, user.email, success=True)
    _activate(db, session, response)
    return _session_out(session)


def _credential_id(credential: dict[str, Any]) -> bytes:
    try:
        return base64url_to_bytes(credential.get("rawId", ""))
    except ValueError:
        return b""


# --- second factor: set up -------------------------------------------------------


@router.post("/totp/setup", response_model=TotpSetupOut)
def totp_setup(session: EnrollingSession, db: DbSession):
    user = session.user
    if user.totp_confirmed_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "Authenticator-App ist bereits eingerichtet")
    user.totp_secret = security.new_totp_secret()
    db.commit()
    uri = security.totp_uri(user.totp_secret, user.email, get_settings().rp_name)
    return TotpSetupOut(uri=uri, qr_svg=security.totp_qr_svg(uri))


@router.post("/totp/confirm", response_model=SessionOut)
def totp_confirm(data: CodeIn, session: EnrollingSession, response: Response, db: DbSession):
    user = session.user
    if not user.totp_secret or user.totp_confirmed_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "Keine Einrichtung offen")
    if not security.verify_totp(user.totp_secret, data.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code ungültig")
    user.totp_confirmed_at = _now()
    codes = _after_enrollment(db, session, response)
    return _session_out(session, codes)


@router.post("/passkey/register/options")
def passkey_register_options(session: EnrollingSession, db: DbSession):
    settings = get_settings()
    user = session.user
    options = generate_registration_options(
        rp_id=settings.rp_id,
        rp_name=settings.rp_name,
        user_id=user.id.bytes,
        user_name=user.email,
        user_display_name=user.name,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=pk.credential_id) for pk in user.passkeys
        ],
    )
    session.challenge = options.challenge
    db.commit()
    return json.loads(options_to_json(options))


@router.post("/passkey/register/verify", response_model=SessionOut)
def passkey_register_verify(
    data: CredentialIn, session: EnrollingSession, response: Response, db: DbSession
):
    if session.challenge is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Keine Einrichtung offen")
    settings = get_settings()
    try:
        verified = verify_registration_response(
            credential=data.credential,
            expected_challenge=session.challenge,
            expected_rp_id=settings.rp_id,
            expected_origin=settings.origin,
        )
    except WebAuthnException as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Passkey-Prüfung fehlgeschlagen") from exc
    session.user.passkeys.append(
        Passkey(
            credential_id=verified.credential_id,
            public_key=verified.credential_public_key,
            sign_count=verified.sign_count,
            name=(data.name or "Passkey")[:100],
            transports=data.credential.get("response", {}).get("transports", []),
        )
    )
    session.challenge = None
    codes = _after_enrollment(db, session, response)
    return _session_out(session, codes)
