from datetime import date
from decimal import Decimal

from app.domain.consumption import (
    Reading,
    Tariff,
    billing_period,
    consumption_between,
    forecast,
    value_at,
    yearly,
)


def r(d: str, v: float, new_meter: bool = False) -> Reading:
    return Reading(date.fromisoformat(d), Decimal(str(v)), new_meter)


READINGS = [
    r("2025-01-01", 1000),
    r("2025-07-01", 2810),  # 181 days, 10 kWh/day
    r("2026-01-01", 4650),  # 184 days, 10 kWh/day
    r("2026-04-01", 5550),  # 90 days, 10 kWh/day
]


def test_value_at_interpolates_between_readings():
    assert value_at(READINGS, date(2025, 1, 1)) == Decimal("1000")
    assert value_at(READINGS, date(2025, 1, 11)) == Decimal("1100")
    assert value_at(READINGS, date(2026, 2, 1)) == Decimal("4960")


def test_value_at_extrapolates_only_a_little():
    # 30 days after the last reading: continue the last rate.
    assert value_at(READINGS, date(2026, 5, 1)) == Decimal("5850")
    # Far outside: no guess.
    assert value_at(READINGS, date(2027, 1, 1)) is None
    assert value_at(READINGS, date(2024, 1, 1)) is None


def test_consumption_between():
    assert consumption_between(READINGS, date(2025, 1, 1), date(2026, 1, 1)) == Decimal("3650")


def test_yearly_marks_estimates():
    years = {y.year: y for y in yearly(READINGS, today=date(2026, 4, 15))}
    assert years[2025].consumption == Decimal("3650")
    assert years[2025].complete is True
    # 2026 so far: Jan 1 to the last reading on Apr 1.
    assert years[2026].consumption == Decimal("900")
    assert years[2026].complete is False


def test_meter_replacement_continues_counting():
    readings = [
        r("2025-01-01", 1000),
        r("2025-07-01", 2810),
        r("2025-07-01", 0, new_meter=True),  # new meter installed, starts at 0
        r("2026-01-01", 1840),
    ]
    assert consumption_between(readings, date(2025, 1, 1), date(2026, 1, 1)) == Decimal("3650")


def test_billing_period_follows_contract_start():
    assert billing_period(date(2023, 4, 1), date(2026, 11, 11)) == (
        date(2026, 4, 1),
        date(2027, 3, 31),
    )
    assert billing_period(date(2023, 12, 15), date(2026, 3, 1)) == (
        date(2025, 12, 15),
        date(2026, 12, 14),
    )
    assert billing_period(None, date(2026, 11, 11)) == (date(2026, 1, 1), date(2026, 12, 31))


def test_forecast_balance():
    tariff = Tariff(
        unit_price=Decimal("0.30"), base_price_month=Decimal("10"), installment_month=Decimal("100")
    )
    result = forecast(
        READINGS, date(2026, 1, 1), date(2026, 12, 31), tariff, today=date(2026, 4, 1)
    )
    # 900 kWh in 90 days → 10 kWh/day → 3650 kWh for 365 days.
    assert result.consumption_so_far == Decimal("900")
    assert result.projected_consumption == Decimal("3650")
    assert result.projected_cost == Decimal("1215.00")  # 3650*0.30 + 12*10
    assert result.paid == Decimal("1200.00")  # 12 * 100
    assert result.balance == Decimal("-15.00")  # negative = Nachzahlung
    assert result.days_measured == 90
    assert result.reliable is True


def test_forecast_without_tariff_or_data():
    no_price = forecast(
        READINGS,
        date(2026, 1, 1),
        date(2026, 12, 31),
        Tariff(None, None, None),
        today=date(2026, 4, 1),
    )
    assert no_price.projected_consumption == Decimal("3650")
    assert no_price.projected_cost is None and no_price.balance is None
    short = forecast(
        [r("2026-03-20", 5430), r("2026-04-01", 5550)],
        date(2026, 3, 20),
        date(2027, 3, 19),
        Tariff(None, None, None),
        today=date(2026, 4, 1),
    )
    assert short.reliable is False  # fewer than 30 days measured
    empty = forecast(
        [], date(2026, 1, 1), date(2026, 12, 31), Tariff(None, None, None), today=date(2026, 4, 1)
    )
    assert empty.projected_consumption is None


def test_check_reading():
    from app.domain.consumption import check_reading

    today = date(2026, 4, 15)
    assert check_reading(READINGS, r("2026-04-10", 5600), today) is None
    assert "Kleiner" in check_reading(READINGS, r("2026-04-10", 5000), today)
    assert check_reading(READINGS, r("2026-04-10", 12, new_meter=True), today) is None
    assert "Zukunft" in check_reading(READINGS, r("2026-05-01", 6000), today)
    assert "schon" in check_reading(READINGS, r("2026-04-01", 5555), today)
    assert "Größer" in check_reading(READINGS, r("2025-10-01", 4700), today)
    assert "negativ" in check_reading(READINGS, r("2026-04-10", -1), today)


def test_reading_message_uses_german_numbers():
    from app.domain.consumption import check_reading

    message = check_reading([r("2026-01-01", 21050)], r("2026-02-01", 20500), date(2026, 3, 1))
    assert "(21.050)" in message
