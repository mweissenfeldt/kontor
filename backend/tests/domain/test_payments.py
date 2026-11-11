from datetime import date

from app.domain.payments import due_dates, next_due


def test_yearly_due_dates_in_window():
    assert due_dates(12, date(2025, 10, 15), date(2026, 11, 1), date(2027, 10, 31)) == [
        date(2027, 10, 15)
    ]


def test_anchor_in_future_counts_backwards_too():
    assert due_dates(12, date(2028, 3, 1), date(2026, 11, 1), date(2027, 10, 31)) == [
        date(2027, 3, 1)
    ]


def test_quarterly_and_month_end_anchor():
    assert due_dates(3, date(2026, 1, 31), date(2026, 1, 1), date(2026, 12, 31)) == [
        date(2026, 1, 31),
        date(2026, 4, 30),
        date(2026, 7, 31),
        date(2026, 10, 31),
    ]


def test_monthly_without_anchor_is_first_of_month():
    assert due_dates(1, None, date(2026, 11, 11), date(2027, 1, 31)) == [
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_rare_payment_without_anchor_cannot_be_scheduled():
    assert due_dates(12, None, date(2026, 11, 1), date(2027, 10, 31)) is None


def test_next_due():
    assert next_due(12, date(2025, 10, 15), date(2026, 11, 11)) == date(2027, 10, 15)
    assert next_due(12, date(2025, 10, 15), date(2026, 10, 15)) == date(2026, 10, 15)
    assert next_due(12, None, date(2026, 11, 11)) is None
