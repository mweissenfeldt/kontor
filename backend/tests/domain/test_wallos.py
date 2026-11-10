import json
from decimal import Decimal

import pytest

from app.domain.wallos import ExistingContract, WallosFormatError, compare, parse_export

EXPORT = {
    "success": True,
    "subscriptions": [
        {
            "Name": "Netflix",
            "Payment Cycle": "Monthly",
            "Price": "€13.99",
            "Category": "Streaming",
            "Next Payment": "2026-12-01",
            "Active": "Yes",
        },
        {
            "Name": "ADAC Plus",
            "Payment Cycle": "Yearly",
            "Price": "€94.00",
            "Category": "Mobilität",
            "Next Payment": "2027-03-01",
            "Active": "Yes",
        },
        {
            "Name": "Cloud Backup",
            "Payment Cycle": "Every 3 Months",
            "Price": "$30.00",
            "Category": "Software",
            "Next Payment": "2027-01-15",
            "Active": "Yes",
        },
        {
            "Name": "Alte Zeitung",
            "Payment Cycle": "Monthly",
            "Price": "€9.90",
            "Category": "Presse",
            "Next Payment": "2026-01-01",
            "Active": "No",
        },
    ],
}


def test_parse_json_export():
    items = parse_export(json.dumps(EXPORT), "wallos.json")
    assert [i.name for i in items] == ["Netflix", "ADAC Plus", "Cloud Backup", "Alte Zeitung"]
    netflix, adac, backup, old = items
    assert netflix.price == Decimal("13.99") and netflix.currency == "€"
    assert netflix.interval_months == 1 and netflix.monthly_cost == Decimal("13.99")
    assert adac.interval_months == 12 and adac.monthly_cost == Decimal("7.83")
    assert backup.interval_months == 3 and backup.currency == "$"
    assert old.active is False


def test_parse_csv_export():
    csv = (
        "Name,Payment Cycle,Next Payment,Renewal,Category,Payment Method,Paid By,Price,Notes,"
        "URL,State,Notifications,Cancellation Date,Active\n"
        "Spotify,Monthly,2026-12-03,Automatic,Musik,Lastschrift,Marco,€10.99,,,Enabled,"
        "Enabled,,Yes\n"
    )
    [item] = parse_export(csv, "export.csv")
    assert item.name == "Spotify"
    assert item.price == Decimal("10.99")


def test_weekly_and_daily_cycles_are_approximated_in_months():
    data = {
        "subscriptions": [
            {"Name": "A", "Payment Cycle": "Weekly", "Price": "€7.00", "Active": "Yes"},
            {"Name": "B", "Payment Cycle": "Every 2 Years", "Price": "€24.00", "Active": "Yes"},
        ]
    }
    a, b = parse_export(json.dumps(data), "x.json")
    assert a.monthly_cost == Decimal("30.33")
    assert b.interval_months == 24 and b.monthly_cost == Decimal("1.00")


def test_invalid_file_is_rejected():
    with pytest.raises(WallosFormatError):
        parse_export("kein export", "x.json")
    with pytest.raises(WallosFormatError):
        parse_export(json.dumps({"foo": []}), "x.json")


def test_compare_finds_existing_and_missing_contracts():
    items = parse_export(json.dumps(EXPORT), "wallos.json")
    contracts = [
        ExistingContract(id="c1", title="Netflix Premium", provider="Netflix International"),
        ExistingContract(id="c2", title="Schutzbrief", provider="ADAC"),
    ]
    result = compare(items, contracts)
    by_name = {r.item.name: r for r in result}
    assert by_name["Netflix"].contract_id == "c1"
    assert by_name["ADAC Plus"].contract_id == "c2"
    assert by_name["Cloud Backup"].contract_id is None
    # Inactive subscriptions are not part of the comparison.
    assert "Alte Zeitung" not in by_name


def test_compare_does_not_match_unrelated_names():
    items = parse_export(
        json.dumps(
            {
                "subscriptions": [
                    {
                        "Name": "Netto Plus",
                        "Payment Cycle": "Monthly",
                        "Price": "€1.00",
                        "Active": "Yes",
                    },
                ]
            }
        ),
        "x.json",
    )
    result = compare(items, [ExistingContract(id="c1", title="Netflix", provider=None)])
    assert result[0].contract_id is None
