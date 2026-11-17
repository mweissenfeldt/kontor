from app.domain.custom_fields import FieldType
from app.domain.extraction import (
    UNVERIFIED_CONFIDENCE,
    DiffStatus,
    compare,
    needs_fallback,
    parse_date,
    parse_money,
    parse_number,
    parse_response,
    parse_value,
    response_schema,
    select_text,
    targets_for,
)

LEASING = [
    {"key": "rate", "type": "money", "unit": "€/Monat", "label": "Rate"},
    {"key": "free_km", "type": "number", "unit": "km", "label": "Freikilometer"},
    {"key": "gap", "type": "bool", "label": "GAP-Versicherung"},
]

DOCUMENT = """Leasingvertrag vom 17.02.2022
Vertragsnummer: 5000236422

Leasingrate monatlich inkl. MwSt. 497,71 EUR
Vereinbarte Gesamtfahrleistung 50.000 km - Laufzeit 48 Monate
"""


def _targets():
    return targets_for(LEASING)


def test_targets_include_type_fields_with_prefix():
    keys = [t.key for t in _targets()]
    assert "contract_number" in keys
    assert "custom_fields.rate" in keys
    gap = next(t for t in _targets() if t.key == "custom_fields.gap")
    assert gap.type == FieldType.SELECT and gap.options == ("ja", "nein")


def test_schema_requires_every_field():
    schema = response_schema(_targets())
    assert set(schema["required"]) == {t.key for t in _targets()}
    assert schema["additionalProperties"] is False


def test_parse_german_dates():
    assert parse_date("17.02.2022") == "2022-02-17"
    assert parse_date("2022-02-17") == "2022-02-17"
    assert parse_date("am 1.3.22") == "2022-03-01"
    assert parse_date("31.02.2022") is None
    assert parse_date("Februar") is None


def test_parse_money_formats():
    assert parse_money("497,71 EUR") == "497.71"
    assert parse_money("1.234,56 €") == "1234.56"
    assert parse_money("1,234.56") == "1234.56"
    assert parse_money("497.71") == "497.71"
    assert parse_money("5.000") == "5000.00"
    assert parse_money("kostenlos") is None


def test_parse_numbers_with_units():
    assert parse_number("48 Monate", "min_term_months") == 48
    assert parse_number("2 Jahre", "min_term_months") == 24
    assert parse_number("vierteljährlich", "payment_frequency_months") == 3
    assert parse_number("50.000 km", "custom_fields.free_km") == 50000
    assert parse_number("2,5 Jahre", "renewal_months") == 30
    assert parse_number("ohne", "min_term_months") is None


def test_parse_notice_unit_and_empty_values():
    unit = next(t for t in _targets() if t.key == "notice_unit")
    assert parse_value(unit, "Monate") == "months"
    assert parse_value(unit, "months") == "months"
    assert parse_value(unit, "Quartal") is None
    number = next(t for t in _targets() if t.key == "min_term_months")
    assert parse_value(number, "null") is None
    assert parse_value(number, "") is None


def test_unverified_source_caps_confidence():
    data = {
        "contract_number": {
            "value": "5000236422",
            "source_text": "Vertragsnummer: 5000236422",
            "confidence": 0.95,
        },
        "price_amount": {
            "value": "584,42",
            "source_text": "Rate 584,42 EUR",  # not in the document
            "confidence": 0.9,
        },
        "start_date": {"value": None, "source_text": None, "confidence": 0.8},
    }
    by_key = {s.key: s for s in parse_response(_targets(), data, DOCUMENT)}
    assert by_key["contract_number"].verified
    assert by_key["contract_number"].confidence == 0.95
    assert not by_key["price_amount"].verified
    assert by_key["price_amount"].value == "584.42"
    assert by_key["price_amount"].confidence == UNVERIFIED_CONFIDENCE
    assert by_key["start_date"].value is None
    assert by_key["start_date"].confidence == 0.0
    # Missing keys in the answer count as "not found".
    assert by_key["mandate_reference"].value is None


def test_frequency_word_in_source_wins_over_value():
    data = {
        "payment_frequency_months": field_("12", "48 monatliche Gesamtraten"),
        "price_amount": field_("497,71", "Leasingrate monatlich inkl. MwSt. 497,71 EUR"),
    }
    text = DOCUMENT + "\n48 monatliche Gesamtraten"
    by_key = {s.key: s for s in parse_response(_targets(), data, text)}
    assert by_key["payment_frequency_months"].value == 1


