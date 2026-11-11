"""Tax overview: which contracts matter for the income tax return and what was paid.

Pure module without database access (SPEC.md, Stufe 3 "Steuer"). Kontor compiles
amounts per category and person; it does not decide what is deductible. The forms
named here are those of the German income tax return (ELSTER); line numbers change
every year and are left out on purpose.

Yearly amount per contract: every scheduled payment of the year is taken from the
bank (a matched booking within ±20 days) if there is one, otherwise calculated from
the price valid on the due date. Bookings without a scheduled payment (extra payments,
back payments) are added. Without a schedule, bank bookings are used, else the
yearly cost as an estimate.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

MATCH_DAYS = 20


class TaxCategory(StrEnum):
    PROVISION = "provision"
    RETIREMENT = "retirement"
    WORK = "work_expense"
    VEHICLE = "vehicle"
    HOUSEHOLD = "household_service"
    CRAFTSMAN = "craftsman"
    DONATION = "donation"
    BUSINESS = "business"


@dataclass(frozen=True)
class CategoryMeta:
    label: str
    form: str
    hint: str


CATEGORIES: dict[TaxCategory, CategoryMeta] = {
    TaxCategory.PROVISION: CategoryMeta(
        "Vorsorgeaufwendungen (Versicherungen)",
        "Anlage Vorsorgeaufwand",
        "Haftpflicht, Kfz-Haftpflicht, Berufsunfähigkeit, Risikoleben, Unfall, Kranken- und "
        "Pflegezusatz. Bei Kfz-Versicherungen zählt nur der Haftpflichtanteil (Anteil setzen).",
    ),
    TaxCategory.RETIREMENT: CategoryMeta(
        "Altersvorsorge (Basisrente, Riester)",
        "Anlage Vorsorgeaufwand / Anlage AV",
        "Basisrente (Rürup) in der Anlage Vorsorgeaufwand, Riester in der Anlage AV. "
        "Private Rentenversicherungen sind in der Regel nicht absetzbar.",
    ),
    TaxCategory.WORK: CategoryMeta(
        "Werbungskosten",
        "Anlage N (je Person)",
        "Beruflich genutzte Verträge, etwa Internet oder Mobilfunk mit beruflichem Anteil, "
        "Berufshaftpflicht, Gewerkschaft.",
    ),
    TaxCategory.VEHICLE: CategoryMeta(
        "Fahrzeug (beruflicher/betrieblicher Anteil)",
        "Anlage N oder EÜR (je nach Nutzung)",
        "Kfz-Kosten wie Versicherung, Steuer, Leasing, Wartung mit dem beruflich oder "
        "betrieblich genutzten Anteil. Der Haftpflichtanteil der Kfz-Versicherung gehört "
        "zusätzlich zu den Vorsorgeaufwendungen.",
    ),
    TaxCategory.HOUSEHOLD: CategoryMeta(
        "Haushaltsnahe Dienstleistungen (§ 35a Abs. 2)",
        "Anlage Haushaltsnahe Aufwendungen",
        "Etwa Hausmeister, Treppenhausreinigung, Gartenpflege (auch aus der Hausgeldabrechnung). "
        "Nur Lohn- und Fahrtkosten, unbar bezahlt.",
    ),
    TaxCategory.CRAFTSMAN: CategoryMeta(
        "Handwerkerleistungen (§ 35a Abs. 3)",
        "Anlage Haushaltsnahe Aufwendungen",
        "Etwa Heizungswartung, Schornsteinfeger. Nur der Lohnanteil laut Rechnung "
        "(Anteil setzen), unbar bezahlt.",
    ),
    TaxCategory.DONATION: CategoryMeta(
        "Spenden und Mitgliedsbeiträge",
        "Anlage Sonderausgaben",
        "An gemeinnützige Organisationen; Zuwendungsbestätigung aufbewahren.",
    ),
    TaxCategory.BUSINESS: CategoryMeta(
        "Betriebsausgaben (Business)",
        "Anlage EÜR",
        "Verträge des Bereichs Business, mit betrieblichem Anteil.",
    ),
}

# Only clear cases. Vehicle costs count only for business use, so they are never proposed.
_BY_TYPE = {
    "haftpflicht": TaxCategory.PROVISION,
    "berufsunfähigkeit": TaxCategory.PROVISION,
    "risikolebensversicherung": TaxCategory.PROVISION,
    "unfallversicherung": TaxCategory.PROVISION,
    "krankenzusatzversicherung": TaxCategory.PROVISION,
    "pflegezusatzversicherung": TaxCategory.PROVISION,
    "kfz-versicherung": TaxCategory.PROVISION,
}
# Capital and unit-linked life insurance is usually not deductible, term life is.
_TERM_LIFE = re.compile(r"\b(rlv|risiko)", re.IGNORECASE)


def suggest_category(
    type_name: str | None, area: str | None, title: str = ""
) -> TaxCategory | None:
    """Proposal for contracts without category; the user confirms it."""
    if area == "business":
        return TaxCategory.BUSINESS
    name = (type_name or "").strip().lower()
    if name == "lebensversicherung":
        return TaxCategory.PROVISION if _TERM_LIFE.search(title) else None
    return _BY_TYPE.get(name)


@dataclass(frozen=True)
class Booking:
    booked_on: date
    amount: Decimal  # positive, as paid


@dataclass(frozen=True)
class YearAmount:
    amount: Decimal
    from_bank: int
    calculated: int
    projected: int  # calculated payments still in the future
    estimated_without_schedule: bool = False


def yearly_amount(
    year: int,
    dues: list[date] | None,
    bookings: list[Booking],
    cost_at: Callable[[date], Decimal | None],
    today: date,
    start: date | None = None,
    end: date | None = None,
    yearly_cost: Decimal | None = None,
) -> YearAmount:
    first, last = date(year, 1, 1), date(year, 12, 31)
    lower = max(first, start) if start else first
    upper = min(last, end) if end else last
    in_year = sorted(
        (b for b in bookings if first <= b.booked_on <= last), key=lambda b: b.booked_on
    )

    if dues is None:
        if in_year:
            return YearAmount(sum((b.amount for b in in_year), Decimal(0)), len(in_year), 0, 0)
        if yearly_cost is None or lower > upper:
            return YearAmount(Decimal(0), 0, 0, 0)
        return YearAmount(yearly_cost, 0, 1, 0, estimated_without_schedule=True)

    unused = list(in_year)
    total = Decimal(0)
    from_bank = calculated = projected = 0
    for due in sorted(d for d in dues if lower <= d <= upper):
        window = timedelta(days=MATCH_DAYS)
        match = next((b for b in unused if abs(b.booked_on - due) <= window), None)
        if match is not None:
            unused.remove(match)
            total += match.amount
            from_bank += 1
            continue
        price = cost_at(due)
        if price is None:
            continue
        total += price
        calculated += 1
        if due > today:
            projected += 1
    for extra in unused:
        total += extra.amount
        from_bank += 1
    return YearAmount(total, from_bank, calculated, projected)
