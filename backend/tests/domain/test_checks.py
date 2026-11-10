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
