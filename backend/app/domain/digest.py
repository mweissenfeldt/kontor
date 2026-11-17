"""Monthly overview mail ("Monatsmail", SPEC.md Umsetzungsplan 7.4).

Pure module: the service collects what one person may see, this module picks
what matters and writes the mail text. n8n sends it on the first of the month.

Sections:
- large payments in the next six weeks (from a threshold, default 100 €); only
  payments that do not come every month: the monthly ones are known routine,
- deadlines and dates in the next 60 days, with the decision state,
- savings hints (the five largest, with the yearly total),
- contracts with missing information (the first five, with a link to all).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

PAYMENT_DAYS = 42
DUE_DAYS = 60
MIN_AMOUNT = Decimal(100)
LIST_LIMIT = 5

_MONTHS = (
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
)


@dataclass(frozen=True)
class Payment:
    title: str
    due: date
    amount: Decimal
    url: str
    every_months: int = 12


@dataclass(frozen=True)
class Due:
    title: str
    due: date
    label: str  # "Kündigen bis", "Wiedervorlage", …
    url: str
    decision: str | None = None  # "Entscheidung offen", "Behalten", …


@dataclass(frozen=True)
class Saving:
    title: str
    label: str
    saving: Decimal | None  # per year
    url: str


@dataclass(frozen=True)
class Care:
    title: str
    reason: str
    url: str


@dataclass
class Digest:
    subject: str
    text: str
    payments: list[Payment] = field(default_factory=list)
    dues: list[Due] = field(default_factory=list)
    savings: list[Saving] = field(default_factory=list)
    care: list[Care] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.payments or self.dues or self.savings or self.care)


def care_reason(
    *,
    status: str,
    not_cancellable: bool,
    cancelled: bool,
    term_end: date | None,
    notice_amount: int | None,
    start_date: date | None,
    every_months: int,
    monthly_cost: Decimal | None,
    payment_due_date: date | None,
) -> str | None:
    """Why a contract needs care; same rules as `careReason` in the frontend."""
    if status == "ended":
        return None
    rare = every_months > 1
    if not not_cancellable and not cancelled and term_end is None:
        if notice_amount is None:
            return "Kündigungsfrist fehlt"
        if rare and start_date is None:
            return "Vertragsbeginn oder Fälligkeit fehlt"
        return "Vertragsbeginn fehlt"
    if not monthly_cost:
        return "Preis fehlt"
    if rare and payment_due_date is None:
        return "Fälligkeit fehlt"
    return None


def money(value: Decimal) -> str:
    text = f"{value.quantize(Decimal('0.01')):,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _day(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def build(
    name: str,
    today: date,
    payments: list[Payment],
    dues: list[Due],
    savings: list[Saving],
    care: list[Care],
    *,
    base_url: str,
    min_amount: Decimal = MIN_AMOUNT,
) -> Digest:
    pay_until = today + timedelta(days=PAYMENT_DAYS)
    due_until = today + timedelta(days=DUE_DAYS)
    big = sorted(
        (
            p
            for p in payments
            if today <= p.due <= pay_until and p.amount >= min_amount and p.every_months > 1
        ),
        key=lambda p: (p.due, -p.amount, p.title),
    )
    soon = sorted((d for d in dues if today <= d.due <= due_until), key=lambda d: (d.due, d.title))
    ranked = sorted(savings, key=lambda s: (-(s.saving or 0), s.title))
    care = sorted(care, key=lambda c: c.title)

    lines = [
        f"Hallo {name},",
        "",
        f"hier ist der Kontor-Überblick für {_MONTHS[today.month - 1]} {today.year}.",
    ]
    if big:
        lines += ["", f"Große Zahlungen bis {_day(pay_until)} (ab {money(min_amount)[:-5]} €)"]
        lines += [f"• {_day(p.due)}  {money(p.amount)}  {p.title}" for p in big]
        lines.append(f"  Zusammen: {money(sum((p.amount for p in big), Decimal(0)))}")
    if soon:
        lines += ["", f"Fristen und Termine bis {_day(due_until)}"]
        for d in soon:
            extra = f" ({d.decision})" if d.decision else ""
            lines += [f"• {_day(d.due)}  {d.label}: {d.title}{extra}", f"  {d.url}"]
    if ranked:
        total = sum((s.saving or Decimal(0) for s in ranked), Decimal(0))
        head = "Sparhinweise" + (f" (zusammen etwa {money(total)} im Jahr)" if total else "")
        lines += ["", head]
        for s in ranked[:LIST_LIMIT]:
            amount = f" – etwa {money(s.saving)} im Jahr" if s.saving else ""
            lines += [f"• {s.title}: {s.label}{amount}", f"  {s.url}"]
        if len(ranked) > LIST_LIMIT:
            lines.append(f"  … und {len(ranked) - LIST_LIMIT} weitere: {base_url}/")
    if care:
        lines += ["", f"Angaben fehlen ({_plural(len(care), 'Vertrag', 'Verträge')})"]
        lines += [f"• {c.title}: {c.reason}" for c in care[:LIST_LIMIT]]
        lines.append(f"  Alle anzeigen: {base_url}/vertraege?pflege=1")
    if not (big or soon or ranked or care):
        lines += ["", "Diesen Monat steht nichts an."]
    lines += ["", f"Kontor: {base_url}/"]

    parts = []
    if big:
        parts.append(_plural(len(big), "große Zahlung", "große Zahlungen"))
    if soon:
        parts.append(_plural(len(soon), "Frist", "Fristen"))
    if ranked:
        parts.append(_plural(len(ranked), "Sparhinweis", "Sparhinweise"))
    month = _MONTHS[today.month - 1]
    subject = f"Kontor im {month}: " + (", ".join(parts) if parts else "nichts Dringendes")
    return Digest(subject, "\n".join(lines), big, soon, ranked, care)
