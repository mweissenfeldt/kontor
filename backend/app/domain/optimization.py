"""Optimization hints (SPEC.md, Stufe 3 "Optimierung").

Pure module without database access. Four kinds, each configured as a check rule
record (enabled, params), so they can be switched off and tuned in the UI:

- double_insurance: two running contracts of the same type cover the same object (if
  both have objects) or the same person (holder/insured). Only for the configured
  types where one contract is normally enough (liability, household contents, building,
  legal costs, car); several supplementary health or life policies are common.
- usage_review: subscriptions without a "keep" decision in the last n months.
- price_increase: fixed monthly cost rose by more than x % compared with n months ago.
- price_above_benchmark: monthly cost or unit price above the contract type's
  reference value.

Savings are estimates per year. A hint the user dismissed stays hidden; price hints
come back when the price changes after the dismissal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from itertools import combinations

from dateutil.relativedelta import relativedelta

DOUBLE_INSURANCE = "double_insurance"
USAGE_REVIEW = "usage_review"
PRICE_INCREASE = "price_increase"
PRICE_ABOVE_BENCHMARK = "price_above_benchmark"
KINDS = (DOUBLE_INSURANCE, USAGE_REVIEW, PRICE_INCREASE, PRICE_ABOVE_BENCHMARK)
# Contract types where one contract per person or object is normally enough.
DOUBLE_TYPES = ["Haftpflicht", "Hausrat", "Wohngebäude", "Rechtsschutz", "Kfz-Versicherung"]
PRICE_KINDS = (PRICE_INCREASE, PRICE_ABOVE_BENCHMARK)

CENT = Decimal("0.01")


@dataclass(frozen=True)
class ContractInfo:
    id: str
    title: str
    type_id: str | None
    area: str | None
    status: str
    type_name: str | None = None
    persons: frozenset[str] = frozenset()
    objects: frozenset[str] = frozenset()
    monthly_cost: Decimal | None = None
    # Fixed monthly cost from each price change on: [(valid_from, monthly)], ascending.
    monthly_history: list[tuple[date, Decimal]] = field(default_factory=list)
    unit_price: Decimal | None = None  # € per kWh
    yearly_consumption_kwh: Decimal | None = None
    benchmark_monthly: Decimal | None = None
    benchmark_unit_price: Decimal | None = None
    last_keep: date | None = None
    dismissed: dict[str, date] = field(default_factory=dict)


@dataclass(frozen=True)
class Finding:
    contract_id: str
    kind: str
    detail: str
    saving: Decimal | None  # per year
    related: tuple[str, ...] = ()
    group: tuple[str, ...] = ()  # same hint shown on several contracts (double insurance)


def _money(value: Decimal) -> str:
    text = f"{value.quantize(CENT):,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _num(value: Decimal) -> str:
    text = f"{value.normalize():f}"
    return text.replace(".", ",")


def _date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _yearly(c: ContractInfo) -> Decimal | None:
    return (c.monthly_cost * 12).quantize(CENT) if c.monthly_cost is not None else None


def _monthly_at(history: list[tuple[date, Decimal]], at: date) -> Decimal | None:
    value = None
    for valid_from, monthly in history:
        if valid_from <= at:
            value = monthly
    return value


def _latest_change(c: ContractInfo) -> date | None:
    return c.monthly_history[-1][0] if c.monthly_history else None


def _double_insurance(contracts: list[ContractInfo], params: dict, today: date):
    types = {t.lower() for t in params.get("types", DOUBLE_TYPES)}
    running = [
        c
        for c in contracts
        if c.status == "active" and c.type_id and (c.type_name or "").lower() in types
    ]
    pairs: dict[str, set[str]] = {}
    for a, b in combinations(running, 2):
        if a.type_id != b.type_id:
            continue
        if a.objects and b.objects:
            same = bool(a.objects & b.objects)
        else:
            same = bool(a.persons & b.persons)
        if same:
            pairs.setdefault(a.id, set()).add(b.id)
            pairs.setdefault(b.id, set()).add(a.id)
    by_id = {c.id: c for c in running}
    findings = []
    for contract_id, others in pairs.items():
        group = tuple(sorted({contract_id, *others}))
        costs = [y for y in (_yearly(by_id[i]) for i in group) if y is not None]
        names = ", ".join(by_id[i].title for i in sorted(others, key=lambda i: by_id[i].title))
        findings.append(
            Finding(
                contract_id=contract_id,
                kind=DOUBLE_INSURANCE,
                detail=f"Gleiche Versicherungsart wie {names}.",
                saving=min(costs) if costs else None,
                related=tuple(sorted(others)),
                group=group,
            )
        )
    return findings


def _usage_review(contracts: list[ContractInfo], params: dict, today: date):
    areas = set(params.get("areas", ["leisure"]))
    months = int(params.get("months", 12))
    since = today - relativedelta(months=months)
    findings = []
    for c in contracts:
        if c.status != "active" or c.area not in areas or not c.monthly_cost:
            continue
        if c.last_keep is not None and c.last_keep >= since:
            continue
        detail = (
            f"Zuletzt am {_date(c.last_keep)} bestätigt."
            if c.last_keep
            else "Noch nie als „Behalten“ bestätigt."
        )
        findings.append(Finding(c.id, USAGE_REVIEW, detail, _yearly(c)))
    return findings


def _price_increase(contracts: list[ContractInfo], params: dict, today: date):
    limit = Decimal(str(params.get("percent", 10)))
    months = int(params.get("months", 12))
    findings = []
    for c in contracts:
        if c.status not in ("active", "draft") or len(c.monthly_history) < 2:
            continue
        now = _monthly_at(c.monthly_history, today)
        before = _monthly_at(c.monthly_history, today - relativedelta(months=months))
        if not now or not before or now <= before:
            continue
        percent = (now - before) / before * 100
        if percent <= limit:
            continue
        changed = _latest_change(c)
        detail = (
            f"Seit {_date(changed)} {_num(percent.quantize(Decimal('1')))} % teurer "
            f"({_money(before)} → {_money(now)} im Monat)."
        )
        findings.append(Finding(c.id, PRICE_INCREASE, detail, ((now - before) * 12).quantize(CENT)))
    return findings


def _ct(value: Decimal) -> str:
    return _num((value * 100).quantize(Decimal("0.1"))) + " ct/kWh"


def _above_benchmark(contracts: list[ContractInfo], params: dict, today: date):
    findings = []
    for c in contracts:
        if c.status not in ("active", "draft"):
            continue
        monthly, bench = c.monthly_cost, c.benchmark_monthly
        unit, bench_unit = c.unit_price, c.benchmark_unit_price
        if bench and monthly and monthly > bench:
            detail = f"{_money(monthly)} im Monat, Vergleichswert {_money(bench)}."
            saving = ((monthly - bench) * 12).quantize(CENT)
            findings.append(Finding(c.id, PRICE_ABOVE_BENCHMARK, detail, saving))
        elif bench_unit and unit and unit > bench_unit:
            detail = f"Arbeitspreis {_ct(unit)}, Vergleichswert {_ct(bench_unit)}"
            saving = None
            if c.yearly_consumption_kwh:
                kwh = c.yearly_consumption_kwh
                saving = ((unit - bench_unit) * kwh).quantize(CENT)
                detail += f" (bei {_num(kwh.quantize(Decimal('1')))} kWh im Jahr)"
            findings.append(Finding(c.id, PRICE_ABOVE_BENCHMARK, detail + ".", saving))
    return findings


_RULES = {
    DOUBLE_INSURANCE: _double_insurance,
    USAGE_REVIEW: _usage_review,
    PRICE_INCREASE: _price_increase,
    PRICE_ABOVE_BENCHMARK: _above_benchmark,
}


def _hidden(c: ContractInfo, kind: str) -> bool:
    dismissed = c.dismissed.get(kind)
    if dismissed is None:
        return False
    if kind in PRICE_KINDS:
        changed = _latest_change(c)
        return changed is None or changed <= dismissed
    return True


def find_all(
    contracts: list[ContractInfo],
    rules: dict[str, dict | None],
    today: date,
    respect_dismissed: bool = True,
) -> list[Finding]:
    """Findings of all enabled kinds (`rules`: kind -> params, None = off)."""
    by_id = {c.id: c for c in contracts}
    findings = []
    for kind in KINDS:
        params = rules.get(kind)
        if params is None:
            continue
        for finding in _RULES[kind](contracts, params, today):
            if respect_dismissed and _hidden(by_id[finding.contract_id], kind):
                continue
            findings.append(finding)
    return findings
