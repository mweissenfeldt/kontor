"""Consumption from meter readings (SPEC.md, Stufe 2 "Verbrauch").

- Readings belong to the meter, not to a contract, so yearly consumption and the
  comparison with the previous year work across provider changes.
- Values between readings are interpolated linearly; a little beyond the first
  or last reading (up to EXTRAPOLATE_DAYS) the nearest rate is continued,
  further out there is no guess.
- A reading marked `new_meter` starts a new count (meter replaced); consumption
  continues across the change.
- The forecast extrapolates the daily rate of the current billing period and
  compares the expected cost (work price × consumption + base price) with the
  instalments paid (positive balance = refund, negative = additional payment).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

EXTRAPOLATE_DAYS = 60
MIN_RELIABLE_DAYS = 30
CENT = Decimal("0.01")


# Gas meters count m³, gas is billed in kWh (m³ × calorific value × state number).
GAS_KWH_PER_M3 = Decimal("10.5")


@dataclass(frozen=True)
class Reading:
    read_on: date
    value: Decimal
    new_meter: bool = False


def _cumulative(readings: list[Reading]) -> list[tuple[date, Decimal]]:
    """Continuous counter across meter changes: [(date, total since first reading)]."""
    points: list[tuple[date, Decimal]] = []
    offset = Decimal(0)
    last: Reading | None = None
    for reading in sorted(readings, key=lambda x: (x.read_on, x.new_meter)):
        if last is not None and reading.new_meter:
            # New meter: the old meter's last value carries over as offset.
            offset += last.value - reading.value
        points.append((reading.read_on, reading.value + offset))
        last = reading
    # Same day twice (old meter end + new meter start): keep one point.
    unique: dict[date, Decimal] = {}
    for day, value in points:
        unique[day] = value
    return sorted(unique.items())


def value_at(readings: list[Reading], day: date) -> Decimal | None:
    points = _cumulative(readings)
    if not points:
        return None
    if len(points) == 1:
        return points[0][1] if points[0][0] == day else None

    def rate(a, b) -> Decimal:
        return (b[1] - a[1]) / Decimal((b[0] - a[0]).days)

    if day < points[0][0]:
        if (points[0][0] - day).days > EXTRAPOLATE_DAYS:
            return None
        return points[0][1] - rate(points[0], points[1]) * (points[0][0] - day).days
    if day > points[-1][0]:
        if (day - points[-1][0]).days > EXTRAPOLATE_DAYS:
            return None
        return points[-1][1] + rate(points[-2], points[-1]) * (day - points[-1][0]).days
    for a, b in zip(points, points[1:], strict=False):
        if a[0] <= day <= b[0]:
            if day == a[0]:
                return a[1]
            return a[1] + rate(a, b) * (day - a[0]).days
    return points[-1][1]


def _round(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1), rounding=ROUND_HALF_UP)


def consumption_between(readings: list[Reading], start: date, end: date) -> Decimal | None:
    a, b = value_at(readings, start), value_at(readings, end)
    if a is None or b is None:
        return None
    return _round(b - a)


@dataclass(frozen=True)
class YearConsumption:
    year: int
    consumption: Decimal
    complete: bool  # the whole calendar year is covered by readings


def yearly(readings: list[Reading], today: date) -> list[YearConsumption]:
    points = _cumulative(readings)
    if len(points) < 2:
        return []
    first, last = points[0][0], points[-1][0]
    result = []
    for year in range(first.year, last.year + 1):
        start, end = date(year, 1, 1), date(year + 1, 1, 1)
        a = value_at(readings, start)
        b = value_at(readings, end)
        complete = a is not None and b is not None and end <= today + timedelta(days=1)
        if a is None:
            a = points[0][1] if first.year == year else None
        if b is None:
            b = value_at(readings, min(last, end))
        if a is None or b is None:
            continue
        result.append(YearConsumption(year, _round(b - a), complete))
    return result


def billing_period(contract_start: date | None, today: date) -> tuple[date, date]:
    """The yearly period containing `today`, aligned to the contract start (else calendar year)."""
    if contract_start is None:
        return date(today.year, 1, 1), date(today.year, 12, 31)
    start = _anniversary(contract_start, today.year)
    if start > today:
        start = _anniversary(contract_start, today.year - 1)
    end = _anniversary(contract_start, start.year + 1) - timedelta(days=1)
    return start, end


def _anniversary(start: date, year: int) -> date:
    try:
        return start.replace(year=year)
    except ValueError:  # 29 February
        return date(year, 2, 28)


@dataclass(frozen=True)
class Tariff:
    unit_price: Decimal | None  # €/kWh or €/m³
    base_price_month: Decimal | None
    installment_month: Decimal | None


@dataclass(frozen=True)
class Forecast:
    period_start: date
    period_end: date
    consumption_so_far: Decimal | None
    days_measured: int
    projected_consumption: Decimal | None
    projected_cost: Decimal | None
    paid: Decimal | None
    balance: Decimal | None  # positive: refund, negative: additional payment
    reliable: bool


def forecast(
    readings: list[Reading], period_start: date, period_end: date, tariff: Tariff, today: date
) -> Forecast:
    points = [p for p in _cumulative(readings) if p[0] <= today]
    period_days = (period_end - period_start).days + 1
    months = Decimal(period_days) / Decimal("365") * 12
    empty = Forecast(period_start, period_end, None, 0, None, None, None, None, False)
    if len(points) < 2:
        return empty
    start_value = value_at(readings, period_start)
    if start_value is None:
        return empty
    last_day, last_value = points[-1]
    if last_day <= period_start:
        return empty
    days = (last_day - period_start).days
    so_far = last_value - start_value
    projected = _round(so_far / Decimal(days) * Decimal(period_days))

    cost = None
    if tariff.unit_price is not None:
        cost = projected * tariff.unit_price + (tariff.base_price_month or Decimal(0)) * months
        cost = cost.quantize(CENT, rounding=ROUND_HALF_UP)
    paid = (
        (tariff.installment_month * months).quantize(CENT, rounding=ROUND_HALF_UP)
        if tariff.installment_month is not None
        else None
    )
    balance = (paid - cost) if paid is not None and cost is not None else None
    return Forecast(
        period_start=period_start,
        period_end=period_end,
        consumption_so_far=_round(so_far),
        days_measured=days,
        projected_consumption=projected,
        projected_cost=cost,
        paid=paid,
        balance=balance,
        reliable=days >= MIN_RELIABLE_DAYS,
    )


def _fmt(value: Decimal) -> str:
    """German notation without trailing zeros: 21050.000 → 21.050, 1234.5 → 1.234,5."""
    text = f"{value.normalize():,f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return text


def check_reading(readings: list[Reading], new: Reading, today: date) -> str | None:
    """Why a new reading is implausible, or None."""
    if new.value < 0:
        return "Der Zählerstand kann nicht negativ sein"
    if new.read_on > today:
        return "Das Datum liegt in der Zukunft"
    if new.new_meter:
        return None
    if any(r.read_on == new.read_on and not r.new_meter for r in readings):
        return "Für diesen Tag gibt es schon einen Zählerstand"
    before = [r for r in readings if r.read_on <= new.read_on]
    after = [r for r in readings if r.read_on > new.read_on and not r.new_meter]
    if before:
        last = max(before, key=lambda r: (r.read_on, r.new_meter))
        if new.value < last.value:
            return (
                f"Kleiner als der Stand vom {last.read_on:%d.%m.%Y} ({_fmt(last.value)}). "
                "Wurde der Zähler getauscht? Dann „neuer Zähler“ ankreuzen."
            )
    if after:
        following = min(after, key=lambda r: r.read_on)
        if new.value > following.value and not any(
            r.new_meter and new.read_on < r.read_on <= following.read_on for r in readings
        ):
            return (
                f"Größer als der spätere Stand vom {following.read_on:%d.%m.%Y} ({following.value})"
            )
    return None
