"""Wallos: read an export, find subscriptions missing in Kontor, propose contracts.

Wallos exports subscriptions as JSON (`{"subscriptions": [...]}`) or CSV with
the same column names ("Name", "Payment Cycle", "Price", "Notes", ...).

`propose` turns one subscription into a contract suggestion: provider, contract
type, persons, numbers from the notes, payment and price. The rules are
heuristics for typical German household contracts; every suggestion is shown
to the user before anything is saved (ADR-002).
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from difflib import SequenceMatcher

_PER_YEAR = {"Daily": 365, "Weekly": 52, "Monthly": 12, "Yearly": 1}
_PLURAL = {"Days": "Daily", "Weeks": "Weekly", "Months": "Monthly", "Years": "Yearly"}


class WallosFormatError(ValueError):
    pass


@dataclass(frozen=True)
class WallosItem:
    name: str
    price: Decimal
    currency: str
    per_year: Decimal
    category: str | None = None
    next_payment: str | None = None
    active: bool = True
    payment_method: str | None = None
    paid_by: str | None = None
    notes: str | None = None
    url: str | None = None
    cancellation_date: date | None = None

    @property
    def interval_months(self) -> Decimal:
        return Decimal(12) / self.per_year

    @property
    def monthly_cost(self) -> Decimal:
        return (self.price * self.per_year / 12).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass(frozen=True)
class ExistingContract:
    id: str
    title: str
    contract_number: str | None = None


@dataclass(frozen=True)
class ComparisonResult:
    item: WallosItem
    contract_id: str | None


@dataclass
class Proposal:
    title: str
    provider_name: str | None
    contract_type_name: str
    person_hints: list[str]
    contract_number: str | None
    customer_number: str | None
    payment_method: str | None
    payment_frequency_months: int
    price: Decimal
    interval_months: int
    price_kind: str
    notes: str | None
    portal_url: str | None
    custom_fields: dict[str, object] = field(default_factory=dict)


# --- parsing ----------------------------------------------------------------------


def _per_year(cycle: str) -> Decimal:
    cycle = cycle.strip()
    if cycle in _PER_YEAR:
        return Decimal(_PER_YEAR[cycle])
    match = re.fullmatch(r"Every (\d+) (Days|Weeks|Months|Years)", cycle)
    if not match:
        raise WallosFormatError(f"Unbekannter Zahlungsrhythmus: {cycle}")
    return Decimal(_PER_YEAR[_PLURAL[match.group(2)]]) / int(match.group(1))


def _price(raw: str) -> tuple[Decimal, str]:
    match = re.fullmatch(r"\s*([^\d\-.,]*)\s*([\d.,]+)\s*", raw or "")
    if not match:
        raise WallosFormatError(f"Unbekanntes Preisformat: {raw}")
    try:
        return Decimal(match.group(2).replace(",", ".")), match.group(1).strip()
    except InvalidOperation as exc:
        raise WallosFormatError(f"Unbekanntes Preisformat: {raw}") from exc


def _date(raw: str | None) -> date | None:
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def _rows(content: str, filename: str) -> list[dict]:
    if filename.lower().endswith(".csv"):
        return list(csv.DictReader(io.StringIO(content)))
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise WallosFormatError("Datei ist kein Wallos-Export (JSON oder CSV)") from exc
    if not isinstance(data, dict) or not isinstance(data.get("subscriptions"), list):
        raise WallosFormatError("Datei ist kein Wallos-Export (Feld „subscriptions“ fehlt)")
    return data["subscriptions"]


def _text(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None


def parse_export(content: str, filename: str) -> list[WallosItem]:
    items = []
    for row in _rows(content, filename):
        if not row.get("Name"):
            raise WallosFormatError("Datei ist kein Wallos-Export (Spalte „Name“ fehlt)")
        price, currency = _price(row.get("Price", ""))
        items.append(
            WallosItem(
                name=row["Name"].strip(),
                price=price,
                currency=currency,
                per_year=_per_year(row.get("Payment Cycle") or "Monthly"),
                category=_text(row.get("Category")),
                next_payment=_text(row.get("Next Payment")),
                active=row.get("Active", "Yes") != "No",
                payment_method=_text(row.get("Payment Method")),
                paid_by=_text(row.get("Paid By")),
                notes=_text(row.get("Notes")),
                url=_text(row.get("URL")),
                cancellation_date=_date(row.get("Cancellation Date")),
            )
        )
    return items


# --- proposals ------------------------------------------------------------------------

_SEPARATORS = re.compile(r"\s+[–—|-]\s+")
_PRODUCT_TERMS = (
    "versicherung",
    "kfz",
    "haftpflicht",
    "rechtsschutz",
    "mobilfunk",
    "festnetz",
    "internet",
    "strom",
    "gas",
    "lebens",
)

# Ordered: the first matching rule wins (e.g. tax before vehicle insurance).
_TYPE_RULES: list[tuple[str, str]] = [
    (r"steuer|rundfunk|gebühr", "Sonstiges"),
    (r"haftpflicht", "Haftpflicht"),
    (r"rechtsschutz", "Rechtsschutz"),
    (r"zahnzusatz|krankenzusatz|brille", "Krankenzusatzversicherung"),
    (r"hausrat", "Hausrat"),
    (r"wohngebäude", "Wohngebäude"),
    (r"kfz-versicherung|kfz.*versicherung|versicherung.*kfz", "Kfz-Versicherung"),
    (r"finanzierung|leasing|darlehen|kredit", "Leasing/Finanzierung"),
    (r"\bbu\b|berufsunfähig", "Berufsunfähigkeit"),
    (r"\b(flv|rlv)\b|lebensversicherung|risikoleben", "Lebensversicherung"),
    (r"rentenversicherung|\brente\b", "Rentenversicherung"),
    (r"fernwärme", "Fernwärme"),
    (r"strom", "Strom"),
    (r"\bgas\b", "Gas"),
    (r"mobilfunk|handy", "Mobilfunk"),
    (r"internet|festnetz|dsl|glasfaser", "Internet"),
    (
        r"entertainment|streaming|\babo\b|-abo\b|mitglied|e\.v\.|patenschaft|flatrate|"
        r"prime|netflix|spotify|software|verein|hosting",
        "Abo/Mitgliedschaft",
    ),
]

_VALUE = r"\s*:?\s*((?:[A-Za-z]*\d[\w./-]*)(?: [A-Za-z]*\d[\w./-]*)*)"
_CONTRACT_NO = re.compile(
    r"(?:Vertrags-/Kundennummer|Vertrags-?Nr\.?|Vers\.-Nr\.?|Versicherungs-?Nr\.?|"
    r"Mitglieds-?nr\.?|Mitglieds-?Nr\.?|Beitragsnummer|Vertragskonto|Objekt-Nr\.?|PID|"
    r"Kassenzeichen)" + _VALUE,
    re.IGNORECASE,
)
_CUSTOMER_NO = re.compile(
    r"(?<![/\w-])(?:Kd\.-Nr\.?|Kd\.|Kundennummer|Kunden-?Nr\.?)" + _VALUE, re.IGNORECASE
)
_PLATE = re.compile(r"\b([A-ZÄÖÜ]{1,3}-[A-Z]{1,2} ?\d{1,4}[EH]?)\b")


def _provider(name: str) -> str:
    """Company part of the name: before a separator, cut at the first product term."""
    base = _SEPARATORS.split(name, maxsplit=1)[0]
    words = re.sub(r"\s*\(.*?\)", "", base).split()
    for index, word in enumerate(words[1:], start=1):
        if any(term in word.lower() for term in _PRODUCT_TERMS):
            return " ".join(words[:index])
    return " ".join(words)


def _contract_type(item: WallosItem) -> str:
    text = f"{item.name} {item.category or ''}".lower()
    return next((t for pattern, t in _TYPE_RULES if re.search(pattern, text)), "Sonstiges")


def _number(pattern: re.Pattern, text: str | None) -> str | None:
    match = pattern.search(text or "")
    return match.group(1).rstrip(".,/-") if match else None


def _person_hints(item: WallosItem, known_names: set[str]) -> list[str]:
    hints = [n for n in sorted(known_names) if re.search(rf"\b{re.escape(n)}\b", item.name)]
    if item.paid_by:
        payer = re.split(r"[_\s]", item.paid_by)[0]
        if payer and payer not in hints:
            hints.append(payer)
    return hints


def _payment_method(raw: str | None) -> str | None:
    if raw and raw.upper() == "SEPA":
        return "Lastschrift (SEPA)"
    return raw


def propose(item: WallosItem, known_names: set[str]) -> Proposal:
    """Contract suggestion for one subscription; `known_names` are first names of persons."""
    contract_type = _contract_type(item)
    interval = item.interval_months
    if interval == interval.to_integral_value():
        price, interval_months = item.price, int(interval)
    else:  # weekly or daily: store the monthly equivalent
        price, interval_months = item.monthly_cost, 1

    notes = [item.notes] if item.notes else []
    if item.cancellation_date:
        notes.append(f"Kündigung laut Wallos bis {item.cancellation_date:%d.%m.%Y}")

    custom: dict[str, object] = {}
    plate = _PLATE.search(item.name)
    if contract_type == "Kfz-Versicherung" and plate:
        custom["plate"] = plate.group(1)

    return Proposal(
        title=item.name,
        provider_name=_provider(item.name),
        contract_type_name=contract_type,
        person_hints=_person_hints(item, known_names),
        contract_number=_number(_CONTRACT_NO, item.notes),
        customer_number=_number(_CUSTOMER_NO, item.notes),
        payment_method=_payment_method(item.payment_method),
        payment_frequency_months=interval_months,
        price=price,
        interval_months=interval_months,
        price_kind="installment" if "abschlag" in item.name.lower() else "premium",
        notes="\n".join(notes) or None,
        portal_url=item.url,
        custom_fields=custom,
    )


# --- comparison ------------------------------------------------------------------------


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]+", " ", text.lower()).strip()


def _same_title(a: str, b: str) -> bool:
    a, b = _normalize(a), _normalize(b)
    if a == b:
        return True
    shorter, longer = sorted((a, b), key=len)
    if len(shorter) >= 5 and re.search(rf"\b{re.escape(shorter)}\b", longer):
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.9


def _same_number(a: str | None, b: str | None) -> bool:
    return bool(a and b) and re.sub(r"\s", "", a) == re.sub(r"\s", "", b)


def compare(items: list[WallosItem], contracts: list[ExistingContract]) -> list[ComparisonResult]:
    """Match active subscriptions to contracts by contract number or (nearly) equal title."""
    results = []
    for item in items:
        if not item.active:
            continue
        number = _number(_CONTRACT_NO, item.notes)
        match = next(
            (c for c in contracts if _same_number(number, c.contract_number)), None
        ) or next((c for c in contracts if _same_title(item.name, c.title)), None)
        results.append(ComparisonResult(item, match.id if match else None))
    return results
