# ruff: noqa: E501  (bank export fixtures are long lines)
import pytest

from app.models import BankMatch, Contract, Household, Provider, Role

from .helpers import make_household, make_user, sign_in

HEADER = '"Girokonto";"DE33330333331112223334"\n""\n"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"\n'


def row(d, payee, amount, creditor="", mandate=""):
    return f'"{d}";"{d}";"Gebucht";"Marco";"{payee}";"";"Ausgang";"";"{amount} €";"{creditor}";"{mandate}";""\n'


DKB = (
    HEADER
    + row("15.10.24", "Thermotec GmbH", "-220,00", "DE98ZZZ09999999999", "VAI-123")
    + row("15.10.25", "Thermotec GmbH", "-240,00", "DE98ZZZ09999999999", "VAI-123")
    + row("05.09.26", "Netflix", "-12,99")
    + row("05.10.26", "Netflix", "-12,99")
    + row("01.10.26", "Einmal GmbH", "-80,00")
)


@pytest.fixture
def admin(client, db):
    user = make_user(db, make_household(db), "marco@example.org")
    sign_in(client, user)
    return user


@pytest.fixture
def heating(client, db, admin):
    provider = Provider(household_id=admin.household_id, name="Thermotec")
    db.add(provider)
    db.commit()
    res = client.post(
        "/api/contracts",
        json={"title": "Wartung Therme", "provider_id": str(provider.id), "custom_fields": {}},
    )
    contract = res.json()
    client.post(
        f"/api/contracts/{contract['id']}/prices",
        json={
            "valid_from": "2024-01-01",
            "amount": "220",
            "interval_months": 12,
            "kind": "premium",
        },
    )
    return contract


def _analyze(client, **extra):
    res = client.post(
        "/api/bank/analyze", json={"files": [{"filename": "dkb.csv", "content": DKB}], **extra}
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_analyze_proposes_rhythm_due_date_price_and_mandate(client, heating):
    out = _analyze(client)
    assert out["files"][0]["transactions"] == 5
    assert out["matched"] == 2
    s = out["suggestions"][0]
    assert s["contract_id"] == heating["id"]
    assert s["methods"] == ["Name"]
    assert s["proposed_frequency"] == 12
    assert s["proposed_due_date"] == "2025-10-15"
    assert s["proposed_mandate"] == "VAI-123"
    assert s["proposed_creditor_id"] == "DE98ZZZ09999999999"
    assert s["amount_differs"] is True
    assert s["price"] == {
        "valid_from": "2025-10-15",
        "amount": "240.00",
        "interval_months": 12,
        "kind": "premium",
    }
    assert [u["counterparty"] for u in out["unmatched"]] == ["Netflix"]


def test_apply_writes_proposals_and_keeps_only_matched_bookings(client, db, heating):
    s = _analyze(client)["suggestions"][0]
    body = {
        "items": [
            {
                "contract_id": s["contract_id"],
                "payment_frequency_months": s["proposed_frequency"],
                "payment_due_date": s["proposed_due_date"],
                "mandate_reference": s["proposed_mandate"],
                "creditor_id": s["proposed_creditor_id"],
                "price": s["price"],
                "amount_differs": True,
                "bookings": s["bookings"],
            }
        ]
    }
    res = client.post("/api/bank/apply", json=body)
    assert res.status_code == 200, res.text
    assert res.json() == {"contracts": 1, "bookings_saved": 2}
    contract = client.get(f"/api/contracts/{heating['id']}").json()
    assert contract["payment_due_date"] == "2025-10-15"
    assert contract["payment_frequency_months"] == 12
    assert contract["mandate_reference"] == "VAI-123"
    assert contract["field_sources"]["payment_due_date"] == "bank"
    assert contract["next_payment_amount"] == "240.00"
    assert db.query(BankMatch).count() == 2
    assert db.query(Provider).one().creditor_id == "DE98ZZZ09999999999"
    # Applying again stores no duplicates; now the mandate matches directly.
    assert client.post("/api/bank/apply", json=body).json()["bookings_saved"] == 0
    again = _analyze(client)["suggestions"][0]
    assert again["methods"] == ["Mandatsreferenz"]
    assert again["proposed_due_date"] is None and again["price"] is None


def test_manual_assignment_of_unmatched_group(client, db, admin):
    contract = client.post(
        "/api/contracts", json={"title": "Streaming", "custom_fields": {}}
    ).json()
    key = next(u["key"] for u in _analyze(client)["unmatched"] if u["counterparty"] == "Netflix")
    out = _analyze(client, assignments={key: contract["id"]})
    s = next(x for x in out["suggestions"] if x["contract_id"] == contract["id"])
    assert s["methods"] == ["Zuordnung"]
    assert s["proposed_frequency"] == 1
    assert [u["counterparty"] for u in out["unmatched"]] == ["Thermotec GmbH"]


def test_bad_file(client, admin):
    res = client.post(
        "/api/bank/analyze", json={"files": [{"filename": "x.csv", "content": "a;b\n1;2"}]}
    )
    assert res.status_code == 400
    assert "Buchungsdatum" in res.json()["detail"]


def test_restricted_and_other_household(client, db, admin, heating):
    restricted = make_user(
        db, db.get(Household, admin.household_id), "k@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    assert (
        client.post(
            "/api/bank/analyze", json={"files": [{"filename": "d.csv", "content": DKB}]}
        ).status_code
        == 403
    )
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert _analyze(client)["suggestions"] == []
    res = client.post("/api/bank/apply", json={"items": [{"contract_id": heating["id"]}]})
    assert res.status_code == 404
    assert db.get(Contract, heating["id"]).payment_due_date is None
