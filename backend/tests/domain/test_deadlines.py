"""Tests for the deadline engine (SPEC.md, section "Fristen-Engine").

Date convention: the term end is the last day of the term (inclusive), counted
according to BGB §§ 187, 188. The last cancellation day is the last day on which
the cancellation must have reached the provider.
"""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.deadlines import (
    ContractTerms,
    Notice,
    NoticeBasis,
    NoticeUnit,
    TrafficLight,
    compute_deadline,
    cost_of_inaction,
    subtract_notice,
    term_end,
)


def terms(**overrides) -> ContractTerms:
    base = dict(
        start=date(2025, 1, 1),
        min_term_months=12,
        renewal_months=12,
        notice=Notice(3, NoticeUnit.MONTHS),
        basis=NoticeBasis.TERM_END,
    )
    base.update(overrides)
    return ContractTerms(**base)


# --- term_end: start date plus n months --------------------------------------


def test_term_end_regular_year():
    assert term_end(date(2025, 1, 1), 12) == date(2025, 12, 31)


def test_term_end_starting_mid_month_ends_on_day_before():
    assert term_end(date(2025, 1, 2), 12) == date(2026, 1, 1)


def test_term_end_31_january_plus_one_month():
    # Mandatory test: there is no 31 February -> last day of February.
    assert term_end(date(2025, 1, 31), 1) == date(2025, 2, 28)


def test_term_end_31_january_plus_one_month_leap_year():
    # Mandatory test: leap year.
    assert term_end(date(2024, 1, 31), 1) == date(2024, 2, 29)


def test_term_end_from_29_february():
    assert term_end(date(2024, 2, 29), 12) == date(2025, 2, 28)


def test_term_end_zero_months_is_none():
    assert term_end(date(2025, 1, 1), 0) is None


# --- subtract_notice: counting the notice period backwards -------------------


def test_notice_months_from_month_end():
    assert subtract_notice(date(2025, 12, 31), Notice(3, NoticeUnit.MONTHS)) == date(2025, 9, 30)


def test_notice_months_from_month_end_keeps_month_end():
    # 30 June minus 1 month: the notice period covers all of June -> 31 May.
    assert subtract_notice(date(2025, 6, 30), Notice(1, NoticeUnit.MONTHS)) == date(2025, 5, 31)


def test_notice_months_into_february_leap_year():
    assert subtract_notice(date(2024, 5, 31), Notice(3, NoticeUnit.MONTHS)) == date(2024, 2, 29)


def test_notice_three_months_with_term_end_on_first_of_month():
    # Mandatory test: term ends on the 1st instead of the last day of a month.
    assert subtract_notice(date(2026, 1, 1), Notice(3, NoticeUnit.MONTHS)) == date(2025, 10, 1)


def test_notice_weeks_and_days():
    assert subtract_notice(date(2025, 12, 31), Notice(2, NoticeUnit.WEEKS)) == date(2025, 12, 17)
    assert subtract_notice(date(2025, 12, 31), Notice(30, NoticeUnit.DAYS)) == date(2025, 12, 1)


# --- compute_deadline: fixed term with renewal -------------------------------


def test_first_term_still_ahead():
    result = compute_deadline(terms(), today=date(2025, 3, 1))
    assert result.term_end == date(2025, 12, 31)
    assert result.last_cancellation_day == date(2025, 9, 30)
    assert result.traffic_light is TrafficLight.GREEN


def test_term_rolls_forward_when_in_the_past():
    result = compute_deadline(terms(start=date(2020, 4, 1)), today=date(2026, 11, 10))
    assert result.term_end == date(2027, 3, 31)
    assert result.last_cancellation_day == date(2026, 12, 31)


def test_missed_cancellation_day_moves_to_the_term_after_next():
    # Term ends 31.12.2026, cancellation would have been due by 30.09.2026.
    result = compute_deadline(terms(start=date(2024, 1, 1)), today=date(2026, 11, 10))
    assert result.term_end == date(2027, 12, 31)
    assert result.last_cancellation_day == date(2027, 9, 30)


def test_cancellation_day_today_is_still_valid():
    result = compute_deadline(terms(start=date(2024, 1, 1)), today=date(2026, 9, 30))
    assert result.last_cancellation_day == date(2026, 9, 30)
    assert result.days_left == 0
    assert result.traffic_light is TrafficLight.RED


def test_renewal_chains_periods_from_31_january():
    # 1 month minimum term, renews monthly: 28.02., then 01.03.–31.03.
    t = terms(
        start=date(2025, 1, 31),
        min_term_months=1,
        renewal_months=1,
        notice=Notice(1, NoticeUnit.WEEKS),
    )
    result = compute_deadline(t, today=date(2025, 3, 2))
    assert result.term_end == date(2025, 3, 31)
    assert result.last_cancellation_day == date(2025, 3, 24)