def field_(value, source, confidence=0.9):
    return {"value": value, "source_text": source, "confidence": confidence}


def test_source_match_ignores_whitespace_and_punctuation():
    data = {
        "custom_fields.free_km": {
            "value": "50000",
            "source_text": "Gesamtfahrleistung 50.000km",
            "confidence": 0.8,
        }
    }
    s = next(s for s in parse_response(_targets(), data, DOCUMENT) if s.key.endswith("free_km"))
    assert s.verified


def test_compare_statuses():
    data = {
        "contract_number": {"value": "5000 236 422", "source_text": "5000236422", "confidence": 1},
        "price_amount": {"value": "497,71", "source_text": "497,71 EUR", "confidence": 1},
        "contract_date": {"value": "17.02.2022", "source_text": "17.02.2022", "confidence": 1},
        "min_term_months": {"value": "48", "source_text": "Laufzeit 48 Monate", "confidence": 1},
    }
    targets = _targets()
    suggestions = parse_response(targets, data, DOCUMENT)
    current = {
        "contract_number": "5000236422",
        "price_amount": "584.42",
        "min_term_months": 48,
        "mandate_reference": "ABC",
    }
    diffs = {d.key: d.status for d in compare(targets, suggestions, current)}
    assert diffs["contract_number"] == DiffStatus.SAME
    assert diffs["price_amount"] == DiffStatus.DIFFERS
    assert diffs["contract_date"] == DiffStatus.NEW
    assert diffs["min_term_months"] == DiffStatus.SAME
    assert diffs["mandate_reference"] == DiffStatus.ONLY_KONTOR
    assert diffs["customer_number"] == DiffStatus.EMPTY


def test_fallback_when_thin_or_unsure():
    targets = _targets()
    sure = {
        k: {"value": v, "source_text": v, "confidence": 0.9}
        for k, v in [
            ("contract_number", "5000236422"),
            ("price_amount", "497,71"),
            ("contract_date", "17.02.2022"),
        ]
    }
    assert not needs_fallback(parse_response(targets, sure, DOCUMENT), threshold=0.6)
    thin = {"contract_number": sure["contract_number"]}
    assert needs_fallback(parse_response(targets, thin, DOCUMENT), threshold=0.6)
    unsure = {k: {**v, "confidence": 0.4} for k, v in sure.items()}
    assert needs_fallback(parse_response(targets, unsure, DOCUMENT), threshold=0.6)


def test_select_text_keeps_short_documents():
    assert select_text(DOCUMENT, 10_000) == DOCUMENT


def test_select_text_prefers_data_passages():
    filler = "\n\n".join(
        "Allgemeine Hinweise zur Nutzung des Fahrzeugs und zur Pflege." for _ in range(60)
    )
    data = "Leasingrate monatlich 497,71 EUR, Vertragsnummer 5000236422, Laufzeit 48 Monate"
    text = "Kopf des Dokuments\n\n" + filler + "\n\n" + data + "\n\n" + filler
    picked = select_text(text, 1500)
    assert len(picked) <= 1500
    assert picked.startswith("Kopf des Dokuments")
    assert data in picked


def test_end_date_not_after_contract_date_is_flagged():
    targets = targets_for(LEASING + [{"key": "term_end", "type": "date", "label": "Laufzeitende"}])
    text = DOCUMENT + "\nRückgabe am 31.03.2027"
    data = {
        "contract_date": field_("2022-02-17", "Leasingvertrag vom 17.02.2022"),
        "custom_fields.term_end": field_("2022-02-17", "Leasingvertrag vom 17.02.2022", 0.95),
    }
    by_key = {s.key: s for s in parse_response(targets, data, text)}
    end = by_key["custom_fields.term_end"]
    assert end.confidence == UNVERIFIED_CONFIDENCE
    assert end.note == "Datum liegt nicht nach Vertragsdatum oder -beginn"
    assert by_key["contract_date"].note is None

    data["custom_fields.term_end"] = field_("2027-03-31", "Rückgabe am 31.03.2027", 0.9)
    ok = {s.key: s for s in parse_response(targets, data, text)}["custom_fields.term_end"]
    assert ok.confidence == 0.9 and ok.note is None


def test_end_date_checked_against_start_date_too():
    targets = targets_for([{"key": "return_date", "type": "date", "label": "Rückgabedatum"}])
    text = "Beginn 01.04.2023, Rückgabe 01.03.2023"
    data = {
        "start_date": field_("2023-04-01", "Beginn 01.04.2023"),
        "custom_fields.return_date": field_("2023-03-01", "Rückgabe 01.03.2023"),
    }
    s = {x.key: x for x in parse_response(targets, data, text)}["custom_fields.return_date"]
    assert s.note is not None


