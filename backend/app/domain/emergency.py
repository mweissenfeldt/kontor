"""Emergency overview ("Notfall-Übersicht", SPEC.md Umsetzungsplan 7.5).

Pure module: which contracts go in, how they are grouped and which details are
printed. The PDF is rendered in app/services/emergency_pdf.py. No passwords:
Kontor stores none, and the household's own notes only say where things are.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.digest import money

NO_HOLDER = "Haushalt (ohne Vertragsnehmer)"
_FREQUENCY = {1: "monatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich"}


@dataclass(frozen=True)
class Entry:
    title: str
    holder: str | None
    type_name: str | None
    provider: str | None
    contract_number: str | None
    customer_number: str | None
    phone: str | None
    email: str | None
    portal: str | None
    address: str | None
    cancellation_address: str | None
    amount: Decimal | None  # one payment
    every_months: int
    monthly: Decimal | None
    payment_method: str | None
    mandate_reference: str | None
    status: str
    last_cancellation_day: date | None
    not_cancellable: bool
    cancelled_to: date | None
    notice: str | None  # "3 Monate zum Laufzeitende"


@dataclass(frozen=True)
class Group:
    name: str
    entries: list[Entry]

    @property
    def monthly(self) -> Decimal:
        return sum((e.monthly or Decimal(0) for e in self.entries), Decimal(0))


def included(status: str) -> bool:
    """Running and cancelled contracts (still paid until their end)."""
    return status in ("active", "cancelled")


def group(entries: list[Entry]) -> list[Group]:
    by_holder: dict[str, list[Entry]] = {}
    for e in entries:
        by_holder.setdefault(e.holder or NO_HOLDER, []).append(e)
    names = sorted(n for n in by_holder if n != NO_HOLDER)
    if NO_HOLDER in by_holder:
        names.append(NO_HOLDER)
    return [Group(n, sorted(by_holder[n], key=lambda e: e.title.lower())) for n in names]


def _day(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def details(e: Entry) -> list[tuple[str, str]]:
    """Label and value per printed line; empty values are left out."""
    rows: list[tuple[str, str | None]] = []
    provider = e.provider
    if provider and e.type_name:
        provider = f"{provider} ({e.type_name})"
    rows.append(("Anbieter", provider or e.type_name))
    rows.append(("Vertragsnummer", e.contract_number))
    rows.append(("Kundennummer", e.customer_number))

    if e.amount is not None:
        every = _FREQUENCY.get(e.every_months, f"alle {e.every_months} Monate")
        text = f"{money(e.amount)} {every}"
        if e.every_months > 1 and e.monthly:
            text += f" ({money(e.monthly)} im Monat)"
        if e.payment_method:
            text += f", {e.payment_method}"
        rows.append(("Beitrag", text))
    rows.append(("Mandatsreferenz", e.mandate_reference))
    contact = " · ".join(x for x in (e.phone, e.email, e.portal) if x)
    rows.append(("Kontakt", contact))

    if e.status == "cancelled":
        cancel = f"gekündigt zum {_day(e.cancelled_to)}" if e.cancelled_to else "gekündigt"
    elif e.not_cancellable:
        cancel = "nicht kündbar (Steuer oder Gebühr)"
    elif e.last_cancellation_day:
        cancel = f"bis {_day(e.last_cancellation_day)}" + (f" ({e.notice})" if e.notice else "")
    elif e.notice:
        cancel = f"Frist {e.notice}"
    else:
        cancel = "Frist nicht erfasst"
    rows.append(("Kündigen", cancel))
    if e.status != "cancelled" and not e.not_cancellable:
        rows.append(("Kündigung an", e.cancellation_address or e.address))
    return [(label, value) for label, value in rows if value]