@pytest.mark.parametrize(
    ("today", "light"),
    [
        (date(2025, 9, 1), TrafficLight.RED),  # 29 days
        (date(2025, 8, 31), TrafficLight.YELLOW),  # 30 days
        (date(2025, 7, 3), TrafficLight.YELLOW),  # 89 days
        (date(2025, 7, 2), TrafficLight.GREEN),  # 90 days
    ],
)
def test_traffic_light_thresholds(today, light):
    assert compute_deadline(terms(), today=today).traffic_light is light


# --- compute_deadline: indefinite contracts ----------------------------------


def test_contract_without_minimum_term():
    # Mandatory test: no minimum term, indefinite, 1 month to the end of a month.
    t = terms(
        min_term_months=0,
        renewal_months=None,
        notice=Notice(1, NoticeUnit.MONTHS),
        basis=NoticeBasis.MONTH_END,
    )
    result = compute_deadline(t, today=date(2026, 11, 10))
    assert result.term_end == date(2026, 12, 31)
    assert result.last_cancellation_day == date(2026, 11, 30)


def test_indefinite_anytime_with_days():
    t = terms(
        min_term_months=0,
        renewal_months=None,
        notice=Notice(14, NoticeUnit.DAYS),
        basis=NoticeBasis.ANYTIME,
    )
    result = compute_deadline(t, today=date(2026, 11, 10))
    assert result.term_end == date(2026, 11, 24)
    assert result.last_cancellation_day == date(2026, 11, 10)


def test_indefinite_to_quarter_end():
    t = terms(
        min_term_months=0,
        renewal_months=None,
        notice=Notice(6, NoticeUnit.WEEKS),
        basis=NoticeBasis.QUARTER_END,
    )
    # 10.11. + 6 weeks = 22.12. -> rounded up to the end of the quarter.
    result = compute_deadline(t, today=date(2026, 11, 10))
    assert result.term_end == date(2026, 12, 31)
    assert result.last_cancellation_day == date(2026, 11, 19)


def test_indefinite_after_minimum_term_still_running():
    t = terms(
        start=date(2026, 1, 1),
        min_term_months=24,
        renewal_months=None,
        notice=Notice(1, NoticeUnit.MONTHS),
        basis=NoticeBasis.MONTH_END,
    )
    result = compute_deadline(t, today=date(2026, 11, 10))
    assert result.term_end == date(2027, 12, 31)
    assert result.last_cancellation_day == date(2027, 11, 30)


def test_indefinite_after_minimum_term_missed():
    t = terms(
        start=date(2025, 1, 1),
        min_term_months=24,
        renewal_months=None,
        notice=Notice(3, NoticeUnit.MONTHS),
        basis=NoticeBasis.MONTH_END,
    )
    result = compute_deadline(t, today=date(2026, 11, 10))
    # 31.12.2026 would need cancellation by 30.09. -> earliest end now 28.02.2027.
    assert result.term_end == date(2027, 2, 28)
    assert result.last_cancellation_day == date(2026, 11, 30)


# --- special states -----------------------------------------------------------


def test_already_cancelled_contract():
    # Mandatory test: an already cancelled contract has no further deadline.
    result = compute_deadline(terms(cancelled_to=date(2026, 12, 31)), today=date(2026, 11, 10))
    assert result.cancelled is True
    assert result.term_end == date(2026, 12, 31)
    assert result.last_cancellation_day is None
    assert result.traffic_light is TrafficLight.GREEN


def test_missing_data_is_grey():
    result = compute_deadline(terms(start=None), today=date(2026, 11, 10))
    assert result.traffic_light is TrafficLight.GREY
    assert result.last_cancellation_day is None
    result = compute_deadline(terms(notice=None), today=date(2026, 11, 10))
    assert result.traffic_light is TrafficLight.GREY


def test_rule_text_explains_the_calculation():
    assert compute_deadline(terms(), today=date(2025, 3, 1)).rule == (
        "12 Monate Mindestlaufzeit, verlängert sich um 12 Monate, "
        "3 Monate Kündigungsfrist zum Laufzeitende"
    )
    t = terms(
        min_term_months=0,
        renewal_months=None,
        notice=Notice(1, NoticeUnit.MONTHS),
        basis=NoticeBasis.MONTH_END,
    )
    assert compute_deadline(t, today=date(2025, 3, 1)).rule == (
        "keine Mindestlaufzeit, unbefristet, 1 Monat Kündigungsfrist zum Monatsende"
    )


# --- cost of inaction -----------------------------------------------------------


def test_cost_of_inaction_monthly_price_yearly_renewal():
    assert cost_of_inaction(Decimal("39.90"), 1, renewal_months=12) == Decimal("478.80")