def test_end_date_without_reference_dates_is_left_alone():
    targets = targets_for([{"key": "return_date", "type": "date", "label": "Rückgabedatum"}])
    data = {"custom_fields.return_date": field_("2023-03-01", "Rückgabe 01.03.2023")}
    s = {x.key: x for x in parse_response(targets, data, "Rückgabe 01.03.2023")}[
        "custom_fields.return_date"
    ]
    assert s.note is None and s.confidence == 0.9


# --- new contracts from a document ------------------------------------------------

from app.domain.extraction import (  # noqa: E402
    TYPE_KEY,
    classification_target,
    match_person,
    suggest_title,
    type_from,
)


def test_classification_target_offers_household_types():
    target = classification_target(["Hausrat", "Leasing/Finanzierung", "Strom"])
    assert target.key == TYPE_KEY
    assert target.options == ("Hausrat", "Leasing/Finanzierung", "Strom")


def test_type_from_suggestion_matches_case_insensitively():
    types = {"Leasing/Finanzierung": 1, "Hausrat": 2}
    data = {TYPE_KEY: field_("leasing/finanzierung", "Leasingvertrag", 0.9)}
    suggestions = parse_response([classification_target(list(types))], data, "Leasingvertrag")
    assert suggestions[0].value == "Leasing/Finanzierung"
    assert type_from(suggestions, types) == 1
    assert type_from([], types) is None


def test_match_person_finds_household_member_in_text():
    text = "Leasingnehmer\nName: Weissenfeldt\nVorname: Marco\nfür Herr Marco Weissenfeldt"
    assert match_person(text, ["Anna Muster", "Marco Weissenfeldt"]) == "Marco Weissenfeldt"
    assert (
        match_person("Weissenfeldt, Anna", ["Anna Muster", "Marco"])
        == "Anna Muster"
    )
    assert match_person("keine Namen", ["Marco Weissenfeldt"]) is None
    # A shared last name alone decides nothing.
    assert (
        match_person("Familie Weissenfeldt", ["Anna Muster", "Marco Weissenfeldt"]) is None
    )


def test_suggest_title():
    assert (
        suggest_title("CA Auto Bank", "Leasing/Finanzierung")
        == "CA Auto Bank – Leasing/Finanzierung"
    )
    assert suggest_title(None, "Hausrat") == "Hausrat"
    assert suggest_title("Telekom", None) == "Telekom"
    assert suggest_title(None, None) == "Neuer Vertrag"


def test_computed_date_not_in_quote_is_flagged():
    targets = targets_for([{"key": "term_end", "type": "date", "label": "Laufzeitende"}])
    text = "Laufzeit des Kreditvertrags 48 Monate"
    data = {"custom_fields.term_end": field_("2026-08-17", "Laufzeit des Kreditvertrags 48 Monate")}
    s = {x.key: x for x in parse_response(targets, data, text)}["custom_fields.term_end"]
    assert s.confidence == UNVERIFIED_CONFIDENCE
    assert s.note == "Wert steht nicht in der Fundstelle"


def test_money_in_quote_passes_and_missing_money_is_flagged():
    targets = targets_for([])
    text = "Leasingrate monatlich inkl. MwSt. 497,71 EUR"
    ok = parse_response(targets, {"price_amount": field_("497.71", text)}, text)
    assert next(s for s in ok if s.key == "price_amount").note is None
    bad = parse_response(targets, {"price_amount": field_("584.42", text)}, text)
    assert next(s for s in bad if s.key == "price_amount").note is not None


def test_type_money_field_needs_its_name_in_the_quote():
    targets = targets_for(
        LEASING + [{"key": "residual_value", "type": "money", "label": "Restwert"}]
    )
    text = "Gesamtbetrag 28.890,08 EUR\n48 monatliche Gesamtraten in Höhe von jeweils 497,71 EUR"
    data = {
        "custom_fields.residual_value": field_("28890.08", "Gesamtbetrag 28.890,08 EUR"),
        "custom_fields.rate": field_(
            "497.71", "48 monatliche Gesamtraten in Höhe von jeweils 497,71 EUR"
        ),
    }
    by_key = {s.key: s for s in parse_response(targets, data, text)}
    assert by_key["custom_fields.residual_value"].note == "Feldname steht nicht in der Fundstelle"
    assert by_key["custom_fields.rate"].note is None


