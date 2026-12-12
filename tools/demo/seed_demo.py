"""Fill an empty Kontor database with a fictional demo household.

Used for README screenshots and the feature video. Every name, provider, number
and amount below is invented; nothing comes from a real household.

    cd backend && uv run python ../tools/demo/seed_demo.py

Creates the login demo@example.org / demo-passwort-kontor with a fixed TOTP
secret (DEMO_TOTP_SECRET), so the recording script can sign in on its own.
Never run this against a production database.
"""

import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Household, Role, User  # noqa: E402
from app.services import security  # noqa: E402
from app.services.defaults import ensure_defaults  # noqa: E402

EMAIL = "demo@example.org"
PASSWORD = "demo-passwort-kontor"
DEMO_TOTP_SECRET = "KONTORDEMOKONTORDEMOKONTORDEMO23"


def create_household() -> None:
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == EMAIL)):
            sys.exit(f"{EMAIL} existiert schon. Für eine frische Demo die Datenbank neu anlegen.")
        household = Household(
            name="Familie Muster",
            sender_address="Alex Muster\nMusterweg 1\n12345 Beispielstadt",
        )
        db.add(household)
        db.flush()
        ensure_defaults(db, household.id)
        db.add(
            User(
                household_id=household.id,
                email=EMAIL,
                name="Alex Muster",
                role=Role.ADMIN,
                password_hash=security.hash_password(PASSWORD),
                totp_secret=DEMO_TOTP_SECRET,
                totp_confirmed_at=datetime.now(UTC),
            )
        )
        db.commit()


def login(client: TestClient) -> None:
    import pyotp

    res = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    res.raise_for_status()
    code = pyotp.TOTP(DEMO_TOTP_SECRET).now()
    client.post("/api/auth/totp/verify", json={"code": code}).raise_for_status()


