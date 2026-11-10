import json
from datetime import date
from decimal import Decimal

import pytest

from app.domain.wallos import (
    ExistingContract,
    WallosFormatError,
    compare,
    parse_export,
    propose,
)

HEADER = (
    "Name,Payment Cycle,Next Payment,Renewal,Category,Payment Method,Paid By,Price,Notes,"
    "URL,State,Notifications,Cancellation Date,Active\n"
)


def csv_items(*rows: str):
    return parse_export(HEADER + "\n".join(rows) + "\n", "subscriptions.csv")


def one(row: str, names=("Marco", "Anna")):
    [item] = csv_items(row)
    return propose(item, set(names))


# --- parsing ----------------------------------------------------------------------


def test_parse_json_export():
    export = {
        "subscriptions": [
            {"Name": "Netflix", "Payment Cycle": "Monthly", "Price": "€13.99", "Active": "Yes"},
            {"Name": "ADAC", "Payment Cycle": "Yearly", "Price": "€94.00", "Active": "Yes"},
            {
                "Name": "Backup",
                "Payment Cycle": "Every 3 Months",
                "Price": "$30.00",
                "Active": "Yes",
            },
            {"Name": "Zeitung", "Payment Cycle": "Monthly", "Price": "€9.90", "Active": "No"},
        ]
    }
    netflix, adac, backup, old = parse_export(json.dumps(export), "wallos.json")
    assert netflix.price == Decimal("13.99") and netflix.currency == "€"
    assert netflix.interval_months == 1 and netflix.monthly_cost == Decimal("13.99")
    assert adac.interval_months == 12 and adac.monthly_cost == Decimal("7.83")
    assert backup.interval_months == 3 and backup.currency == "$"
    assert old.active is False


def test_parse_csv_export_with_all_columns():
    [item] = csv_items(
        "Spotify,Monthly,2026-12-03,Automatic,Musik,SEPA,Marco_W,€10.99,Kd.-Nr. 4711,"
        "https://spotify.com,Enabled,Enabled,2027-01-31,Yes"
    )
    assert item.name == "Spotify"
    assert item.price == Decimal("10.99")
    assert item.payment_method == "SEPA"
    assert item.paid_by == "Marco_W"
    assert item.notes == "Kd.-Nr. 4711"
    assert item.url == "https://spotify.com"
    assert item.cancellation_date == date(2027, 1, 31)


def test_weekly_and_multi_year_cycles():
    a, b = csv_items(
        "A,Weekly,,,,,,€7.00,,,,,,Yes",
        "B,Every 2 Years,,,,,,€24.00,,,,,,Yes",
    )
    assert a.monthly_cost == Decimal("30.33")
    assert b.interval_months == 24 and b.monthly_cost == Decimal("1.00")


def test_invalid_file_is_rejected():
    with pytest.raises(WallosFormatError):
        parse_export("kein export", "x.json")
    with pytest.raises(WallosFormatError):
        parse_export(json.dumps({"foo": []}), "x.json")


# --- proposals ----------------------------------------------------------------------


def test_insurance_with_separator_and_contract_number():
    p = one(
        "Muster Leben – BU Anna,Monthly,2026-12-01,Automatic,Versicherungen,SEPA,Anna_W,"
        "€89.68,Vertrags-Nr. 123456789,,Enabled,Disabled,,Yes"
    )
    assert p.title == "Muster Leben – BU Anna"
    assert p.provider_name == "Muster Leben"
    assert p.contract_type_name == "Berufsunfähigkeit"
    assert p.person_hints == ["Anna"]
    assert p.contract_number == "123456789"
    assert p.payment_method == "Lastschrift (SEPA)"
    assert p.payment_frequency_months == 1
    assert (p.price, p.interval_months, p.price_kind) == (Decimal("89.68"), 1, "premium")


def test_provider_is_first_word_before_a_product_term():
    assert one(
        "Muster Privathaftpflichtversicherung,Yearly,,,,,,€56.55,,,,,,Yes"
    ).provider_name == ("Muster")
    p = one("Telefonica Mobilfunk,Monthly,,,,,,€20,,,,,,Yes")
    assert (p.provider_name, p.contract_type_name) == ("Telefonica", "Mobilfunk")


def test_provider_without_hint_is_the_whole_name():
    p = one("Netflix,Monthly,,,Entertainment,PayPal,Marco_W,€19.99,,,,,,Yes")
    assert p.provider_name == "Netflix"
    assert p.contract_type_name == "Abo/Mitgliedschaft"
    assert p.payment_method == "PayPal"
    assert p.person_hints == ["Marco"]


def test_name_in_title_wins_over_payer():
    p = one("Musterleben - FLV Anna,Monthly,,,,,Marco_W,€45,,,,,,Yes")
    assert p.provider_name == "Musterleben"
    assert p.contract_type_name == "Lebensversicherung"
    assert p.person_hints == ["Anna", "Marco"]


