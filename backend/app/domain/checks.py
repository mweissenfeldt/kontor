"""Check rules: hints on contract terms, not legal advice (SPEC.md, "Prüfregeln").

The rule logic per kind lives here; which rules are active and their
parameters (cut-off dates, exempt areas, wording) are records in the database
so they can be adjusted without a code change.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.domain.deadlines import Notice, NoticeUnit

CONSUMER_AUTO_RENEWAL = "consumer_auto_renewal"


@dataclass(frozen=True)
class CheckRule:
    kind: str
    label: str
    message: str
    params: dict = field(default_factory=dict)
    enabled: bool = True


@dataclass(frozen=True)
class ContractFacts:
    contract_date: date | None
    start: date | None
    renewal_months: int | None
    notice: Notice | None
    area: str | None


def _notice_exceeds_months(notice: Notice, months: int) -> bool:
    """True if the notice period is longer than `months` (4 weeks / 31 days count as 1)."""
    match notice.unit:
        case NoticeUnit.MONTHS:
            return notice.amount > months
        case NoticeUnit.WEEKS:
            return notice.amount > months * 4
        case NoticeUnit.DAYS:
            return notice.amount > months * 31


def _consumer_auto_renewal(rule: CheckRule, facts: ContractFacts) -> bool:
    """BGB § 309 Nr. 9 (since 01.03.2022): tacit renewal only indefinitely, max. 1 month notice."""
    if facts.area in rule.params.get("exempt_areas", []):
        return False
    concluded = facts.contract_date or facts.start
    if concluded is None or concluded < date.fromisoformat(rule.params["since"]):
        return False
    if facts.renewal_months:
        return True
    max_months = rule.params.get("max_notice_months", 1)
    return facts.notice is not None and _notice_exceeds_months(facts.notice, max_months)


_CHECKS: dict[str, Callable[[CheckRule, ContractFacts], bool]] = {
    CONSUMER_AUTO_RENEWAL: _consumer_auto_renewal,
}


def evaluate(rules: list[CheckRule], facts: ContractFacts) -> list[str]:
    """Messages of all enabled rules that apply to the contract."""
    return [
        rule.message
        for rule in rules
        if rule.enabled and rule.kind in _CHECKS and _CHECKS[rule.kind](rule, facts)
    ]