def main() -> None:
    create_household()
    client = TestClient(app, headers={"Origin": get_settings().origin})
    login(client)

    def post(url: str, body: dict) -> dict:
        res = client.post(url, json=body)
        if res.status_code >= 400:
            sys.exit(f"{url}: {res.status_code} {res.text}")
        return res.json()

    types = {t["name"]: t["id"] for t in client.get("/api/contract-types").json()}

    alex = post("/api/persons", {"name": "Alex Muster", "relationship_label": "Ich"})["id"]
    sam = post("/api/persons", {"name": "Sam Muster", "relationship_label": "Partner"})["id"]
    mia = post("/api/persons", {"name": "Mia Muster", "relationship_label": "Tochter"})["id"]

    flat = post("/api/objects", {"kind": "property", "label": "Wohnung Musterweg 1"})["id"]
    car = post("/api/objects", {"kind": "vehicle", "label": "Kombi", "identifier": "XY-KM 123"})[
        "id"
    ]
    power_meter = post(
        "/api/objects",
        {
            "kind": "meter",
            "label": "Stromzähler",
            "identifier": "1ABC0000001",
            "medium": "electricity",
        },
    )["id"]

    def provider(name: str, **extra) -> str:
        return post("/api/providers", {"name": name, **extra})["id"]

    p = {
        "energie": provider(
            "Stadtwerke Beispielstadt",
            email="kundenservice@stadtwerke.example",
            phone="01234 567890",
            portal_url="https://stadtwerke.example/kundenportal",
            cancellation_address="Stadtwerke Beispielstadt, Postfach 10 00, 12345 Beispielstadt",
        ),
        "glasfaser": provider("Glasfaser Nord", email="service@glasfaser-nord.example"),
        "funk": provider("FunkMobil", portal_url="https://funkmobil.example"),
        "elbe": provider(
            "Elbe Versicherung AG",
            email="vertrag@elbe-versicherung.example",
            phone="0800 1234567",
            address="Elbe Versicherung AG, Hafenstraße 5, 20000 Musterhafen",
        ),
        "alster": provider("Alster Assekuranz", email="service@alster-assekuranz.example"),
        "gesund": provider("Gesundheit Plus Versicherung"),
        "stream": provider("Kinoabo Plus"),
        "fit": provider("Fitwerk Studios"),
        "zeitung": provider("Beispielstädter Tageblatt"),
        "bank": provider("Musterbank Autofinanz"),
        "zoll": provider("Hauptzollamt Beispielstadt"),
    }

    def contract(title: str, type_name: str, provider_key: str, prices=(), **fields) -> dict:
        body = {
            "title": title,
            "contract_type_id": types[type_name],
            "provider_id": p[provider_key],
            "holder_person_id": fields.pop("holder", alex),
            "parties": fields.pop("parties", []),
            "payment_method": fields.pop("payment_method", "Lastschrift"),
            **fields,
        }
        created = post("/api/contracts", body)
        for price in prices:
            created = post(f"/api/contracts/{created['id']}/prices", price)
        return created

    def premium(valid_from: str, amount: str, months: int = 1, kind: str = "premium") -> dict:
        return {"valid_from": valid_from, "amount": amount, "interval_months": months, "kind": kind}

    strom = contract(
        "Ökostrom Basis",
        "Strom",
        "energie",
        start_date="2024-02-01",
        min_term_months=12,
        notice_amount=1,
        notice_unit="months",
        notice_basis="anytime",
        contract_number="ST-2024-0815",
        payment_frequency_months=1,
        object_ids=[flat, power_meter],
        custom_fields={"meter": "1ABC0000001", "annual_consumption": 2800},
        prices=[
            premium("2024-02-01", "0.3290", kind="unit_price") | {"unit": "kWh"},
            premium("2026-01-01", "0.3590", kind="unit_price") | {"unit": "kWh"},
            premium("2024-02-01", "12.50", kind="base_price"),
            premium("2024-02-01", "89.00", kind="installment"),
            premium("2026-01-01", "98.00", kind="installment"),
        ],
    )
    contract(
        "Glasfaser 500",
        "Internet",
        "glasfaser",
        start_date="2025-01-15",
        min_term_months=24,
        notice_amount=1,
        notice_unit="months",
        notice_basis="anytime",
        custom_fields={
            "tariff": "Glasfaser 500",
            "speed": "500 Mbit/s",
            "hardware": "Router (Miete)",
        },
        prices=[premium("2025-01-15", "39.99"), premium("2026-07-15", "49.99")],
    )
    contract(
        "Handy Alex",
        "Mobilfunk",
        "funk",
        start_date="2023-05-01",
        min_term_months=24,
        notice_amount=1,
        notice_unit="months",
        notice_basis="anytime",
        custom_fields={"tariff": "Allnet 20 GB", "data_volume": "20 GB"},
        prices=[premium("2023-05-01", "17.99")],
    )
    contract(
        "Handy Mia",
        "Mobilfunk",
        "funk",
        holder=alex,
        parties=[{"person_id": mia, "role": "insured"}],
        start_date="2025-09-01",
        min_term_months=24,
        notice_amount=1,
        notice_unit="months",
        notice_basis="anytime",
        custom_fields={"tariff": "Junior 10 GB", "data_volume": "10 GB"},
        prices=[premium("2025-09-01", "9.99")],
    )
    contract(
        "Kfz-Versicherung Kombi",
        "Kfz-Versicherung",
        "elbe",
        start_date="2021-03-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=1,
        notice_unit="months",
        notice_basis="term_end",
        object_ids=[car],
        contract_number="KV-77 123 456",
        custom_fields={
            "plate": "XY-KM 123",
            "sf_liability": "SF 12",
            "sf_comprehensive": "SF 10",
            "cover": "Vollkasko",
            "annual_mileage": 12000,
        },
        notes="Werkstattbindung vereinbart, dafür 15 % günstiger.",
        payment_frequency_months=12,
        payment_due_date="2027-03-01",
        tax_category="provision",
        prices=[premium("2021-03-01", "612.00", 12), premium("2026-03-01", "689.00", 12)],
    )
    contract(
        "Privathaftpflicht Familie",
        "Haftpflicht",
        "alster",
        start_date="2019-10-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        notice_basis="term_end",
        parties=[{"person_id": sam, "role": "insured"}, {"person_id": mia, "role": "insured"}],
        tax_category="provision",
        payment_frequency_months=12,
        payment_due_date="2027-10-01",
        prices=[premium("2019-10-01", "71.40", 12)],
    )
    contract(
        "Hausrat Wohnung",
        "Hausrat",
        "elbe",
        start_date="2020-06-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        notice_basis="term_end",
        object_ids=[flat],
        payment_frequency_months=12,
        payment_due_date="2027-06-01",
        prices=[premium("2020-06-01", "96.00", 12), premium("2026-06-01", "118.00", 12)],
    )
    contract(
        "Rechtsschutz",
        "Rechtsschutz",
        "alster",
        start_date="2022-01-01",
        min_term_months=36,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        notice_basis="term_end",
        prices=[premium("2022-01-01", "24.90")],
    )
    contract(
        "Zahnzusatz Sam",
        "Krankenzusatzversicherung",
        "gesund",
        holder=sam,
        start_date="2024-04-01",
        min_term_months=24,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
        notice_basis="term_end",
        prices=[premium("2024-04-01", "21.30")],
    )
    kino = contract(
        "Kinoabo Plus Familie",
        "Abo/Mitgliedschaft",
        "stream",
        start_date="2023-11-12",
        notice_amount=1,
        notice_unit="months",
        notice_basis="month_end",
        custom_fields={"tariff": "Familie", "users": 4},
        prices=[premium("2023-11-12", "13.99"), premium("2026-10-12", "17.99")],
    )
    contract(
        "Fitnessstudio Sam",
        "Abo/Mitgliedschaft",
        "fit",
        holder=sam,
        start_date="2025-02-01",
        min_term_months=12,
        renewal_months=1,
        notice_amount=4,
        notice_unit="weeks",
        notice_basis="term_end",
        prices=[premium("2025-02-01", "34.90")],
    )
    contract(
        "Tageszeitung digital",
        "Abo/Mitgliedschaft",
        "zeitung",
        status="cancelled",
        start_date="2022-03-01",
        notice_amount=1,
        notice_unit="months",
        notice_basis="month_end",
        cancelled_to="2026-12-31",
        prices=[premium("2022-03-01", "14.90")],
    )
    contract(
        "Autofinanzierung Kombi",
        "Leasing/Finanzierung",
        "bank",
        start_date="2023-04-01",
        min_term_months=48,
        notice_basis="none",
        object_ids=[car],
        prices=[premium("2023-04-01", "289.00")],
    )
    contract(
        "Kfz-Steuer Kombi",
        "Sonstiges",
        "zoll",
        start_date="2023-04-01",
        notice_basis="none",
        object_ids=[car],
        payment_frequency_months=12,
        payment_due_date="2027-04-01",
        prices=[premium("2023-04-01", "142.00", 12)],
    )

    post(
        f"/api/contracts/{kino['id']}/decisions",
        {
            "decision": "later",
            "note": "Nach den Feiertagen entscheiden",
            "follow_up_on": "2027-01-10",
        },
    )

    readings = [
        ("2024-02-01", 41210),
        ("2024-08-01", 42580),
        ("2025-02-01", 44090),
        ("2025-08-01", 45410),
        ("2026-02-01", 46930),
        ("2026-08-01", 48220),
        ("2026-12-01", 49210),
    ]
    for read_on, value in readings:
        post(f"/api/meters/{power_meter}/readings", {"read_on": read_on, "value": value})

    print(f"Demo-Haushalt angelegt ({date.today():%d.%m.%Y}). Anmeldung: {EMAIL} / {PASSWORD}")
    print(f"TOTP-Geheimnis für die Authenticator-App: {DEMO_TOTP_SECRET}")
    _ = strom


if __name__ == "__main__":
    main()
