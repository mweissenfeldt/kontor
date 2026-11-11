"""Check rules: hints on contract terms, not legal advice (SPEC.md, "Prüfregeln").

The rule logic per kind lives here; which rules are active and their
parameters (cut-off dates, exempt areas, wording) are records in the database
so they can be adjusted without a code change.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.domain.deadlines import Notice, NoticeUnit

CONSUMER_AUTO_RENEWAL = "consumer_auto_renewal"


@dataclass(frozen=True)
class CheckRule:
    kind: str
    label: str
    message: str
    params: dict = field(default_factory=dict)
    enabled: bool = True


@dataclass(frozen=True)
class ContractFacts:
    contract_date: date | None
    start: date | None
    renewal_months: int | None
    notice: Notice | None
    area: str | None


def _notice_exceeds_months(notice: Notice, months: int) -> bool:
    """True if the notice period is longer than `months` (4 weeks / 31 days count as 1)."""
    match notice.unit:
        case NoticeUnit.MONTHS:
            return notice.amount > months
        case NoticeUnit.WEEKS:
            return notice.amount > months * 4
        case NoticeUnit.DAYS:
            return notice.amount > months * 31


def _consumer_auto_renewal(rule: CheckRule, facts: ContractFacts) -> bool:
    """BGB § 309 Nr. 9 (since 01.03.2022): tacit renewal only indefinitely, max. 1 month notice."""
    if facts.area in rule.params.get("exempt_areas", []):
        return False
    concluded = facts.contract_date or facts.start
    if concluded is None or concluded < date.fromisoformat(rule.params["since"]):
        return False
    if facts.renewal_months:
        return True
    max_months = rule.params.get("max_notice_months", 1)
    return facts.notice is not None and _notice_exceeds_months(facts.notice, max_months)


_CHECKS: dict[str, Callable[[CheckRule, ContractFacts], bool]] = {
    CONSUMER_AUTO_RENEWAL: _consumer_auto_renewal,
}


def matches(rule: CheckRule, facts: ContractFacts) -> bool:
    """Whether the rule's condition holds for the contract, regardless of `enabled`."""
    check = _CHECKS.get(rule.kind)
    return check is not None and check(rule, facts)


def evaluate(rules: list[CheckRule], facts: ContractFacts) -> list[str]:
    """Messages of all enabled rules that apply to the contract."""
    return [rule.message for rule in rules if rule.enabled and matches(rule, facts)]


# --- parameters --------------------------------------------------------------


class ParamsError(ValueError):
    """Parameters of a rule are incomplete or invalid; message in German for the UI."""


MAX_NOTICE_MONTHS_LIMIT = 24


def _consumer_params(params: dict) -> dict:
    since = params.get("since")
    try:
        date.fromisoformat(since)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ParamsError("Stichtag fehlt oder ist kein gültiges Datum") from None
    try:
        max_months = int(params.get("max_notice_months", 1))
    except (TypeError, ValueError):
        raise ParamsError("Höchste Kündigungsfrist: bitte ganze Monate angeben") from None
    if not 1 <= max_months <= MAX_NOTICE_MONTHS_LIMIT:
        raise ParamsError(f"Höchste Kündigungsfrist: 1 bis {MAX_NOTICE_MONTHS_LIMIT} Monate")
    exempt = params.get("exempt_areas", [])
    if not isinstance(exempt, list) or not all(isinstance(a, str) for a in exempt):
        raise ParamsError("Ausgenommene Bereiche müssen eine Liste von Bereichen sein")
    return {
        "since": since,
        "max_notice_months": max_months,
        "exempt_areas": list(dict.fromkeys(exempt)),
    }


def _areas(params: dict, default: list[str]) -> list[str]:
    areas = params.get("areas", default)
    if not isinstance(areas, list) or not all(isinstance(a, str) for a in areas):
        raise ParamsError("Bereiche müssen eine Liste von Bereichen sein")
    return list(dict.fromkeys(areas))


def _names(params: dict, key: str) -> list[str]:
    names = params.get(key, [])
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ParamsError("Vertragsarten müssen eine Liste von Namen sein")
    return list(dict.fromkeys(n.strip() for n in names))


def _int(params: dict, key: str, default: int, low: int, high: int, label: str) -> int:
    try:
        value = int(params.get(key, default))
    except (TypeError, ValueError):
        raise ParamsError(f"{label}: bitte eine ganze Zahl angeben") from None
    if not low <= value <= high:
        raise ParamsError(f"{label}: {low} bis {high}")
    return value


_PARAMS: dict[str, Callable[[dict], dict]] = {
    CONSUMER_AUTO_RENEWAL: _consumer_params,
    "double_insurance": lambda p: {"types": _names(p, "types")},
    "usage_review": lambda p: {
        "months": _int(p, "months", 12, 1, 60, "Zeitraum in Monaten"),
        "areas": _areas(p, ["leisure"]),
    },
    "price_increase": lambda p: {
        "percent": _int(p, "percent", 10, 1, 100, "Erhöhung in Prozent"),
        "months": _int(p, "months", 12, 1, 60, "Zeitraum in Monaten"),
    },
    "price_above_benchmark": lambda p: {},
}


def check_params(kind: str, params: dict) -> dict:
    """Validated, normalized parameters; unknown kinds keep theirs unchanged."""
    check = _PARAMS.get(kind)
    return check(params) if check else params


def _months(n: int) -> str:
    return "1 Monat" if n == 1 else f"{n} Monate"


def describe(kind: str, params: dict) -> str:
    """When the rule applies, in plain German, with the current parameters."""
    if kind == "double_insurance":
        return (
            "Greift, wenn zwei laufende Verträge einer der gewählten Vertragsarten dasselbe "
            "Objekt oder dieselbe Person absichern (bei Fahrzeugen zählt das Objekt). "
            "Ersparnis: der günstigere Vertrag."
        )
    if kind == "usage_review":
        months = _months(int(params.get("months", 12)))
        return (
            f"Fragt bei laufenden Verträgen der gewählten Bereiche nach, wenn seit {months} "
            "niemand „Behalten“ entschieden hat. Ersparnis: die Jahreskosten."
        )
    if kind == "price_increase":
        return (
            f"Greift, wenn die festen Monatskosten laut Preisverlauf um mehr als "
            f"{int(params.get('percent', 10))} % über dem Stand vor "
            f"{_months(int(params.get('months', 12)))} liegen."
        )
    if kind == "price_above_benchmark":
        return (
            "Greift, wenn Monatskosten oder Arbeitspreis über dem Vergleichswert der "
            "Vertragsart liegen. Vergleichswerte pflegst du unter Stammdaten → Vertragsarten."
        )
    if kind == CONSUMER_AUTO_RENEWAL:
        since = date.fromisoformat(params["since"]).strftime("%d.%m.%Y")
        months = _months(int(params.get("max_notice_months", 1)))
        return (
            f"Greift bei Verträgen, die ab dem {since} geschlossen wurden (sonst ab Beginn) "
            f"und sich um eine feste Zeit verlängern oder eine Kündigungsfrist von mehr als "
            f"{months} haben. Verträge in ausgenommenen Bereichen werden nicht geprüft."
        )
    return ""
