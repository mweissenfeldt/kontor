"""Rules for editing contract types (Stammdaten → Vertragsarten).

- Default terms only hold fields the deadline engine knows, with valid values;
  a notice period needs both number and unit.
- A field definition that contracts already use may get a new label, unit or
  options, but must not disappear or change its type: the stored values would
  no longer validate and those contracts could not be saved.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.custom_fields import FieldDefinition
from app.domain.deadlines import NoticeBasis, NoticeUnit

_INT_TERMS = {
    "min_term_months": (0, 600),
    "renewal_months": (1, 600),
    "notice_amount": (1, 730),
}


class TermsError(ValueError):
    pass


def check_default_terms(terms: dict) -> dict:
    """Validated copy of the default terms; empty values are dropped."""
    result: dict = {}
    for key, value in terms.items():
        if value is None or value == "":
            continue
        if key in _INT_TERMS:
            low, high = _INT_TERMS[key]
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise TermsError(f"{key}: ganze Zahl zwischen {low} und {high} erwartet")
        elif key == "notice_unit":
            if value not in {u.value for u in NoticeUnit}:
                raise TermsError("notice_unit: days, weeks oder months erwartet")
        elif key == "notice_basis":
            if value not in {b.value for b in NoticeBasis}:
                raise TermsError("notice_basis: unbekannte Fristart")
        else:
            raise TermsError(f"{key}: unbekannte Vorgabe")
        result[key] = value
    if ("notice_amount" in result) != ("notice_unit" in result):
        raise TermsError("Kündigungsfrist: Zahl und Einheit angeben")
    return result


@dataclass(frozen=True)
class FieldChanges:
    removed: list[FieldDefinition]
    retyped: list[FieldDefinition]


def field_changes(old: list[dict], new: list[dict]) -> FieldChanges:
    """Fields that would vanish or change type when `old` is replaced by `new`."""
    before = {d.key: d for d in (FieldDefinition.from_json(x) for x in old)}
    after = {d.key: d for d in (FieldDefinition.from_json(x) for x in new)}
    removed = [d for k, d in before.items() if k not in after]
    retyped = [d for k, d in before.items() if k in after and after[k].type != d.type]
    return FieldChanges(removed, retyped)


def make_key(name: str, taken: set[str], max_length: int = 32) -> str:
    """Stable key from a display name: "Haus & Garten" → "haus_garten" (unique in `taken`)."""
    base = name.lower()
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        base = base.replace(umlaut, plain)
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[: max_length - 3] or "bereich"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key
