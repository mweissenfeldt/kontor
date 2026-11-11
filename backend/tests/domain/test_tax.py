from datetime import date
from decimal import Decimal

from app.domain.tax import (
    CATEGORIES,
    Booking,
    TaxCategory,
    suggest_category,
    yearly_amount,
)

YEAR = 2025


def cost(_at: date) -> Decimal:
    return Decimal("10.00")


def test_every_category_has_label_and_form():
    for category in TaxCategory:
        meta = CATEGORIES[category]
        assert meta.label and meta.form


def test_bank_bookings_replace_scheduled_payments():
    dues = [date(YEAR, m, 1) for m in range(1, 13)]
    bookings = [Booking(date(YEAR, m, 3), Decimal("10.50")) for m in range(1, 7)]
    result = yearly_amount(YEAR, dues, bookings, cost, today=date(2026, 3, 1))
    assert result.amount == Decimal("6") * Decimal("10.50") + Decimal("6") * Decimal("10.00")
    assert (result.from_bank, result.calculated) == (6, 6)


def test_extra_booking_without_schedule_counts():
    dues = [date(YEAR, 10, 15)]
    bookings = [
        Booking(date(YEAR, 10, 17), Decimal("240")),
        Booking(date(YEAR, 12, 2), Decimal("35")),
    ]
    result = yearly_amount(YEAR, dues, bookings, cost, today=date(2026, 1, 10))
    assert result.amount == Decimal("275")
    assert (result.from_bank, result.calculated) == (2, 0)


def test_bookings_outside_the_year_are_ignored():
    dues = [date(YEAR, 3, 1)]
    bookings = [
        Booking(date(YEAR - 1, 12, 30), Decimal("99")),
        Booking(date(YEAR, 3, 1), Decimal("379")),
    ]
    result = yearly_amount(YEAR, dues, bookings, cost, today=date(2026, 1, 10))
    assert result.amount == Decimal("379")


def test_unknown_schedule_without_bookings_uses_yearly_cost():
    result = yearly_amount(
        YEAR, None, [], cost, today=date(2026, 1, 10), yearly_cost=Decimal("120")
    )
    assert result.amount == Decimal("120")
    assert result.calculated == 1 and result.from_bank == 0
    assert result.estimated_without_schedule is True


def test_contract_period_limits_payments():
    dues = [date(YEAR, m, 1) for m in range(1, 13)]
    result = yearly_amount(
        YEAR, dues, [], cost, today=date(2026, 1, 10), start=date(YEAR, 4, 1), end=date(YEAR, 9, 30)
    )
    assert result.amount == Decimal("60.00")  # April to September


def test_future_payments_in_current_year_are_projected():
    dues = [date(2026, m, 1) for m in range(1, 13)]
    result = yearly_amount(2026, dues, [], cost, today=date(2026, 11, 11))
    assert result.amount == Decimal("120.00")
    assert result.projected == 1  # December lies in the future


def test_suggestions_by_type_and_area():
    assert suggest_category("Haftpflicht", "insurance") == TaxCategory.PROVISION
    assert suggest_category("Berufsunfähigkeit", "insurance") == TaxCategory.PROVISION
    assert suggest_category("Kfz-Versicherung", "insurance") == TaxCategory.PROVISION
    assert (
        suggest_category("Leasing/Finanzierung", "mobility") is None
    )  # vehicle: deliberate choice
    assert suggest_category("Lebensversicherung", "insurance", "CosmosDirekt - RLV Marco") == (
        TaxCategory.PROVISION
    )
    assert suggest_category("Lebensversicherung", "insurance", "Musterleben - FLV Anna") is None
    assert suggest_category("Irgendwas", "business") == TaxCategory.BUSINESS
    assert suggest_category("Hausrat", "insurance") is None
    assert suggest_category("Strom", "energy") is None
