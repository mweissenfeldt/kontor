from datetime import date

from app.domain.checks import CONSUMER_AUTO_RENEWAL, CheckRule, ContractFacts, evaluate
from app.domain.deadlines import Notice, NoticeUnit

RULE = CheckRule(
    kind=CONSUMER_AUTO_RENEWAL,
    label="Verbraucherverträge ab 01.03.2022",
    message="Regel bitte prüfen: Verlängerung nur noch unbefristet mit höchstens "
    "einem Monat Kündigungsfrist.",
    params={"since": "2022-03-01", "max_notice_months": 1, "exempt_areas": ["insurance"]},
)


def facts(**overrides) -> ContractFacts:
    base = dict(
        contract_date=date(2023, 5, 1),
        start=date(2023, 6, 1),
        renewal_months=12,
        notice=Notice(3, NoticeUnit.MONTHS),
        area="communication",
    )
    base.update(overrides)
    return ContractFacts(**base)


def test_yearly_renewal_after_cutoff_is_flagged():
    assert evaluate([RULE], facts()) == [RULE.message]


def test_contract_before_cutoff_is_fine():
    assert evaluate([RULE], facts(contract_date=date(2021, 12, 1))) == []


def test_start_date_is_used_when_contract_date_is_missing():
    assert evaluate([RULE], facts(contract_date=None, start=date(2022, 3, 1))) == [RULE.message]


def test_indefinite_with_one_month_notice_is_fine():
    assert evaluate([RULE], facts(renewal_months=None, notice=Notice(1, NoticeUnit.MONTHS))) == []


def test_indefinite_with_long_notice_is_flagged():
    assert evaluate([RULE], facts(renewal_months=None, notice=Notice(3, NoticeUnit.MONTHS))) == [
        RULE.message
    ]


def test_four_weeks_notice_counts_as_one_month_at_most():
    assert evaluate([RULE], facts(renewal_months=None, notice=Notice(4, NoticeUnit.WEEKS))) == []
    assert evaluate([RULE], facts(renewal_months=None, notice=Notice(30, NoticeUnit.DAYS))) == []


def test_insurance_is_exempt():
    assert evaluate([RULE], facts(area="insurance")) == []


def test_disabled_rule_is_ignored():
    disabled = CheckRule(**{**RULE.__dict__, "enabled": False})
    assert evaluate([disabled], facts()) == []


def test_unknown_rule_kind_is_ignored():
    other = CheckRule(kind="something_new", label="x", message="y", params={})
    assert evaluate([other], facts()) == []


def test_missing_dates_give_no_hint():
    assert evaluate([RULE], facts(contract_date=None, start=None)) == []


# --- parameters ------------------------------------------------------------------

import pytest  # noqa: E402

from app.domain.checks import ParamsError, check_params, describe, matches  # noqa: E402


def test_params_are_normalized():
    assert check_params(
        CONSUMER_AUTO_RENEWAL,
        {
            "since": "2022-03-01",
            "max_notice_months": "2",
            "exempt_areas": ["insurance", "insurance"],
        },
    ) == {"since": "2022-03-01", "max_notice_months": 2, "exempt_areas": ["insurance"]}


def test_params_defaults_fill_gaps():
    assert check_params(CONSUMER_AUTO_RENEWAL, {"since": "2022-03-01"}) == {
        "since": "2022-03-01",
        "max_notice_months": 1,
        "exempt_areas": [],
    }


@pytest.mark.parametrize(
    "params, word",
    [
        ({}, "Stichtag"),
        ({"since": "01.03.2022"}, "Stichtag"),
        ({"since": "2022-03-01", "max_notice_months": 0}, "Monate"),
        ({"since": "2022-03-01", "max_notice_months": "viel"}, "Monate"),
        ({"since": "2022-03-01", "max_notice_months": 25}, "Monate"),
        ({"since": "2022-03-01", "exempt_areas": "insurance"}, "Bereiche"),
    ],
)
def test_invalid_params_are_refused(params, word):
    with pytest.raises(ParamsError) as exc:
        check_params(CONSUMER_AUTO_RENEWAL, params)
    assert word in str(exc.value)


def test_unknown_kind_keeps_params():
    assert check_params("something_new", {"a": 1}) == {"a": 1}


def test_describe_uses_parameters():
    text = describe(CONSUMER_AUTO_RENEWAL, RULE.params)
    assert "01.03.2022" in text and "1 Monat" in text
    assert "2 Monate" in describe(CONSUMER_AUTO_RENEWAL, {**RULE.params, "max_notice_months": 2})
    assert describe("something_new", {}) == ""


def test_matches_ignores_enabled_flag():
    disabled = CheckRule(**{**RULE.__dict__, "enabled": False})
    assert matches(disabled, facts()) is True
    assert matches(RULE, facts(area="insurance")) is False
