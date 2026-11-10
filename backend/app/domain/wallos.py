"""Wallos comparison: read a Wallos export and find subscriptions missing in Kontor.

Wallos exports subscriptions as JSON (`{"subscriptions": [...]}`) or CSV with
the same column names ("Name", "Payment Cycle", "Price", "Active", ...).
Matching is deliberately simple; the result is a to-do list for capturing
contracts, not an automatic import (SPEC.md: Wallos only as comparison).
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from difflib import SequenceMatcher

_PER_YEAR = {"Daily": 365, "Weekly": 52, "Monthly": 12, "Yearly": 1}
_PLURAL = {"Days": "Daily", "Weeks": "Weekly", "Months": "Monthly", "Years": "Yearly"}
_STOPWORDS = {
    "plus",
    "premium",
    "basic",
    "gmbh",
    "ag",
    "se",
    "kg",
    "co",
    "de",
    "the",
    "und",
    "online",
    "abo",
    "international",
    "deutschland",
    "family",
    "familie",
}


class WallosFormatError(ValueError):
    pass


@dataclass(frozen=True)
class WallosItem:
    name: str
    price: Decimal
    currency: str
    per_year: Decimal
    category: str | None
    next_payment: str | None
    active: bool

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
    provider: str | None


@dataclass(frozen=True)
class ComparisonResult:
    item: WallosItem
    contract_id: str | None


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
                per_year=_per_year(row.get("Payment Cycle", "Monthly")),
                category=row.get("Category") or None,
                next_payment=row.get("Next Payment") or None,
                active=row.get("Active", "Yes") != "No",
            )
        )
    return items


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9äöüß]+", text.lower()) if len(t) >= 3} - _STOPWORDS


def _score(name: str, contract: ExistingContract) -> float:
    candidates = [contract.title] + ([contract.provider] if contract.provider else [])
    best = 0.0
    for candidate in candidates:
        if _tokens(name) & _tokens(candidate):
            best = max(best, 1.0)
        best = max(best, SequenceMatcher(None, name.lower(), candidate.lower()).ratio())
    return best


def compare(
    items: list[WallosItem], contracts: list[ExistingContract], threshold: float = 0.85
) -> list[ComparisonResult]:
    """Match active Wallos subscriptions to existing contracts by name."""
    results = []
    for item in items:
        if not item.active:
            continue
        scored = [(_score(item.name, c), c) for c in contracts]
        best = max(scored, key=lambda pair: pair[0], default=(0.0, None))
        results.append(ComparisonResult(item, best[1].id if best[0] >= threshold else None))
    return results
