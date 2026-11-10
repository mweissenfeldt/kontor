"""Type-specific contract fields (SPEC.md: "Felddefinitionen je Vertragsart").

Each contract type defines its extra fields; the values live in
`contract.custom_fields` (JSONB). `clean` validates input against the
definitions and converts it to JSON-friendly values.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class FieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    MONEY = "money"
    DATE = "date"
    BOOL = "bool"
    SELECT = "select"


@dataclass(frozen=True)
class FieldDefinition:
    key: str
    label: str
    type: FieldType
    unit: str | None = None
    options: tuple[str, ...] = ()

    def to_json(self) -> dict:
        data: dict = {"key": self.key, "label": self.label, "type": self.type.value}
        if self.unit:
            data["unit"] = self.unit
        if self.options:
            data["options"] = list(self.options)
        return data

    @classmethod
    def from_json(cls, data: dict) -> FieldDefinition:
        return cls(
            key=data["key"],
            label=data["label"],
            type=FieldType(data["type"]),
            unit=data.get("unit"),
            options=tuple(data.get("options", ())),
        )


class FieldValidationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def _convert(definition: FieldDefinition, value: object) -> object:
    match definition.type:
        case FieldType.TEXT:
            return str(value).strip()
        case FieldType.NUMBER:
            if isinstance(value, bool):
                raise ValueError("Zahl erwartet")
            try:
                number = float(str(value).replace(",", "."))
            except ValueError as exc:
                raise ValueError("Zahl erwartet") from exc
            return int(number) if number.is_integer() and not isinstance(value, float) else number
        case FieldType.MONEY:
            try:
                amount = Decimal(str(value).replace(",", "."))
            except InvalidOperation as exc:
                raise ValueError("Betrag erwartet") from exc
            return str(amount.quantize(Decimal("0.01")))
        case FieldType.DATE:
            if isinstance(value, date):
                return value.isoformat()
            try:
                return date.fromisoformat(str(value)).isoformat()
            except ValueError as exc:
                raise ValueError("Datum im Format JJJJ-MM-TT erwartet") from exc
        case FieldType.BOOL:
            if not isinstance(value, bool):
                raise ValueError("Ja/Nein erwartet")
            return value
        case FieldType.SELECT:
            if value not in definition.options:
                raise ValueError(f"Erlaubt: {', '.join(definition.options)}")
            return value


def clean(definitions: list[FieldDefinition], values: dict[str, object]) -> dict[str, object]:
    by_key = {d.key: d for d in definitions}
    result: dict[str, object] = {}
    errors: dict[str, str] = {}
    for key, value in values.items():
        definition = by_key.get(key)
        if definition is None:
            errors[key] = "Unbekanntes Feld"
            continue
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        try:
            result[key] = _convert(definition, value)
        except ValueError as exc:
            errors[key] = str(exc)
    if errors:
        raise FieldValidationError(errors)
    return result