# --- payment due date ("Fällig am") -----------------------------------------------

INSURANCE = """Versicherungsschein Nr. 123456
Versicherungsbeginn 01.03.2023
Hauptfälligkeit 01.03.
Zahlungsweise jährlich, Beitrag 312,40 EUR
"""


def _by_key(data, document, targets=None):
    return {s.key: s for s in parse_response(targets or targets_for([]), data, document)}


def test_due_date_is_a_target():
    due = next(t for t in targets_for([]) if t.key == "payment_due_date")
    assert due.type == FieldType.DATE
    assert due.label == "Fällig am"


def test_due_date_without_year_takes_the_start_year():
    data = {
        "start_date": field_("01.03.2023", "Versicherungsbeginn 01.03.2023"),
        "payment_due_date": field_("01.03.", "Hauptfälligkeit 01.03."),
    }
    due = _by_key(data, INSURANCE)["payment_due_date"]
    assert due.value == "2023-03-01"
    assert due.verified and due.note is None
    assert due.confidence == 0.9


def test_due_date_without_year_and_without_reference_takes_this_year():
    from datetime import date

    data = {"payment_due_date": field_("15.10.", "Hauptfälligkeit 15.10.")}
    due = _by_key(data, "Hauptfälligkeit 15.10.")["payment_due_date"]
    assert due.value == f"{date.today().year}-10-15"


def test_due_date_with_full_date():
    text = "Die erste Rate ist am 15.04.2023 fällig."
    data = {"payment_due_date": field_("15.04.2023", "erste Rate ist am 15.04.2023 fällig")}
    assert _by_key(data, text)["payment_due_date"].value == "2023-04-15"


def test_due_date_must_be_in_the_quote():
    data = {"payment_due_date": field_("01.03.", "Zahlungsweise jährlich")}
    due = _by_key(data, INSURANCE)["payment_due_date"]
    assert due.confidence == UNVERIFIED_CONFIDENCE
    assert due.note is not None


def test_due_dates_in_the_same_cycle_are_the_same():
    targets = targets_for([])

    def status(stored, suggested, every):
        data = {"payment_due_date": field_(suggested, suggested)}
        suggestions = parse_response(targets, data, suggested)
        current = {"payment_due_date": stored, "payment_frequency_months": every}
        diffs = {d.key: d.status for d in compare(targets, suggestions, current)}
        return diffs["payment_due_date"]

    assert status("2026-03-01", "01.03.2023", 12) == DiffStatus.SAME
    assert status("2026-03-01", "01.04.2023", 12) == DiffStatus.DIFFERS
    assert status("2026-01-15", "15.04.2023", 3) == DiffStatus.SAME
    assert status("2026-01-15", "16.04.2023", 3) == DiffStatus.DIFFERS
    assert status("2026-03-01", "01.03.2023", None) == DiffStatus.SAME


def test_monthly_due_day_without_month():
    text = (
        "Lieferbeginn 01.01.2025. Monatlicher Abschlag 86,00 EUR, "
        "fällig jeweils zum 15. eines Monats."
    )
    data = {
        "start_date": field_("01.01.2025", "Lieferbeginn 01.01.2025"),
        "payment_frequency_months": field_("1", "Monatlicher Abschlag"),
        "payment_due_date": field_("15", "fällig jeweils zum 15. eines Monats"),
    }
    due = _by_key(data, text)["payment_due_date"]
    assert due.value == "2025-01-15"
    assert due.note is None and due.confidence == 0.9


def test_bare_day_without_month_wording_is_ignored():
    data = {"payment_due_date": field_("15", "Kündigungsfrist 15 Tage")}
    assert _by_key(data, "Kündigungsfrist 15 Tage")["payment_due_date"].value is None


# --- provider master data ---------------------------------------------------------

PROVIDER_DOC = """seewind GmbH, Postfach 10 20 30, 20095 Hamburg
Kündigungen bitte an: seewind GmbH, Kündigungsservice, Postfach 99, 20001 Hamburg
E-Mail: Service@Seewind.example  Telefon 040 123456  www.seewind.example/kundenportal
Gläubiger-Identifikationsnummer: DE98 ZZZ0 9999 9999 99
Überweisungen an IBAN DE89 3704 0044 0532 0130 00
"""


def test_provider_fields_are_targets():
    from app.domain.extraction import PROVIDER_PREFIX

    keys = [t.key for t in targets_for([])]
    from app.services.extraction import PROVIDER_FIELDS

    for field in PROVIDER_FIELDS:
        assert PROVIDER_PREFIX + field in keys


