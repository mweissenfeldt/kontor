# ruff: noqa: E501
from datetime import date
from decimal import Decimal

from app.domain.optimization import (
    DOUBLE_INSURANCE,
    PRICE_ABOVE_BENCHMARK,
    PRICE_INCREASE,
    USAGE_REVIEW,
    ContractInfo,
    find_all,
)

TODAY = date(2026, 11, 11)
ALL_ON = {
    DOUBLE_INSURANCE: {"types": ["Haftpflicht", "Kfz-Versicherung"]},
    USAGE_REVIEW: {"months": 12, "areas": ["leisure"]},
    PRICE_INCREASE: {"percent": 10, "months": 12},
    PRICE_ABOVE_BENCHMARK: {},
}


def c(id, **kw) -> ContractInfo:
    base = dict(
        id=id,
        title=id.upper(),
        type_id="t-" + id,
        type_name="Haftpflicht",
        area="insurance",
        status="active",
        persons=frozenset(),
        objects=frozenset(),
        monthly_cost=Decimal("10"),
    )
    base.update(kw)
    return ContractInfo(**base)


def kinds(findings, contract_id):
    return sorted(f.kind for f in findings if f.contract_id == contract_id)


def test_double_insurance_same_person():
    a = c("a", type_id="haft", persons=frozenset({"marco"}), monthly_cost=Decimal("5"))
    b = c("b", type_id="haft", persons=frozenset({"marco", "anna"}), monthly_cost=Decimal("8"))
    other = c("x", type_id="haft", persons=frozenset({"kind"}))
    found = find_all([a, b, other], ALL_ON, TODAY)
    double = [f for f in found if f.kind == DOUBLE_INSURANCE]
    assert sorted(f.contract_id for f in double) == ["a", "b"]
    assert double[0].group == ("a", "b")
    assert all(f.saving == Decimal("60.00") for f in double)  # cheaper one, per year
    assert "B" in next(f for f in double if f.contract_id == "a").detail


def test_double_insurance_objects_decide_when_both_have_some():
    car1 = c(
        "k1",
        type_id="kfz",
        type_name="Kfz-Versicherung",
        persons=frozenset({"marco"}),
        objects=frozenset({"rover"}),
    )
    car2 = c(
        "k2",
        type_id="kfz",
        type_name="Kfz-Versicherung",
        persons=frozenset({"marco"}),
        objects=frozenset({"golf"}),
    )
    assert kinds(find_all([car1, car2], ALL_ON, TODAY), "k1") == []
    car3 = c("k3", type_id="kfz", type_name="Kfz-Versicherung", objects=frozenset({"rover"}))
    assert kinds(find_all([car1, car3], ALL_ON, TODAY), "k1") == [DOUBLE_INSURANCE]


def test_double_insurance_only_for_configured_types_and_running():
    a = c("a", type_id="z", type_name="Krankenzusatzversicherung", persons=frozenset({"m"}))
    b = c("b", type_id="z", type_name="Krankenzusatzversicherung", persons=frozenset({"m"}))
    assert find_all([a, b], ALL_ON, TODAY) == []  # several supplementary policies are common
    d = c("d", type_id="h", persons=frozenset({"m"}))
    e = c("e", type_id="h", persons=frozenset({"m"}), status="cancelled")
    assert find_all([d, e], ALL_ON, TODAY) == []


def test_usage_review_asks_without_recent_keep():
    never = c("n", area="leisure", monthly_cost=Decimal("12.99"))
    recent = c("r", area="leisure", last_keep=date(2026, 3, 1))
    old = c("o", area="leisure", last_keep=date(2025, 6, 1))
    found = find_all([never, recent, old], ALL_ON, TODAY)
    assert kinds(found, "n") == [USAGE_REVIEW] and kinds(found, "r") == []
    assert kinds(found, "o") == [USAGE_REVIEW]
    assert next(f for f in found if f.contract_id == "n").saving == Decimal("155.88")


def test_price_increase_from_history():
    history = [(date(2025, 1, 1), Decimal("40")), (date(2026, 7, 1), Decimal("46"))]
    up = c("p", area="energy", monthly_cost=Decimal("46"), monthly_history=history)
    f = find_all([up], ALL_ON, TODAY)
    assert kinds(f, "p") == [PRICE_INCREASE]
    assert f[0].saving == Decimal("72.00")
    assert "15" in f[0].detail and "01.07.2026" in f[0].detail
    small = c(
        "s",
        area="energy",
        monthly_history=[(date(2025, 1, 1), Decimal("40")), (date(2026, 7, 1), Decimal("42"))],
    )
    assert find_all([small], ALL_ON, TODAY) == []
    no_past = c("q", area="energy", monthly_history=[(date(2026, 11, 10), Decimal("40"))])
    assert find_all([no_past], ALL_ON, TODAY) == []


def test_price_above_monthly_benchmark():
    phone = c(
        "m", area="communication", monthly_cost=Decimal("25"), benchmark_monthly=Decimal("15")
    )
    f = find_all([phone], ALL_ON, TODAY)
    assert kinds(f, "m") == [PRICE_ABOVE_BENCHMARK]
    assert f[0].saving == Decimal("120.00")
    cheap = c(
        "ok", area="communication", monthly_cost=Decimal("12"), benchmark_monthly=Decimal("15")
    )
    assert find_all([cheap], ALL_ON, TODAY) == []


def test_price_above_unit_benchmark_uses_consumption():
    power = c(
        "e",
        area="energy",
        unit_price=Decimal("0.3450"),
        benchmark_unit_price=Decimal("0.30"),
        yearly_consumption_kwh=Decimal("3000"),
    )
    f = find_all([power], ALL_ON, TODAY)
    assert f[0].kind == PRICE_ABOVE_BENCHMARK and f[0].saving == Decimal("135.00")
    assert "34,5 ct/kWh" in f[0].detail
    unknown = c(
        "u", area="energy", unit_price=Decimal("0.40"), benchmark_unit_price=Decimal("0.30")
    )
    assert find_all([unknown], ALL_ON, TODAY)[0].saving is None


def test_dismissed_hints_stay_hidden_until_price_changes():
    history = [(date(2025, 1, 1), Decimal("40")), (date(2026, 7, 1), Decimal("46"))]
    seen = c(
        "p",
        monthly_cost=Decimal("46"),
        monthly_history=history,
        dismissed={PRICE_INCREASE: date(2026, 8, 1)},
    )
    assert find_all([seen], ALL_ON, TODAY) == []
    newer = c(
        "p",
        monthly_cost=Decimal("52"),
        monthly_history=[*history, (date(2026, 10, 1), Decimal("52"))],
        dismissed={PRICE_INCREASE: date(2026, 8, 1)},
    )
    assert kinds(find_all([newer], ALL_ON, TODAY), "p") == [PRICE_INCREASE]
    double = c(
        "a", type_id="h", persons=frozenset({"m"}), dismissed={DOUBLE_INSURANCE: date(2026, 1, 1)}
    )
    twin = c("b", type_id="h", persons=frozenset({"m"}))
    found = find_all([double, twin], ALL_ON, TODAY)
    assert kinds(found, "a") == [] and kinds(found, "b") == [DOUBLE_INSURANCE]


def test_disabled_rules_are_skipped():
    a = c("a", area="leisure")
    assert find_all([a], {USAGE_REVIEW: None}, TODAY) == []
