"""Deadline engine: next term end and last cancellation day of a contract.

Pure module without database access (SPEC.md, section "Fristen-Engine").

Conventions:
- A term end is the last day of a term (inclusive). Periods are counted
  according to BGB §§ 187, 188: a term starting on 2 January for 12 months
  ends on 1 January; if the corresponding day does not exist in the target
  month (31 January + 1 month), the term ends on the last day of that month.
- The last cancellation day is the last day on which the cancellation must
  have reached the provider. Notice periods are counted backwards from the
  term end; a term end on the last day of a month keeps the month end
  (30 June minus 1 month = 31 May).
- Renewal periods are chained: each one starts the day after the previous
  term end.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from dateutil.relativedelta import relativedelta

RED_DAYS = 30
YELLOW_DAYS = 90


class NoticeUnit(StrEnum):
    DAYS = "days"
    WEEKS = "weeks"
    MONTHS = "months"


class NoticeBasis(StrEnum):
    TERM_END = "term_end"
    MONTH_END = "month_end"
    QUARTER_END = "quarter_end"
    ANYTIME = "anytime"


class TrafficLight(StrEnum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"
    GREY = "grey"


@dataclass(frozen=True)
class Notice:
    amount: int
    unit: NoticeUnit


@dataclass(frozen=True)
class ContractTerms:
    start: date | None
    min_term_months: int
    renewal_months: int | None  # None = indefinite, cancellable after the minimum term
    notice: Notice | None
    basis: NoticeBasis = NoticeBasis.TERM_END
    cancelled_to: date | None = None


@dataclass(frozen=True)
class DeadlineResult:
    term_end: date | None
    last_cancellation_day: date | None
    days_left: int | None
    traffic_light: TrafficLight
    rule: str
    cancelled: bool = False


def _last_day_of_month(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _is_month_end(d: date) -> bool:
    return d == _last_day_of_month(d)


def term_end(start: date, months: int) -> date | None:
    """Last day of a term of `months` months beginning on `start`."""
    if months <= 0:
        return None
    target = start + relativedelta(months=months)
    if target.day < start.day:
        # Corresponding day does not exist in the target month (BGB § 188 (3)).
        return target
    return target - timedelta(days=1)


def _add_notice(d: date, notice: Notice) -> date:
    match notice.unit:
        case NoticeUnit.DAYS:
            return d + timedelta(days=notice.amount)
        case NoticeUnit.WEEKS:
            return d + timedelta(weeks=notice.amount)
        case NoticeUnit.MONTHS:
            return d + relativedelta(months=notice.amount)


def subtract_notice(end: date, notice: Notice) -> date:
    """Last day on which a cancellation must arrive to take effect on `end`."""
    match notice.unit:
        case NoticeUnit.DAYS:
            return end - timedelta(days=notice.amount)
        case NoticeUnit.WEEKS:
            return end - timedelta(weeks=notice.amount)
        case NoticeUnit.MONTHS:
            result = end - relativedelta(months=notice.amount)
            return _last_day_of_month(result) if _is_month_end(end) else result


def _round_up_to_basis(d: date, basis: NoticeBasis) -> date:
    match basis:
        case NoticeBasis.MONTH_END:
            return _last_day_of_month(d)
        case NoticeBasis.QUARTER_END:
            quarter_end_month = ((d.month - 1) // 3 + 1) * 3
            return _last_day_of_month(d.replace(day=1, month=quarter_end_month))
        case _:
            return d


def _traffic_light(days_left: int) -> TrafficLight:
    if days_left < RED_DAYS:
        return TrafficLight.RED
    if days_left < YELLOW_DAYS:
        return TrafficLight.YELLOW
    return TrafficLight.GREEN


def _months_text(n: int) -> str:
    return "1 Monat" if n == 1 else f"{n} Monate"


def _notice_text(notice: Notice) -> str:
    n = notice.amount
    match notice.unit:
        case NoticeUnit.DAYS:
            return "1 Tag" if n == 1 else f"{n} Tage"
        case NoticeUnit.WEEKS:
            return "1 Woche" if n == 1 else f"{n} Wochen"
        case NoticeUnit.MONTHS:
            return _months_text(n)


_BASIS_TEXT = {
    NoticeBasis.TERM_END: "zum Laufzeitende",
    NoticeBasis.MONTH_END: "zum Monatsende",
    NoticeBasis.QUARTER_END: "zum Quartalsende",
    NoticeBasis.ANYTIME: "jederzeit",
}


def rule_text(terms: ContractTerms) -> str:
    """Human-readable rule behind the calculated dates (German UI text)."""
    parts = [
        f"{_months_text(terms.min_term_months)} Mindestlaufzeit"
        if terms.min_term_months > 0
        else "keine Mindestlaufzeit",
        f"verlängert sich um {_months_text(terms.renewal_months)}"
        if terms.renewal_months
        else "unbefristet",
    ]
    if terms.notice:
        parts.append(f"{_notice_text(terms.notice)} Kündigungsfrist {_BASIS_TEXT[terms.basis]}")
    return ", ".join(parts)


def _result(end: date, last_day: date, today: date, rule: str) -> DeadlineResult:
    days_left = (last_day - today).days
    return DeadlineResult(end, last_day, days_left, _traffic_light(days_left), rule)


def compute_deadline(terms: ContractTerms, today: date) -> DeadlineResult:
    rule = rule_text(terms)

    if terms.cancelled_to is not None:
        return DeadlineResult(terms.cancelled_to, None, None, TrafficLight.GREEN, rule, True)

    if terms.start is None or terms.notice is None:
        return DeadlineResult(None, None, None, TrafficLight.GREY, rule)

    notice = terms.notice
    end = term_end(terms.start, terms.min_term_months)

    # Minimum term: cancellation takes effect at its end, if still reachable.
    if end is not None and subtract_notice(end, notice) >= today:
        return _result(end, subtract_notice(end, notice), today, rule)

    if terms.renewal_months:
        if end is None:
            end = term_end(terms.start, terms.renewal_months)
        while subtract_notice(end, notice) < today:
            end = term_end(end + timedelta(days=1), terms.renewal_months)
        return _result(end, subtract_notice(end, notice), today, rule)

    # Indefinite: earliest end = today + notice, rounded up to the notice basis.
    end = _round_up_to_basis(_add_notice(today, notice), terms.basis)
    return _result(end, subtract_notice(end, notice), today, rule)


def cost_of_inaction(price: Decimal, interval_months: int, renewal_months: int | None) -> Decimal:
    """Cost of letting the contract renew: price for one renewal period.

    Indefinite contracts renew month by month, so one month is shown.
    """
    months = renewal_months or 1
    return (price / interval_months * months).quantize(Decimal("0.01"), ROUND_HALF_UP)
