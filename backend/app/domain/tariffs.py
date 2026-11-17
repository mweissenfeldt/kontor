"""Tariff comparison (SPEC.md Stufe 4 "Tarifvergleich", Umsetzungsplan 7.6).

Pure module. Kontor asks Hermes (agent with web search, Claude) for two or three
alternatives. Decision Marco 17.11.2026: only contract type, postcode, consumption
and the current price leave the house; never names, contract numbers, the
provider account or anything else from the contract. `TariffQuery.sent()` is
exactly what goes out and is stored with the result.

The answer is research with sources, not a binding offer: offers without a
source URL or without any price are dropped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.domain.digest import money

ALLOWED_KEYS = {
    "contract_type",
    "postcode",
    "yearly_kwh",
    "monthly_cost_eur",
    "unit_price_eur_kwh",
    "base_price_eur_month",
}
MAX_OFFERS = 3
CENT = Decimal("0.01")


@dataclass(frozen=True)
class TariffQuery:
    type_name: str
    postcode: str | None
    yearly_kwh: Decimal | None = None
    monthly_cost: Decimal | None = None
    unit_price: Decimal | None = None  # € per kWh
    base_price_month: Decimal | None = None

    def sent(self) -> dict:
        """The data that leaves Kontor (and nothing else)."""
        values = {
            "contract_type": self.type_name,
            "postcode": self.postcode,
            "yearly_kwh": self.yearly_kwh,
            "monthly_cost_eur": self.monthly_cost,
            "unit_price_eur_kwh": self.unit_price,
            "base_price_eur_month": self.base_price_month,
        }
        out = {}
        for key, value in values.items():
            if value is None or value == "":
                continue
            out[key] = float(value) if isinstance(value, Decimal) else value
            if isinstance(out[key], float) and out[key].is_integer():
                out[key] = int(out[key])
        return out


def _ct(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",") + " €/kWh"


def build_prompt(q: TariffQuery) -> str:
    lines = [f"Recherchiere im Web aktuelle Tarife für: {q.type_name}."]
    if q.postcode:
        lines.append(f"Postleitzahl: {q.postcode}.")
    if q.yearly_kwh:
        lines.append(f"Jahresverbrauch: {int(q.yearly_kwh)} kWh.")
    current = []
    if q.unit_price:
        current.append(f"Arbeitspreis {_ct(q.unit_price)}")
    if q.base_price_month:
        current.append(f"Grundpreis {money(q.base_price_month)} im Monat")
    if q.monthly_cost and not current:
        current.append(f"{money(q.monthly_cost)} im Monat")
    if current:
        lines.append("Aktueller Tarif zum Vergleich: " + ", ".join(current) + ".")
    lines += [
        "Nenne zwei bis drei günstigere, seriöse Alternativen mit Quelle (Anbieterseite oder "
        "Vergleichsportal) und berücksichtige Boni nur, wenn du sie im Hinweis nennst.",
        "Antworte NUR mit JSON in genau dieser Form, ohne weiteren Text:",
        '{"offers":[{"provider":str,"tariff":str,"unit_price_eur_kwh":number|null,'
        '"base_price_eur_month":number|null,"monthly_price_eur":number|null,'
        '"yearly_cost_eur":number|null,"term_months":number|null,'
        '"price_guarantee_months":number|null,"source_url":str,"note":str}]}',
    ]
    return "\n".join(lines)


@dataclass(frozen=True)
class Offer:
    provider: str
    tariff: str
    unit_price: Decimal | None
    base_price_month: Decimal | None
    monthly_price: Decimal | None
    yearly_cost: Decimal | None
    estimated: bool  # yearly cost computed by Kontor from prices and consumption
    term_months: int | None
    price_guarantee_months: int | None
    source_url: str
    note: str
    saving_yearly: Decimal | None

    def to_json(self) -> dict:
        def dec(v):
            return str(v) if v is not None else None

        return {
            "provider": self.provider,
            "tariff": self.tariff,
            "unit_price": dec(self.unit_price),
            "base_price_month": dec(self.base_price_month),
            "monthly_price": dec(self.monthly_price),
            "yearly_cost": dec(self.yearly_cost),
            "estimated": self.estimated,
            "term_months": self.term_months,
            "price_guarantee_months": self.price_guarantee_months,
            "source_url": self.source_url,
            "note": self.note,
            "saving_yearly": dec(self.saving_yearly),
        }


def _number(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value).replace(",", "."))
    except InvalidOperation:
        return None
    return number if number > 0 else None


def _int(value: object) -> int | None:
    number = _number(value)
    return int(number) if number is not None else None


def _json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def parse_offers(
    text: str, current_yearly: Decimal | None, yearly_kwh: Decimal | None = None
) -> list[Offer]:
    data = _json(text) or {}
    raw = data.get("offers")
    if not isinstance(raw, list):
        return []
    offers = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        url = str(item.get("source_url") or "").strip()
        if not re.match(r"https?://\S+\.\S+", url):
            continue
        unit = _number(item.get("unit_price_eur_kwh"))
        base = _number(item.get("base_price_eur_month"))
        monthly = _number(item.get("monthly_price_eur"))
        yearly = _number(item.get("yearly_cost_eur"))
        estimated = False
        if yearly is None and unit is not None and base is not None and yearly_kwh:
            # Without the base price the estimate would make the offer look too cheap.
            yearly = (unit * yearly_kwh + base * 12).quantize(CENT)
            estimated = True
        elif yearly is None and monthly is not None:
            yearly = (monthly * 12).quantize(CENT)
            estimated = True
        if yearly is None and unit is None and monthly is None:
            continue
        saving = None
        if yearly is not None and current_yearly:
            saving = (current_yearly - yearly).quantize(CENT)
        offers.append(
            Offer(
                provider=str(item.get("provider") or "").strip()[:120] or "Unbekannt",
                tariff=str(item.get("tariff") or "").strip()[:160],
                unit_price=unit,
                base_price_month=base,
                monthly_price=monthly,
                yearly_cost=yearly.quantize(CENT) if yearly is not None else None,
                estimated=estimated,
                term_months=_int(item.get("term_months")),
                price_guarantee_months=_int(item.get("price_guarantee_months")),
                source_url=url[:500],
                note=str(item.get("note") or "").strip()[:600],
                saving_yearly=saving,
            )
        )
        if len(offers) == MAX_OFFERS:
            break
    return offers


def postcode_from(address: str | None) -> str | None:
    """German postcode (5 digits) from a free address text."""
    match = re.search(r"(?<!\d)(\d{5})(?!\d)", address or "")
    return match.group(1) if match else None
