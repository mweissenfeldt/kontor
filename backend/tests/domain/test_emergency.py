from datetime import date
from decimal import Decimal

from app.domain.emergency import Entry, details, group, included

KFZ = Entry(
    title="seewind Kfz-Versicherung",
    holder="Marco Weissenfeldt",
    type_name="Kfz-Versicherung",
    provider="seewind",
    contract_number="102987894",
    customer_number=None,
    phone="040 123456",
    email="service@seewind.example",
    portal="https://www.seewind.example/login",
    address="seewind GmbH, Postfach 1, 20095 Hamburg",
    cancellation_address=None,
    amount=Decimal("1150.85"),
    every_months=12,
    monthly=Decimal("95.90"),
    payment_method="Lastschrift (SEPA)",
    mandate_reference="M-1",
    status="active",
    last_cancellation_day=date(2027, 2, 5),
    not_cancellable=False,
    cancelled_to=None,
    notice="3 Monate zum Laufzeitende",
)


def entry(**changes):
    return Entry(**{**KFZ.__dict__, **changes})


def test_only_running_and_cancelled_contracts():
    assert included("active") and included("cancelled")
    assert not included("ended") and not included("draft")


def test_groups_by_holder_with_household_last():
    entries = [
        entry(title="B", holder="Marco Weissenfeldt"),
        entry(title="Strom", holder=None),
        entry(title="A", holder="Marco Weissenfeldt"),
        entry(title="BU", holder="Anna Muster"),
    ]
    groups = group(entries)
    assert [g.name for g in groups] == [
        "Anna Muster",
        "Marco Weissenfeldt",
        "Haushalt (ohne Vertragsnehmer)",
    ]
    assert [e.title for e in groups[1].entries] == ["A", "B"]
    assert groups[1].monthly == Decimal("191.80")


def test_details_for_a_running_contract():
    rows = dict(details(KFZ))
    assert rows["Anbieter"] == "seewind (Kfz-Versicherung)"
    assert rows["Vertragsnummer"] == "102987894"
    assert "Kundennummer" not in rows  # empty values are left out
    assert rows["Beitrag"] == "1.150,85 € jährlich (95,90 € im Monat), Lastschrift (SEPA)"
    assert rows["Mandatsreferenz"] == "M-1"
    assert rows["Kontakt"] == "040 123456 · service@seewind.example · https://www.seewind.example/login"
    assert rows["Kündigen"] == "bis 05.02.2027 (3 Monate zum Laufzeitende)"
    assert rows["Kündigung an"] == "seewind GmbH, Postfach 1, 20095 Hamburg"


def test_cancellation_address_wins_and_states():
    rows = dict(details(entry(cancellation_address="seewind, Kündigungen, Postfach 9")))
    assert rows["Kündigung an"] == "seewind, Kündigungen, Postfach 9"
    cancelled = dict(details(entry(status="cancelled", cancelled_to=date(2027, 5, 5))))
    assert cancelled["Kündigen"] == "gekündigt zum 05.05.2027"
    tax = dict(details(entry(not_cancellable=True, last_cancellation_day=None)))
    assert tax["Kündigen"] == "nicht kündbar (Steuer oder Gebühr)"
    unknown = dict(details(entry(last_cancellation_day=None, notice=None)))
    assert unknown["Kündigen"] == "Frist nicht erfasst"


def test_monthly_payment_without_extra_month_value():
    rows = dict(details(entry(amount=Decimal("19.99"), every_months=1, monthly=Decimal("19.99"))))
    assert rows["Beitrag"] == "19,99 € monatlich, Lastschrift (SEPA)"
