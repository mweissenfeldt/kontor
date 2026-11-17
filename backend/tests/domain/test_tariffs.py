import json
from decimal import Decimal

from app.domain.tariffs import (
    ALLOWED_KEYS,
    TariffQuery,
    build_prompt,
    parse_offers,
    postcode_from,
)

STROM = TariffQuery(
    type_name="Strom",
    postcode="22111",
    yearly_kwh=Decimal("3000"),
    monthly_cost=Decimal("99.50"),
    unit_price=Decimal("0.35"),
    base_price_month=Decimal("12"),
)

ANSWER = """Hier das Ergebnis:
```json
{"offers":[
 {"provider":"E.ON","tariff":"ÖkoStrom 12","unit_price_eur_kwh":0.4274,"base_price_eur_month":16.75,
  "yearly_cost_eur":1150.24,"term_months":12,"price_guarantee_months":15,
  "source_url":"https://www.stromauskunft.de/x","note":"mit Bonus"},
 {"provider":"NEW","tariff":"NEWfair 12","unit_price_eur_kwh":0.3073,"base_price_eur_month":null,
  "yearly_cost_eur":null,"term_months":12,"price_guarantee_months":null,
  "source_url":"https://www.stromvergleich.net/","note":""},
 {"provider":"Ohne Quelle","tariff":"X","yearly_cost_eur":900,"source_url":"keine"},
 {"provider":"Ohne Preis","tariff":"Y","source_url":"https://example.org"}
]}
```"""


def test_query_only_contains_allowed_fields():
    sent = STROM.sent()
    assert set(sent) <= ALLOWED_KEYS
    assert sent["postcode"] == "22111"
    assert sent["yearly_kwh"] == 3000
    text = build_prompt(STROM)
    assert "22111" in text and "3000 kWh" in text
    assert "0,35 €/kWh" in text and "12,00 € im Monat" in text


def test_query_without_consumption_uses_monthly_cost():
    query = TariffQuery(type_name="Mobilfunk", postcode=None, monthly_cost=Decimal("39.99"))
    sent = query.sent()
    assert sent == {"contract_type": "Mobilfunk", "monthly_cost_eur": 39.99}
    text = build_prompt(query)
    assert "39,99 € im Monat" in text
    assert "Postleitzahl" not in text


def test_parse_keeps_valid_offers_with_source_and_price():
    offers = parse_offers(ANSWER, current_yearly=Decimal("1194"))
    assert [o.provider for o in offers] == ["E.ON", "NEW"]
    eon = offers[0]
    assert eon.yearly_cost == Decimal("1150.24")
    assert eon.saving_yearly == Decimal("43.76")
    assert eon.unit_price == Decimal("0.4274")
    assert offers[1].saving_yearly is None  # no yearly cost to compare


def test_parse_estimates_yearly_cost_from_prices_and_consumption():
    text = json.dumps(
        {
            "offers": [
                {
                    "provider": "A",
                    "tariff": "B",
                    "unit_price_eur_kwh": 0.30,
                    "base_price_eur_month": 10,
                    "source_url": "https://a.de",
                }
            ]
        }
    )
    offer = parse_offers(text, current_yearly=Decimal("1200"), yearly_kwh=Decimal("3000"))[0]
    assert offer.yearly_cost == Decimal("1020.00")
    assert offer.estimated
    assert offer.saving_yearly == Decimal("180.00")


def test_parse_limits_to_three_and_handles_garbage():
    many = {
        "offers": [
            {
                "provider": f"P{i}",
                "tariff": "T",
                "yearly_cost_eur": 100 + i,
                "source_url": "https://x.de",
            }
            for i in range(6)
        ]
    }
    assert len(parse_offers(json.dumps(many), None)) == 3
    assert parse_offers("keine Ahnung", None) == []
    assert parse_offers('{"offers": "nein"}', None) == []


def test_postcode_from_address():
    assert postcode_from("Marco W.\nMusterweg 5\n22111 Hamburg") == "22111"
    assert postcode_from("Postfach 12, D-19001 Schwerin") == "19001"
    assert postcode_from(None) is None
    assert postcode_from("ohne PLZ") is None


def test_no_estimate_without_base_price():
    text = json.dumps(
        {
            "offers": [
                {
                    "provider": "A",
                    "tariff": "B",
                    "unit_price_eur_kwh": 0.30,
                    "source_url": "https://a.de",
                }
            ]
        }
    )
    offer = parse_offers(text, current_yearly=Decimal("1200"), yearly_kwh=Decimal("3000"))[0]
    assert offer.yearly_cost is None
    assert offer.saving_yearly is None
    assert offer.unit_price == Decimal("0.30")
