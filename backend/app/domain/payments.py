"""Payment schedule: when a contract's payments fall due (liquidity preview).

Pure module without database access. A contract pays every `every_months`
months; `anchor` is any one due date (past or future), the others follow in
steps of `every_months` counted from the anchor, so a due date on the 31st
falls on the last day of shorter months.
"""

from __future__ import annotations

from datetime import date

from dateutil.relativedelta import relativedelta


def _occurrence(anchor: date, every_months: int, k: int) -> date:
    return anchor + relativedelta(months=k * every_months)


def due_dates(every_months: int, anchor: date | None, start: date, end: date) -> list[date] | None:
    """Due dates within [start, end]; None if they cannot be known.

    Monthly payments without a due date are assumed on the 1st of each month.
    Rarer payments need a due date.
    """
    if anchor is None:
        if every_months != 1:
            return None
        anchor = date(start.year, start.month, 1)
    k = 0
    while _occurrence(anchor, every_months, k) > start:
        k -= 1
    dates = []
    while (due := _occurrence(anchor, every_months, k)) <= end:
        if due >= start:
            dates.append(due)
        k += 1
    return dates


def next_due(every_months: int, anchor: date | None, today: date) -> date | None:
    """First due date on or after today; None without a due date."""
    if anchor is None:
        return None
    dates = due_dates(every_months, anchor, today, today + relativedelta(months=every_months))
    return dates[0] if dates else None
