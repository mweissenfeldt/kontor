from datetime import date
from decimal import Decimal

import pytest

from app.domain.custom_fields import FieldDefinition, FieldType, FieldValidationError, clean

DEFS = [
    FieldDefinition("sum_insured", "Versicherungssumme", FieldType.MONEY),
    FieldDefinition("living_space", "Wohnfläche", FieldType.NUMBER, unit="m²"),
    FieldDefinition("elementary", "Elementar", FieldType.BOOL),
    FieldDefinition("guarantee_until", "Preisgarantie bis", FieldType.DATE),
    FieldDefinition("plate", "Kennzeichen", FieldType.TEXT),
    FieldDefinition("cover", "Kasko-Art", FieldType.SELECT, options=("Teilkasko", "Vollkasko")),
]


def test_values_are_converted_to_json_friendly_types():
    result = clean(
        DEFS,
        {
            "sum_insured": "65000",
            "living_space": 120.5,
            "elementary": True,
            "guarantee_until": "2027-06-30",
            "plate": "  HH-AB 123 ",
            "cover": "Vollkasko",
        },
    )
    assert result == {
        "sum_insured": "65000.00",
        "living_space": 120.5,
        "elementary": True,
        "guarantee_until": "2027-06-30",
        "plate": "HH-AB 123",
        "cover": "Vollkasko",
    }


def test_empty_values_are_dropped():
    assert clean(DEFS, {"plate": "", "sum_insured": None}) == {}


def test_date_and_decimal_objects_are_accepted():
    assert clean(DEFS, {"guarantee_until": date(2027, 1, 1), "sum_insured": Decimal("1.5")}) == {
        "guarantee_until": "2027-01-01",
        "sum_insured": "1.50",
    }


def test_unknown_field_is_rejected():
    with pytest.raises(FieldValidationError) as exc:
        clean(DEFS, {"color": "rot"})
    assert exc.value.errors == {"color": "Unbekanntes Feld"}


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sum_insured", "viel"),
        ("living_space", "groß"),
        ("elementary", "ja"),
        ("guarantee_until", "30.06.2027"),
        ("cover", "Haftpflicht"),
    ],
)
def test_invalid_values_are_reported_per_field(key, value):
    with pytest.raises(FieldValidationError) as exc:
        clean(DEFS, {key: value})
    assert key in exc.value.errors


def test_definitions_round_trip_through_json():
    raw = [d.to_json() for d in DEFS]
    assert [FieldDefinition.from_json(r) for r in raw] == DEFS