def test_vehicle_insurance_gets_plate_and_yearly_price():
    p = one(
        "Muster Kfz-Versicherung (Golf HH-AB 123),Yearly,,,Auto | Versicherung,SEPA,Marco_W,"
        "€1150.85,Vers.-Nr. 102987894 / X-1,,,,,Yes"
    )
    assert p.contract_type_name == "Kfz-Versicherung"
    assert p.provider_name == "Muster"
    assert p.custom_fields == {"plate": "HH-AB 123"}
    assert p.contract_number == "102987894"
    assert (p.price, p.interval_months, p.payment_frequency_months) == (Decimal("1150.85"), 12, 12)


def test_tax_is_not_mistaken_for_vehicle_insurance():
    assert one("Kfz-Steuer (Golf HH-AB 123),Yearly,,,,,,€379,,,,,,Yes").contract_type_name == (
        "Sonstiges"
    )


def test_installments_and_customer_numbers():
    p = one(
        "Stadtwerke Muster – Strom Abschlag,Monthly,,,Haus | Nebenkosten,SEPA,Marco_W,€146.02,"
        "Kd.-Nr. 12345678,,,,,Yes"
    )
    assert (p.provider_name, p.contract_type_name) == ("Stadtwerke Muster", "Strom")
    assert p.price_kind == "installment"
    assert p.customer_number == "12345678"
    assert p.contract_number is None


def test_quarterly_and_numbers_with_spaces():
    p = one(
        "Muster Rechtsschutzversicherung,Every 3 Months,,,,SEPA,,€46.11,"
        "Vertrags-Nr. 11 0035 1199 1259,,,,,Yes"
    )
    assert p.contract_type_name == "Rechtsschutz"
    assert p.contract_number == "11 0035 1199 1259"
    assert p.interval_months == 3


def test_combined_contract_and_customer_number_label():
    p = one(
        "Auto Bank – Kfz-Finanzierung,Monthly,,,,SEPA,,€584.42,"
        "Vertrags-/Kundennummer 5000236422,,,,,Yes"
    )
    assert p.contract_type_name == "Leasing/Finanzierung"
    assert p.contract_number == "5000236422"
    assert p.customer_number is None


def test_number_stops_before_following_words():
    p = one("Muster Haftpflicht,Yearly,,,,,,€56,Vertrags-Nr. V90004592719  Zeitraum 01.01.,,,,,Yes")
    assert p.contract_number == "V90004592719"


def test_notes_url_and_cancellation_date_are_kept():
    p = one(
        "Theater | Wahl-Abo,Yearly,2027-07-01,,Entertainment,SEPA,,€449,Mitgliedsnr: 61006017,"
        "https://theater.example,,,2027-05-15,Yes"
    )
    assert p.provider_name == "Theater"
    assert p.contract_number == "61006017"
    assert p.portal_url == "https://theater.example"
    assert "Mitgliedsnr: 61006017" in p.notes
    assert "Kündigung laut Wallos bis 15.05.2027" in p.notes


def test_health_supplement():
    assert one(
        "Muster - Zahnzusatzversicherung Marco,Monthly,,,,,,€50,,,,,,Yes"
    ).contract_type_name == ("Krankenzusatzversicherung")


# --- comparison -------------------------------------------------------------------------


def test_compare_matches_by_title_and_contract_number():
    items = csv_items(
        "Netflix,Monthly,,,,,,€19.99,,,,,,Yes",
        "Muster Leben – BU Marco,Monthly,,,,,,€122.6,Vertrags-Nr. 42,,,,,Yes",
        "Muster Leben – FLV Anna,Monthly,,,,,,€45,Vertrags-Nr. 43,,,,,Yes",
        "Alte Zeitung,Monthly,,,,,,€9.90,,,,,,No",
    )
    contracts = [
        ExistingContract(id="c1", title="Netflix Premium", contract_number=None),
        ExistingContract(id="c2", title="Berufsunfähigkeit", contract_number="42"),
    ]
    result = {r.item.name: r.contract_id for r in compare(items, contracts)}
    assert result == {
        "Netflix": "c1",
        "Muster Leben – BU Marco": "c2",
        # Same provider but a different contract must not count as captured.
        "Muster Leben – FLV Anna": None,
    }


def test_compare_does_not_match_unrelated_names():
    items = csv_items("Netto Plus,Monthly,,,,,,€1.00,,,,,,Yes")
    assert compare(items, [ExistingContract("c1", "Netflix", None)])[0].contract_id is None


def test_product_term_is_cut_from_provider_before_separator():
    p = one("Muster Energie Gas – Abschlag,Monthly,,,,SEPA,,€90.73,,,,,,Yes")
    assert (p.provider_name, p.contract_type_name, p.price_kind) == (
        "Muster Energie",
        "Gas",
        "installment",
    )


def test_club_membership():
    p = one("Schulverein Muster – Beitrag,Yearly,,,,SEPA,,€15,Mitgliedsnr. 17/440/09,,,,,Yes")
    assert p.contract_type_name == "Abo/Mitgliedschaft"
    assert p.contract_number == "17/440/09"