def test_provider_values_are_normalised():
    data = {
        "provider.email": field_("Service@Seewind.example", "E-Mail: Service@Seewind.example"),
        "provider.iban": field_("DE89 3704 0044 0532 0130 00", "IBAN DE89 3704 0044 0532 0130 00"),
        "provider.creditor_id": field_(
            "DE98 ZZZ0 9999 9999 99", "Gläubiger-Identifikationsnummer: DE98 ZZZ0 9999 9999 99"
        ),
        "provider.portal_url": field_("www.seewind.example/kundenportal", "www.seewind.example/kundenportal"),
    }
    by_key = _by_key(data, PROVIDER_DOC)
    assert by_key["provider.email"].value == "service@seewind.example"
    assert by_key["provider.iban"].value == "DE89370400440532013000"
    assert by_key["provider.creditor_id"].value == "DE98ZZZ09999999999"
    assert by_key["provider.creditor_id"].confidence == 0.9
    assert by_key["provider.portal_url"].value == "https://www.seewind.example/kundenportal"


def test_invalid_email_is_dropped():
    data = {"provider.email": field_("Service at seewind", "E-Mail: Service@Seewind.example")}
    assert _by_key(data, PROVIDER_DOC)["provider.email"].value is None


def test_iban_with_wrong_check_digits_is_flagged():
    text = "IBAN DE89 3704 0044 0532 0130 01"
    data = {"provider.iban": field_("DE89 3704 0044 0532 0130 01", text)}
    iban = _by_key(data, text)["provider.iban"]
    assert iban.confidence == UNVERIFIED_CONFIDENCE
    assert iban.note == "Prüfziffer stimmt nicht"


def test_creditor_id_with_wrong_check_digits_is_flagged():
    text = "Gläubiger-ID DE97ZZZ09999999999"
    data = {"provider.creditor_id": field_("DE97ZZZ09999999999", text)}
    cid = _by_key(data, text)["provider.creditor_id"]
    assert cid.confidence == UNVERIFIED_CONFIDENCE
    assert cid.note == "Prüfziffer stimmt nicht"


def test_valid_iban_is_never_preselected():
    """The document may show the customer's own account; a person has to look."""
    data = {"provider.iban": field_("DE89370400440532013000", "IBAN DE89 3704 0044 0532 0130 00")}
    iban = _by_key(data, PROVIDER_DOC)["provider.iban"]
    assert iban.value == "DE89370400440532013000"
    assert iban.confidence < 0.6
    assert iban.note == "Prüfen: Konto des Anbieters, nicht dein eigenes?"


def test_iban_must_be_in_the_quote():
    data = {"provider.iban": field_("DE89370400440532013000", "Überweisungen an")}
    iban = _by_key(data, PROVIDER_DOC)["provider.iban"]
    assert iban.confidence == UNVERIFIED_CONFIDENCE
    assert iban.note == "Wert steht nicht in der Fundstelle"


def test_provider_address_compares_without_line_breaks():
    targets = targets_for([])
    data = {"provider.address": field_("seewind GmbH\nPostfach 10 20 30\n20095 Hamburg", "x")}
    suggestions = parse_response(targets, data, PROVIDER_DOC)
    current = {"provider.address": "seewind GmbH, Postfach 10 20 30, 20095 Hamburg"}
    diffs = {d.key: d.status for d in compare(targets, suggestions, current)}
    assert diffs["provider.address"] == DiffStatus.SAME


def test_provider_fields_are_not_part_of_the_base_pass():
    from app.domain.extraction import BASE_TARGETS, PROVIDER_PREFIX, PROVIDER_TARGETS

    assert not any(t.key.startswith(PROVIDER_PREFIX) for t in BASE_TARGETS)
    assert all(t.key.startswith(PROVIDER_PREFIX) for t in PROVIDER_TARGETS)
    assert "DE98ZZZ" not in " ".join(t.hint for t in PROVIDER_TARGETS)  # no example to copy


def test_mandate_reference_that_is_an_iban_is_flagged():
    text = "Überweisungen bitte auf IBAN DE12 1405 2000 0000 1234 56"
    data = {"mandate_reference": field_("DE12 1405 2000 0000 1234 56", text)}
    mandate = _by_key(data, text)["mandate_reference"]
    assert mandate.confidence == UNVERIFIED_CONFIDENCE
    assert "IBAN" in mandate.note
