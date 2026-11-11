"""Default contract types (SPEC.md start set) and check rules per household.

`ensure_defaults` runs on every container start (`app.cli seed`). Areas and
contract types are only seeded for a household that has none yet, so types or
areas the household deleted stay deleted. Check rules are tied to code and are
added by kind when missing.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.checks import CONSUMER_AUTO_RENEWAL
from app.domain.custom_fields import FieldDefinition as F
from app.domain.custom_fields import FieldType as T
from app.domain.optimization import (
    DOUBLE_INSURANCE,
    DOUBLE_TYPES,
    PRICE_ABOVE_BENCHMARK,
    PRICE_INCREASE,
    USAGE_REVIEW,
)
from app.models import CheckRuleRecord, ContractArea, ContractType, Household
from app.models.contracts import Area

_INSURANCE_TERMS = {
    "min_term_months": 12,
    "renewal_months": 12,
    "notice_amount": 3,
    "notice_unit": "months",
    "notice_basis": "term_end",
}
_ENERGY_TERMS = {
    "min_term_months": 12,
    "renewal_months": None,
    "notice_amount": 1,
    "notice_unit": "months",
    "notice_basis": "anytime",
}
_TELECOM_TERMS = {
    "min_term_months": 24,
    "renewal_months": None,
    "notice_amount": 1,
    "notice_unit": "months",
    "notice_basis": "anytime",
}
_SUBSCRIPTION_TERMS = {
    "min_term_months": 0,
    "renewal_months": None,
    "notice_amount": 1,
    "notice_unit": "months",
    "notice_basis": "month_end",
}

_DEDUCTIBLE = F("deductible", "Selbstbeteiligung", T.MONEY)
_ENERGY_FIELDS = [
    F("meter", "Zähler", T.TEXT),
    F("market_location", "Marktlokation", T.TEXT),
    F("unit_price", "Arbeitspreis", T.MONEY, unit="€/kWh"),
    F("base_price", "Grundpreis", T.MONEY, unit="€/Monat"),
    F("installment", "Abschlag", T.MONEY, unit="€/Monat"),
    F("price_guarantee_until", "Preisgarantie bis", T.DATE),
    F("annual_consumption", "Jahresverbrauch laut Vertrag", T.NUMBER, unit="kWh"),
]
_TELECOM_FIELDS = [
    F("phone_number", "Rufnummer", T.TEXT),
    F("tariff", "Tarif", T.TEXT),
    F("data_volume", "Datenvolumen", T.TEXT),
    F("speed", "Geschwindigkeit", T.TEXT),
    F("hardware", "Hardware", T.TEXT),
]
_LIFE_FIELDS = [
    F("sum_insured", "Versicherungssumme", T.MONEY),
    F("disability_pension", "BU-Rente", T.MONEY, unit="€/Monat"),
    F("premium_dynamics", "Beitragsdynamik", T.TEXT),
    F("expiry_date", "Ablaufdatum", T.DATE),
    F("surrender_value", "Rückkaufswert", T.MONEY),
    F("surrender_value_date", "Rückkaufswert Stichtag", T.DATE),
]

CONTRACT_TYPES: list[tuple[str, Area, list[F], dict]] = [
    (
        "Hausrat",
        Area.INSURANCE,
        [
            F("sum_insured", "Versicherungssumme", T.MONEY),
            F("living_space", "Wohnfläche", T.NUMBER, unit="m²"),
            _DEDUCTIBLE,
            F("underinsurance_waiver", "Unterversicherungsverzicht", T.BOOL),
            F("elementary", "Elementar", T.BOOL),
            F("glass", "Glas", T.BOOL),
        ],
        _INSURANCE_TERMS,
    ),
    (
        "Wohngebäude",
        Area.INSURANCE,
        [
            F("sum_insured", "Versicherungssumme / Wert 1914", T.MONEY),
            _DEDUCTIBLE,
            F("elementary", "Elementar", T.BOOL),
            F("photovoltaics", "Photovoltaik mitversichert", T.BOOL),
        ],
        _INSURANCE_TERMS,
    ),
    (
        "Haftpflicht",
        Area.INSURANCE,
        [
            F("coverage", "Deckungssumme", T.MONEY),
            _DEDUCTIBLE,
            F("scope", "Umfang", T.SELECT, options=("Single", "Familie")),
        ],
        _INSURANCE_TERMS,
    ),
    (
        "Kfz-Versicherung",
        Area.INSURANCE,
        [
            F("plate", "Kennzeichen", T.TEXT),
            F("sf_liability", "SF-Klasse Haftpflicht", T.TEXT),
            F("sf_comprehensive", "SF-Klasse Vollkasko", T.TEXT),
            F("cover", "Kasko-Art", T.SELECT, options=("Keine", "Teilkasko", "Vollkasko")),
            _DEDUCTIBLE,
            F("annual_mileage", "Jahresfahrleistung", T.NUMBER, unit="km"),
        ],
        _INSURANCE_TERMS,
    ),
    (
        "Leasing/Finanzierung",
        Area.MOBILITY,
        [
            F("vehicle", "Fahrzeug", T.TEXT),
            F("rate", "Rate", T.MONEY, unit="€/Monat"),
            F("term_end", "Laufzeitende", T.DATE),
            F("residual_value", "Restwert", T.MONEY),
            F("free_km", "Freikilometer", T.NUMBER, unit="km"),
            F("return_date", "Rückgabedatum", T.DATE),
        ],
        {"min_term_months": 36, "renewal_months": None, "notice_amount": None},
    ),
    ("Strom", Area.ENERGY, _ENERGY_FIELDS, _ENERGY_TERMS),
    ("Gas", Area.ENERGY, _ENERGY_FIELDS, _ENERGY_TERMS),
    ("Fernwärme", Area.ENERGY, _ENERGY_FIELDS, _ENERGY_TERMS),
    ("Internet", Area.COMMUNICATION, _TELECOM_FIELDS, _TELECOM_TERMS),
    ("Mobilfunk", Area.COMMUNICATION, _TELECOM_FIELDS, _TELECOM_TERMS),
    (
        "Krankenzusatzversicherung",
        Area.HEALTH,
        [
            F("tariff", "Tarif", T.TEXT),
            F("insured_benefits", "Leistungen", T.TEXT),
            F("waiting_period_until", "Wartezeit bis", T.DATE),
        ],
        _INSURANCE_TERMS,
    ),
    (
        "Rechtsschutz",
        Area.INSURANCE,
        [
            F("scope", "Bausteine", T.TEXT),
            _DEDUCTIBLE,
            F("coverage", "Deckungssumme", T.MONEY),
        ],
        _INSURANCE_TERMS,
    ),
    ("Lebensversicherung", Area.INSURANCE, _LIFE_FIELDS, _INSURANCE_TERMS),
    ("Berufsunfähigkeit", Area.INSURANCE, _LIFE_FIELDS, _INSURANCE_TERMS),
    ("Rentenversicherung", Area.FINANCE, _LIFE_FIELDS, _INSURANCE_TERMS),
    (
        "Abo/Mitgliedschaft",
        Area.LEISURE,
        [
            F("tariff", "Tarif", T.TEXT),
            F("users", "Anzahl Nutzer", T.NUMBER),
            F("account_email", "Konto-E-Mail", T.TEXT),
        ],
        _SUBSCRIPTION_TERMS,
    ),
    ("Sonstiges", Area.FINANCE, [], {}),
]

CHECK_RULES = [
    {
        "kind": CONSUMER_AUTO_RENEWAL,
        "label": "Verbraucherverträge ab 01.03.2022",
        "message": "Regel bitte prüfen: Verbraucherverträge ab 01.03.2022 dürfen sich nur noch "
        "unbefristet verlängern und müssen dann mit höchstens einem Monat Frist kündbar sein.",
        "params": {"since": "2022-03-01", "max_notice_months": 1, "exempt_areas": ["insurance"]},
    },
    {
        "kind": DOUBLE_INSURANCE,
        "label": "Doppelversicherung",
        "message": "Sparhinweis: möglicherweise doppelt versichert.",
        "params": {"types": list(DOUBLE_TYPES)},
    },
    {
        "kind": USAGE_REVIEW,
        "label": "Nutzung nachfragen",
        "message": "Nutzt ihr das noch?",
        "params": {"months": 12, "areas": ["leisure"]},
    },
    {
        "kind": PRICE_INCREASE,
        "label": "Preiserhöhung",
        "message": "Sparhinweis: Der Preis ist deutlich gestiegen.",
        "params": {"percent": 10, "months": 12},
    },
    {
        "kind": PRICE_ABOVE_BENCHMARK,
        "label": "Preis über Vergleichswert",
        "message": "Sparhinweis: teurer als der Vergleichswert der Vertragsart.",
        "params": {},
    },
]

DEFAULT_RULES = {rule["kind"]: rule for rule in CHECK_RULES}


DEFAULT_AREAS: list[tuple[Area, str]] = [
    (Area.ENERGY, "Energie"),
    (Area.INSURANCE, "Absicherung"),
    (Area.HOUSING, "Wohnen"),
    (Area.MOBILITY, "Mobilität"),
    (Area.COMMUNICATION, "Kommunikation"),
    (Area.FINANCE, "Finanzen"),
    (Area.LEISURE, "Freizeit"),
    (Area.HEALTH, "Gesundheit"),
    (Area.BUSINESS, "Business"),
]


def ensure_defaults(db: Session, household_id: uuid.UUID) -> None:
    has_areas = db.scalar(
        select(ContractArea.id).where(ContractArea.household_id == household_id).limit(1)
    )
    if has_areas is None:
        for position, (key, name) in enumerate(DEFAULT_AREAS):
            db.add(
                ContractArea(household_id=household_id, key=key.value, name=name, position=position)
            )
    has_types = db.scalar(
        select(ContractType.id).where(ContractType.household_id == household_id).limit(1)
    )
    if has_types is None:
        for name, area, fields, terms in CONTRACT_TYPES:
            db.add(
                ContractType(
                    household_id=household_id,
                    name=name,
                    area=area.value,
                    field_definitions=[f.to_json() for f in fields],
                    default_terms=terms,
                )
            )
    existing_rules = set(
        db.scalars(select(CheckRuleRecord.kind).where(CheckRuleRecord.household_id == household_id))
    )
    for rule in CHECK_RULES:
        if rule["kind"] not in existing_rules:
            db.add(CheckRuleRecord(household_id=household_id, **rule))
    db.flush()


def ensure_defaults_for_all(db: Session) -> None:
    for household_id in db.scalars(select(Household.id)):
        ensure_defaults(db, household_id)
    db.commit()
