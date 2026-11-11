# ruff: noqa: E501  (bank export fixtures are long lines)
from datetime import date
from decimal import Decimal

import pytest

from app.domain.banking import (
    BankFileError,
    ContractRef,
    Transaction,
    analyze,
    infer_rhythm,
    match,
    parse,
    recurring_unmatched,
)

DKB = """﻿"Girokonto";"DE33330333331112223334"
""
"Kontostand vom 25.08.2026:";"1234,56 EUR"
""
"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"
"15.10.25";"15.10.25";"Gebucht";"Marco";"Thermotec GmbH";"Wartung 2025";"Ausgang";"DE11111111111111111111";"-240,00 €";"DE98ZZZ09999999999";"VAI-123";""
"01.08.26";"01.08.26";"Gebucht";"Arbeitgeber";"Marco";"Gehalt";"Eingang";"DE22222222222222222222";"3.000,00 €";"";"";""
"02.08.26";"02.08.26";"Vorgemerkt";"Marco";"Shop";"";"Ausgang";"";"-5,00 €";"";"";""
"""

C24 = """Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung
Lastschrift,01.03.2026,,"-379,00 €",Bundeskasse,DE33333333333333333333,BANKDEFFXXX,Kfz-Steuer HH-AB 123 Mandatsref: KFZ-778 CRED+DE11ZZZ00000012345,,1234567890,C24 Smartkonto,Auto,Steuer
Kartenzahlung,23.10.2026,22.10.2026 19:32,"-1,00 €",Rest Stop North,,,,,1234567890,C24 Smartkonto,Weitere Ausgaben,Weitere Ausgaben
"""


def test_parse_dkb_skips_preamble_pending_and_reads_sepa_fields():
    txs = parse("umsaetze.csv", DKB)
    assert len(txs) == 2  # "Vorgemerkt" is skipped
    debit = txs[0]
    assert debit.booked_on == date(2025, 10, 15)
    assert debit.amount == Decimal("-240.00")
    assert debit.counterparty == "Thermotec GmbH"
    assert debit.creditor_id == "DE98ZZZ09999999999"
    assert debit.mandate_reference == "VAI-123"
    assert txs[1].counterparty == "Arbeitgeber"  # incoming: the payer


def test_parse_c24_finds_mandate_and_creditor_in_purpose():
    txs = parse("c24.csv", C24)
    assert len(txs) == 2
    tax = txs[0]
    assert tax.amount == Decimal("-379.00")
    assert tax.counterparty == "Bundeskasse"
    assert tax.iban == "DE33333333333333333333"
    assert tax.mandate_reference == "KFZ-778"
    assert tax.creditor_id == "DE11ZZZ00000012345"


def test_unknown_file_is_refused_in_german():
    with pytest.raises(BankFileError) as exc:
        parse("x.csv", "a;b;c\n1;2;3\n")
    assert "Buchungsdatum" in str(exc.value)


def tx(d, amount, name="Anbieter", mandate=None, creditor=None, iban=None):
    return Transaction(
        booked_on=date.fromisoformat(d),
        amount=Decimal(amount),
        counterparty=name,
        iban=iban,
        creditor_id=creditor,
        mandate_reference=mandate,
        purpose="",
        kind="Lastschrift",
        account="",
    )


CONTRACTS = [
    ContractRef(
        id="a", title="Thermotec Wartung", provider_name="Thermotec", mandate_reference="VAI-123"
    ),
    ContractRef(
        id="b",
        title="Kfz-Steuer",
        provider_name="Bundeskasse",
        provider_iban="DE33333333333333333333",
    ),
    ContractRef(id="c", title="Hausrat", provider_name="WGV", provider_creditor_id="DE55ZZZ1"),
    ContractRef(id="d", title="Haftpflicht", provider_name="WGV", provider_creditor_id="DE55ZZZ1"),
]


def test_match_prefers_mandate_then_iban_then_unique_creditor_then_name():
    results = match(
        [
            tx("2025-10-15", "-240", "Thermotec GmbH", mandate="vai-123"),
            tx("2026-03-01", "-379", "Bund", iban="DE33333333333333333333"),
            tx("2026-01-02", "-56", "WGV", creditor="DE55ZZZ1"),  # two WGV contracts: ambiguous
            tx("2026-02-01", "-12", "THERMOTEC DEUTSCHLAND"),
            tx("2026-02-01", "-30", "Fremd"),
            tx("2026-02-01", "100", "Thermotec"),  # incoming money is ignored
        ],
        CONTRACTS,
    )
    assert [(m.contract_id if m else None, m.method if m else None) for m in results] == [
        ("a", "Mandatsreferenz"),
        ("b", "IBAN"),
        (None, None),
        ("a", "Name"),
        (None, None),
        (None, None),
    ]


@pytest.mark.parametrize(
    "dates, months",
    [
        (["2026-01-01", "2026-02-01", "2026-03-02", "2026-04-01"], 1),
        (["2025-11-15", "2026-02-14", "2026-05-15", "2026-08-15"], 3),
        (["2025-03-01", "2026-03-02"], 12),
        (["2026-03-01"], None),
        (["2026-01-01", "2026-01-20"], None),  # irregular
    ],
)
def test_infer_rhythm(dates, months):
    assert infer_rhythm([date.fromisoformat(d) for d in dates]) == months


def test_analyze_suggests_frequency_due_date_and_price():
    ref = ContractRef(
        id="a",
        title="Thermotec Wartung",
        provider_name="Thermotec",
        payment_frequency_months=None,
        payment_due_date=None,
        expected_amount=Decimal("220.00"),
        expected_months=12,
    )
    result = analyze(ref, [tx("2024-10-14", "-220"), tx("2025-10-15", "-240", mandate="VAI-1")])
    assert result.every_months == 12
    assert result.due_date == date(2025, 10, 15)
    assert result.last_amount == Decimal("240")
    assert result.amount_differs is True
    assert result.price_since == date(2025, 10, 15)
    assert result.mandate_reference == "VAI-1"


def test_analyze_keeps_known_frequency_with_single_booking():
    ref = ContractRef(
        id="b",
        title="Kfz-Steuer",
        payment_frequency_months=12,
        expected_amount=Decimal("379"),
        expected_months=12,
    )
    result = analyze(ref, [tx("2026-03-01", "-379")])
    assert result.every_months == 12
    assert result.due_date == date(2026, 3, 1)
    assert result.amount_differs is False


def test_recurring_unmatched_groups_by_mandate_or_name():
    groups = recurring_unmatched(
        [
            tx("2026-01-05", "-9.99", "Netflix"),
            tx("2026-02-05", "-9.99", "NETFLIX"),
            tx("2026-03-05", "-12.99", "Netflix"),
            tx("2026-02-10", "-50", "Einmalig GmbH"),
            tx("2026-02-11", "-20", "Verein", mandate="M-1"),  # SEPA debit: counts even once
        ]
    )
    names = {g.counterparty: g for g in groups}
    assert set(names) == {"Netflix", "Verein"}
    assert names["Netflix"].count == 3 and names["Netflix"].every_months == 1
    assert names["Netflix"].last_amount == Decimal("12.99")
    assert names["Verein"].mandate_reference == "M-1"
