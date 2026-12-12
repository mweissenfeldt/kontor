"""Read-only MCP server for Claude (SPEC 7.7, decision Marco 17.11.2026).

Mounted at `/api/mcp` (Streamable HTTP, stateless, JSON responses). Clients
authenticate with `Authorization: Bearer <device token>` (see `app/api/mcp_tokens.py`).
The token acts as its user: every tool goes through the same API functions as the
app, so visibility rules (roles, private contracts) apply unchanged.

Deliberately read-only and without bank data: contracts, deadlines and costs only.
No bookings, no mandate references, no provider bank details.
"""

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import anyio
from fastapi import FastAPI, HTTPException
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api import contracts as contracts_api
from app.api import payments as payments_api
from app.api import planning as planning_api
from app.config import get_settings
from app.db import get_db
from app.models import ApiToken, User
from app.models.contracts import ContractStatus, DeadlineStatus
from app.services import security
from app.services.sync import KIND_TEXT

PATH = "/api/mcp"
USER_KEY = "kontor_user_id"
MAX_RESULTS = 200

INSTRUCTIONS = (
    "Kontor ist der Vertragsmanager eines Privathaushalts. Die Werkzeuge lesen nur: "
    "Verträge, Kündigungsfristen, Termine und Kosten. Beträge in Euro, Daten im ISO-Format. "
    "Fristen sind berechnete Hinweise, keine Rechtsauskunft; die Regel steht jeweils dabei."
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

STATUS_TEXT = {
    "draft": "Entwurf",
    "active": "läuft",
    "cancelled": "gekündigt",
    "ended": "beendet",
}
DECISION_TEXT = {"keep": "behalten", "cancel": "kündigen", "later": "später entscheiden"}
LIGHT_TEXT = {"red": "rot", "yellow": "gelb", "green": "grün", "grey": "grau"}


# --- database and user ---------------------------------------------------------


class _Binding:
    app: FastAPI | None = None


_binding = _Binding()


@contextmanager
def _session() -> Iterator[Session]:
    """A database session, honouring FastAPI dependency overrides (tests)."""
    factory: Callable[[], Any] = get_db
    if _binding.app is not None:
        factory = _binding.app.dependency_overrides.get(get_db, get_db)
    result = factory()
    if isinstance(result, Session):
        yield result
        return
    try:
        yield next(result)
    finally:
        result.close()


def authenticate(db: Session, token: str) -> User | None:
    """User behind a device token; records the last use."""
    if not token:
        return None
    record = db.scalar(select(ApiToken).where(ApiToken.token_hash == security.hash_token(token)))
    if record is None or not record.user.is_active:
        return None
    record.last_used_at = datetime.now(UTC)
    db.commit()
    return record.user


def _user_id(ctx: Context) -> uuid.UUID:
    request = ctx.request_context.request
    state = getattr(request, "scope", {}).get("state", {}) if request is not None else {}
    user_id = state.get(USER_KEY)
    if user_id is None:
        raise ToolError("Nicht angemeldet")
    return user_id


def _run(ctx: Context, fn: Callable[[Session, User], Any]) -> Any:
    user_id = _user_id(ctx)
    with _session() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            raise ToolError("Nicht angemeldet")
        try:
            return fn(db, user)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc


# --- formatting ------------------------------------------------------------------


def _money(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _url(contract_id: uuid.UUID | str) -> str:
    return f"{get_settings().origin.rstrip('/')}/vertraege/{contract_id}"


def _summary(c: contracts_api.ContractOut) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "titel": c.title,
        "anbieter": c.provider_name,
        "vertragsart": c.contract_type_name,
        "bereich": c.area,
        "vertragsnehmer": c.holder_name,
        "status": STATUS_TEXT.get(c.status, c.status),
        "kosten_pro_monat": _money(c.monthly_cost),
        "letzter_kuendigungstag": c.deadline.last_cancellation_day,
        "laufzeitende": c.deadline.term_end,
        "ampel": LIGHT_TEXT.get(c.deadline.traffic_light, c.deadline.traffic_light),
        "entscheidung": DECISION_TEXT.get(c.decision.decision) if c.decision else None,
        "link": _url(c.id),
    }


def _detail(c: contracts_api.ContractOut, persons: dict[uuid.UUID, str]) -> dict[str, Any]:
    notice = (
        f"{c.notice_amount} {c.notice_unit} ({c.notice_basis})"
        if c.notice_amount and c.notice_unit
        else None
    )
    return _summary(c) | {
        "vertragsnummer": c.contract_number,
        "kundennummer": c.customer_number,
        "beginn": c.start_date,
        "vertragsdatum": c.contract_date,
        "mindestlaufzeit_monate": c.min_term_months,
        "verlaengerung_monate": c.renewal_months,
        "kuendigungsfrist": notice,
        "gekuendigt_zum": c.cancelled_to,
        "kuendigung_gesendet_am": c.cancellation_sent_on,
        "kuendigung_bestaetigt_am": c.cancellation_confirmed_on,
        "frist": {
            "regel": c.deadline.rule,
            "tage_bis_kuendigungstag": c.deadline.days_left,
            "nicht_kuendbar": c.deadline.not_cancellable,
            "beginn_angenommen": c.deadline.assumed_start,
        },
        "kosten_bei_nichthandeln": _money(c.cost_of_inaction),
        "zahlweise_monate": c.payment_frequency_months,
        "naechste_zahlung": {"faellig": c.next_payment_due, "betrag": _money(c.next_payment_amount)}
        if c.next_payment_due
        else None,
        "preise": [
            {"gueltig_ab": p.valid_from, "betrag": _money(p.amount), "art": p.kind}
            for p in c.prices
        ],
        "beteiligte": [{"person": persons.get(p.person_id), "rolle": p.role} for p in c.parties],
        "entscheidung_details": {
            "entscheidung": DECISION_TEXT.get(c.decision.decision),
            "am": c.decision.decided_on,
            "notiz": c.decision.note,
            "wiedervorlage": c.decision.follow_up_on,
        }
        if c.decision
        else None,
        "hinweise": c.hints,
        "sparhinweise": [
            {"hinweis": o.label, "detail": o.detail, "ersparnis_pro_jahr": _money(o.saving)}
            for o in c.optimizations
        ],
        "zusatzfelder": c.custom_fields,
        "notizen": c.notes,
    }


def _jsonable(value: Any) -> Any:
    """Dates and decimals as JSON (structured tool output)."""
    return json.loads(json.dumps(value, default=str))


# --- tools -----------------------------------------------------------------------

server = MCPServer(name="kontor", title="Kontor", instructions=INSTRUCTIONS, version="1")


def _contains(text: str | None, needle: str) -> bool:
    return bool(text) and needle in text.lower()


def search_contracts_for(
    db: Session,
    user: User,
    query: str | None = None,
    status: str | None = "active",
    area: str | None = None,
    person: str | None = None,
) -> list[dict[str, Any]]:
    try:
        wanted = ContractStatus(status) if status else None
    except ValueError as exc:
        raise ToolError("Status unbekannt: draft, active, cancelled oder ended") from exc
    found = contracts_api.list_contracts(
        user=user,
        db=db,
        person_id=None,
        contract_type_id=None,
        area=None,
        contract_status=wanted,
    )
    needle = (query or "").strip().lower()
    if needle:
        found = [
            c
            for c in found
            if any(
                _contains(v, needle)
                for v in (
                    c.title,
                    c.provider_name,
                    c.contract_type_name,
                    c.contract_number,
                    c.customer_number,
                    c.notes,
                )
            )
        ]
    if area:
        found = [c for c in found if _contains(c.area, area.strip().lower())]
    if person:
        found = [c for c in found if _contains(c.holder_name, person.strip().lower())]
    return [_summary(c) for c in found[:MAX_RESULTS]]


@server.tool(annotations=READ_ONLY, structured_output=True)
async def search_contracts(
    ctx: Context,
    query: str | None = None,
    status: str | None = "active",
    area: str | None = None,
    person: str | None = None,
) -> dict[str, Any]:
    """Verträge suchen und auflisten.

    query: Suchtext in Titel, Anbieter, Vertragsart, Vertrags-/Kundennummer und Notizen.
    status: active (Standard), cancelled, ended, draft; leer = alle.
    area: Bereich, z. B. Energie, Absicherung, Wohnen, Mobilität.
    person: Name des Vertragsnehmers (Teil reicht).
    Liefert je Vertrag Kosten pro Monat, letzten Kündigungstag, Ampel und Link.
    """

    def work(db: Session, user: User):
        found = search_contracts_for(db, user, query, status, area, person)
        return {"anzahl": len(found), "vertraege": found}

    return _jsonable(await anyio.to_thread.run_sync(_run, ctx, work))


def contract_details_for(db: Session, user: User, contract_id: str) -> dict[str, Any]:
    try:
        cid = uuid.UUID(contract_id)
    except ValueError as exc:
        raise ToolError("Ungültige Vertrags-ID") from exc
    contract = contracts_api.get_contract(contract_id=cid, user=user, db=db)
    ctx = contracts_api.Context(db, user)
    return _detail(contract, ctx.persons)


@server.tool(annotations=READ_ONLY, structured_output=True)
async def get_contract(ctx: Context, contract_id: str) -> dict[str, Any]:
    """Alle Angaben zu einem Vertrag: Laufzeit, Kündigungsfrist mit Regel, Preise,
    nächste Zahlung, Entscheidung, Hinweise, Zusatzfelder. contract_id aus search_contracts."""
    return _jsonable(
        await anyio.to_thread.run_sync(
            _run, ctx, lambda db, user: contract_details_for(db, user, contract_id)
        )
    )


def deadlines_for(db: Session, user: User, days_ahead: int = 90) -> list[dict[str, Any]]:
    days = max(1, min(days_ahead, 3 * 365))
    today = date.today()
    items = planning_api.list_deadlines(
        user=user,
        db=db,
        deadline_status=DeadlineStatus.OPEN,
        until=today + timedelta(days=days),
    )
    return [
        {
            "datum": d.due_date,
            "tage": (d.due_date - today).days,
            "art": KIND_TEXT.get(d.kind, d.kind),
            "vertrag": d.contract_title,
            "vertrag_id": str(d.contract_id),
            "regel": d.rule,
            "berechnet": d.is_calculated,
            "link": _url(d.contract_id),
        }
        for d in items
        if d.due_date >= today
    ][:MAX_RESULTS]


@server.tool(annotations=READ_ONLY, structured_output=True)
async def list_deadlines(ctx: Context, days_ahead: int = 90) -> dict[str, Any]:
    """Offene Fristen und Termine der nächsten Tage, früheste zuerst: letzte
    Kündigungstage, Sonderkündigung, Preisgarantie-Ende, Wartung, Wiedervorlagen.
    days_ahead: Zeitraum in Tagen ab heute (Standard 90, höchstens 1095)."""

    def work(db: Session, user: User):
        items = deadlines_for(db, user, days_ahead)
        return {"heute": date.today(), "anzahl": len(items), "fristen": items}

    return _jsonable(await anyio.to_thread.run_sync(_run, ctx, work))


def costs_for(db: Session, user: User, months: int = 12) -> dict[str, Any]:
    months = max(1, min(months, 36))
    running = contracts_api.list_contracts(
        user=user,
        db=db,
        person_id=None,
        contract_type_id=None,
        area=None,
        contract_status=ContractStatus.ACTIVE,
    )
    per_area: dict[str, Decimal] = {}
    total = Decimal(0)
    without_price = 0
    for c in running:
        if c.monthly_cost is None:
            without_price += 1
            continue
        total += c.monthly_cost
        key = c.area or "ohne Bereich"
        per_area[key] = per_area.get(key, Decimal(0)) + c.monthly_cost
    forecast = payments_api.payment_forecast(user=user, db=db, months=months)
    return {
        "laufende_vertraege": len(running),
        "ohne_preis": without_price,
        "kosten_pro_monat": _money(total),
        "kosten_pro_jahr": _money(total * 12),
        "nach_bereich_pro_monat": {
            k: _money(v) for k, v in sorted(per_area.items(), key=lambda kv: -kv[1])
        },
        "zahlungsplan": [
            {
                "monat": m.month,
                "summe": _money(m.total),
                "groesste_zahlungen": [
                    {"vertrag": p.title, "faellig": p.due, "betrag": _money(p.amount)}
                    for p in m.payments[:5]
                ],
            }
            for m in forecast.months
        ],
        "zahlungsplan_summe": _money(forecast.total),
    }


@server.tool(annotations=READ_ONLY, structured_output=True)
async def cost_overview(ctx: Context, months: int = 12) -> dict[str, Any]:
    """Kostenübersicht: laufende Verträge, Kosten pro Monat und Jahr, nach Bereich,
    dazu der Zahlungsplan je Monat mit den größten Zahlungen.
    months: Monate im Zahlungsplan ab dem laufenden Monat (Standard 12, höchstens 36)."""
    return _jsonable(
        await anyio.to_thread.run_sync(_run, ctx, lambda db, user: costs_for(db, user, months))
    )


# --- HTTP ----------------------------------------------------------------------------


async def _reply(send: Send, status: int, detail: str, headers: list | None = None) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), *(headers or [])],
        }
    )
    await send({"type": "http.response.body", "body": body})


