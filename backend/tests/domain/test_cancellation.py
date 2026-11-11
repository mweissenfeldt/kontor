from datetime import date

import pytest

from app.domain.cancellation import LetterError, build_letter, city_from

BASE = dict(
    sender_name="Marco Weissenfeldt",
    sender_address="Bocksberg 20b\n22395 Hamburg",
    recipient_name="CA Auto Bank",
    recipient_address="Salzstr. 138\n74076 Heilbronn",
    contract_title="Leasing Range Rover",
    contract_number="5000236422",
    customer_number=None,
    today=date(2026, 11, 11),
)


def test_city_from_last_address_line():
    assert city_from("Bocksberg 20b\n22395 Hamburg") == "Hamburg"
    assert city_from("Musterweg 1, 80331 München") == "München"
    assert city_from("Postfach 12\nD-10115 Berlin") == "Berlin"
    assert city_from("") is None


def test_letter_with_date():
    letter = build_letter(**BASE, cancel_to=date(2027, 3, 30))
    assert letter.place_date == "Hamburg, 11.11.2026"
    assert letter.subject == "Kündigung: Leasing Range Rover"
    assert letter.reference_lines == ["Vertragsnummer: 5000236422"]
    assert (
        "fristgerecht zum 30.03.2027, hilfsweise zum nächstmöglichen Termin" in letter.paragraphs[0]
    )
    assert any("schriftlich" in p for p in letter.paragraphs)
    assert letter.sender_lines == ["Marco Weissenfeldt", "Bocksberg 20b", "22395 Hamburg"]
    assert letter.recipient_lines[0] == "CA Auto Bank"
    assert letter.signature == "Marco Weissenfeldt"


def test_letter_without_date_and_with_mandate():
    letter = build_letter(
        **{**BASE, "customer_number": "K-77"}, cancel_to=None, mandate_reference="M-1"
    )
    assert "zum nächstmöglichen Termin" in letter.paragraphs[0]
    assert "hilfsweise" not in letter.paragraphs[0]
    assert letter.reference_lines == ["Vertragsnummer: 5000236422", "Kundennummer: K-77"]
    assert any("M-1" in p and "Lastschrift" in p for p in letter.paragraphs)


def test_own_text_replaces_paragraphs():
    letter = build_letter(**BASE, cancel_to=None, paragraphs=["Erster Absatz.", "  ", "Zweiter."])
    assert letter.paragraphs == ["Erster Absatz.", "Zweiter."]


@pytest.mark.parametrize(
    "field", ["sender_name", "sender_address", "recipient_name", "recipient_address"]
)
def test_required_fields(field):
    with pytest.raises(LetterError) as exc:
        build_letter(**{**BASE, field: "  "}, cancel_to=None)
    assert field in exc.value.errors