def test_cost_of_inaction_yearly_price():
    assert cost_of_inaction(Decimal("120.00"), 12, renewal_months=12) == Decimal("120.00")


def test_cost_of_inaction_indefinite_is_one_month():
    assert cost_of_inaction(Decimal("120.00"), 12, renewal_months=None) == Decimal("10.00")


# --- payment in advance, due date as anchor, not cancellable ---------------------

TODAY = date(2026, 11, 11)


def test_indefinite_prepaid_yearly_ends_with_paid_year():
    """Thermotec: maintenance paid each October; decide before the paid year ends."""
    result = compute_deadline(
        terms(
            start=None,
            min_term_months=0,
            renewal_months=None,
            notice=Notice(1, NoticeUnit.MONTHS),
            payment_months=12,
            payment_due=date(2025, 10, 15),
        ),
        TODAY,
    )
    assert result.term_end == date(2027, 10, 14)
    assert result.last_cancellation_day == date(2027, 9, 14)
    assert result.prepaid is True
    assert result.assumed_start is False
    assert "im Voraus" in result.rule


def test_prepaid_period_still_reachable_this_year():
    result = compute_deadline(
        terms(
            start=None,
            min_term_months=0,
            renewal_months=None,
            notice=Notice(1, NoticeUnit.MONTHS),
            payment_months=12,
            payment_due=date(2026, 3, 1),
        ),
        TODAY,
    )
    assert result.term_end == date(2027, 2, 28)
    assert result.last_cancellation_day == date(2027, 1, 31)


def test_prepaid_uses_start_when_due_date_missing():
    result = compute_deadline(
        terms(
            start=date(2024, 10, 15),
            min_term_months=12,
            renewal_months=None,
            notice=Notice(1, NoticeUnit.MONTHS),
            payment_months=12,
        ),
        TODAY,
    )
    assert result.term_end == date(2027, 10, 14)
    assert result.prepaid is True


def test_minimum_term_still_wins_while_reachable():
    result = compute_deadline(
        terms(
            start=date(2026, 6, 1),
            min_term_months=24,
            renewal_months=None,
            notice=Notice(1, NoticeUnit.MONTHS),
            payment_months=12,
        ),
        TODAY,
    )
    assert result.term_end == date(2028, 5, 31)
    assert result.prepaid is False


def test_monthly_payment_stays_cancellable_any_month():
    result = compute_deadline(
        terms(
            start=date(2024, 1, 1),
            min_term_months=0,
            renewal_months=None,
            notice=Notice(1, NoticeUnit.MONTHS),
            basis=NoticeBasis.MONTH_END,
            payment_months=1,
            payment_due=date(2026, 1, 1),
        ),
        TODAY,
    )
    assert result.term_end == date(2026, 12, 31)
    assert result.prepaid is False


def test_due_date_replaces_missing_start_for_renewing_contract():
    """Kfz insurance paid in March, renews yearly; start date unknown."""
    result = compute_deadline(
        terms(
            start=None,
            min_term_months=12,
            renewal_months=12,
            notice=Notice(1, NoticeUnit.MONTHS),
            payment_months=12,
            payment_due=date(2027, 3, 1),  # next payment, in the future
        ),
        TODAY,
    )
    assert result.term_end == date(2027, 2, 28)
    assert result.last_cancellation_day == date(2027, 1, 31)
    assert result.assumed_start is True
    assert "angenommen" in result.rule


def test_due_date_does_not_override_known_start():
    result = compute_deadline(
        terms(start=date(2025, 1, 1), payment_months=12, payment_due=date(2026, 3, 1)),
        TODAY,
    )
    assert result.term_end == date(2027, 12, 31)
    assert result.assumed_start is False


def test_prepaid_without_any_anchor_has_no_deadline():
    result = compute_deadline(
        terms(start=None, renewal_months=None, payment_months=12),
        TODAY,
    )
    assert result.traffic_light == TrafficLight.GREY
    assert result.term_end is None


def test_not_cancellable_has_no_deadline_and_says_so():
    result = compute_deadline(
        terms(basis=NoticeBasis.NONE, notice=None, payment_months=12, payment_due=date(2026, 3, 1)),
        TODAY,
    )
    assert result.not_cancellable is True
    assert result.term_end is None and result.last_cancellation_day is None
    assert result.rule == "nicht kündbar (z. B. Steuer oder Gebühr)"


def test_cancelled_contract_ignores_payment_anchor():
    result = compute_deadline(
        terms(cancelled_to=date(2027, 2, 28), payment_months=12, payment_due=date(2026, 3, 1)),
        TODAY,
    )
    assert result.cancelled is True
    assert result.term_end == date(2027, 2, 28)


def test_cost_of_inaction_for_prepaid_year():
    assert cost_of_inaction(Decimal("50"), 1, 12) == Decimal("600.00")