class McpEndpoint:
    """ASGI app at /api/mcp: checks the device token, then hands over to the SDK.

    The SDK app (and its session manager) is rebuilt for every application
    lifespan, because a session manager can run only once.
    """

    def __init__(self) -> None:
        self._inner: ASGIApp | None = None

    def new_app(self):
        """Fresh SDK app; returns its session manager to run in the lifespan."""
        settings = get_settings()
        host = settings.origin.split("://", 1)[-1].rstrip("/")
        self._inner = server.streamable_http_app(
            streamable_http_path="/",
            stateless_http=True,
            json_response=True,
            transport_security=TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=[host, "localhost", "localhost:*", "backend:8000"],
                allowed_origins=[settings.origin.rstrip("/")],
            ),
        )
        return server.session_manager

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        if self._inner is None:
            await _reply(send, 503, "MCP-Server nicht bereit")
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        given = headers.get("authorization", "")
        token = given[7:].strip() if given.lower().startswith("bearer ") else ""

        def check() -> uuid.UUID | None:
            with _session() as db:
                user = authenticate(db, token)
                return user.id if user else None

        user_id = await anyio.to_thread.run_sync(check)
        if user_id is None:
            await _reply(
                send, 401, "Ungültiger Zugang", [(b"www-authenticate", b'Bearer realm="kontor"')]
            )
            return
        scope = dict(scope)
        scope["state"] = {**scope.get("state", {}), USER_KEY: user_id}
        scope["path"] = "/"
        scope["raw_path"] = b"/"
        scope["root_path"] = ""
        await self._inner(scope, receive, send)


endpoint = McpEndpoint()


def mount(app: FastAPI) -> None:
    _binding.app = app
    # Exact path first: a mount alone answers /api/mcp with a 307 to /api/mcp/,
    # which MCP clients may not follow for POST requests.
    app.router.routes.append(Route(PATH, endpoint))
    app.mount(PATH, endpoint)
