import pytest

from app.models import Person, Provider, Role
from tests.api.helpers import make_household, make_user, sign_in

CSV = (
    "Name,Payment Cycle,Next Payment,Renewal,Category,Payment Method,Paid By,Price,Notes,"
    "URL,State,Notifications,Cancellation Date,Active\n"
    "Muster Leben – BU Anna,Monthly,2026-12-01,Automatic,Versicherungen,SEPA,Anna_W,"
    "€89.68,Vertrags-Nr. 123456789,,Enabled,Disabled,,Yes\n"
    "Muster Kfz-Versicherung (Golf HH-AB 123),Yearly,2027-05-06,Automatic,Auto,SEPA,Marco_W,"
    "€1150.85,Vers.-Nr. 555,,Enabled,Disabled,,Yes\n"
    "Netflix,Monthly,2026-12-01,Automatic,Entertainment,PayPal,Marco_W,€19.99,,,Enabled,"
    "Disabled,,Yes\n"
    "Alte Zeitung,Monthly,2026-01-01,Automatic,,SEPA,Marco_W,€9.90,,,Disabled,Disabled,,No\n"
)


@pytest.fixture
def admin(db):
    household = make_household(db)
    user = make_user(db, household, "marco@example.org", with_person=False)
    db.add(Person(household_id=household.id, name="Marco Muster", user_id=user.id))
    db.commit()
    return user


def compare(client):
    res = client.post("/api/wallos/compare", json={"filename": "s.csv", "content": CSV})
    assert res.status_code == 200, res.text
    return {r["name"]: r for r in res.json()}


def test_compare_proposes_complete_contracts(client, admin):
    sign_in(client, admin)
    rows = compare(client)
    assert set(rows) == {
        "Muster Leben – BU Anna",
        "Muster Kfz-Versicherung (Golf HH-AB 123)",
        "Netflix",
    }
    bu = rows["Muster Leben – BU Anna"]["suggestion"]
    assert bu["contract_type_name"] == "Berufsunfähigkeit" and bu["contract_type_id"]
    assert (bu["provider_name"], bu["provider_exists"]) == ("Muster Leben", False)
    assert (bu["person_name"], bu["person_exists"]) == ("Anna", False)
    assert bu["contract_number"] == "123456789"
    netflix = rows["Netflix"]["suggestion"]
    assert (netflix["person_name"], netflix["person_exists"]) == ("Marco Muster", True)


def test_import_creates_providers_persons_and_full_contracts(client, db, admin):
    sign_in(client, admin)
    rows = compare(client)
    selection = [{"index": r["index"], "action": "create"} for r in rows.values()]
    res = client.post(
        "/api/wallos/import", json={"filename": "s.csv", "content": CSV, "rows": selection}
    )
    assert res.status_code == 200, res.text
    assert len(res.json()) == 3

    contracts = {c["title"]: c for c in client.get("/api/contracts").json()}
    bu = contracts["Muster Leben – BU Anna"]
    assert bu["provider_name"] == "Muster Leben"
    assert bu["holder_name"] == "Anna"
    assert bu["contract_type_name"] == "Berufsunfähigkeit"
    assert bu["contract_number"] == "123456789"
    assert bu["payment_method"] == "Lastschrift (SEPA)"
    assert bu["monthly_cost"] == "89.68"
    # Type defaults are filled in, the start date stays open for the user.
    assert (bu["min_term_months"], bu["renewal_months"], bu["notice_amount"]) == (12, 12, 3)
    assert bu["start_date"] is None and bu["deadline"]["traffic_light"] == "grey"
    assert bu["field_sources"]["contract_number"] == "wallos"
    assert bu["field_sources"]["notice_amount"] == "type_default"

    car = contracts["Muster Kfz-Versicherung (Golf HH-AB 123)"]
    assert car["custom_fields"] == {"plate": "HH-AB 123"}
    assert car["prices"][0]["interval_months"] == 12
    assert car["provider_name"] == "Muster"
    assert contracts["Netflix"]["holder_name"] == "Marco Muster"

    assert db.query(Person).filter_by(name="Anna").count() == 1
    assert db.query(Provider).count() == 3

    # A second comparison recognises everything as captured.
    assert all(r["contract_id"] for r in compare(client).values())


def test_corrections_from_the_review_are_applied(client, admin):
    sign_in(client, admin)
    rows = compare(client)
    types = {t["name"]: t["id"] for t in client.get("/api/contract-types").json()}
    netflix = rows["Netflix"]
    res = client.post(
        "/api/wallos/import",
        json={
            "filename": "s.csv",
            "content": CSV,
            "rows": [
                {
                    "index": netflix["index"],
                    "action": "create",
                    "contract_type_id": types["Sonstiges"],
                    "provider_name": "Netflix Intl.",
                }
            ],
        },
    )
    assert res.status_code == 200
    [contract] = client.get("/api/contracts").json()
    assert contract["contract_type_name"] == "Sonstiges"
    assert contract["provider_name"] == "Netflix Intl."


def test_enrich_fills_only_empty_fields(client, admin):
    sign_in(client, admin)
    created = client.post("/api/contracts", json={"title": "Netflix", "notes": "eigene Notiz"})
    contract_id = created.json()["id"]
    row = compare(client)["Netflix"]
    assert row["contract_id"] == contract_id and row["can_enrich"] is True

    res = client.post(
        "/api/wallos/import",
        json={
            "filename": "s.csv",
            "content": CSV,
            "rows": [{"index": row["index"], "action": "enrich"}],
        },
    )
    assert res.status_code == 200, res.text
    contract = client.get(f"/api/contracts/{contract_id}").json()
    assert contract["provider_name"] == "Netflix"
    assert contract["payment_method"] == "PayPal"
    assert contract["monthly_cost"] == "19.99"
    assert contract["notes"] == "eigene Notiz"
    assert compare(client)["Netflix"]["can_enrich"] is False


def test_restricted_users_cannot_import(client, db, admin):
    household_id = admin.household_id
    from app.models import Household

    restricted = make_user(
        db, db.get(Household, household_id), "oma@example.org", role=Role.RESTRICTED
    )
    sign_in(client, restricted)
    res = client.post("/api/wallos/import", json={"filename": "s.csv", "content": CSV, "rows": []})
    assert res.status_code == 403


def test_unknown_row_is_rejected(client, admin):
    sign_in(client, admin)
    res = client.post(
        "/api/wallos/import",
        json={
            "filename": "s.csv",
            "content": CSV,
            "rows": [{"index": 3, "action": "create"}],
        },
    )
    assert res.status_code == 400


def test_saving_the_form_confirms_suggested_values(client, admin):
    sign_in(client, admin)
    rows = compare(client)
    row = rows["Muster Leben – BU Anna"]
    client.post(
        "/api/wallos/import",
        json={
            "filename": "s.csv",
            "content": CSV,
            "rows": [{"index": row["index"], "action": "create"}],
        },
    )
    [contract] = client.get("/api/contracts").json()
    assert contract["field_sources"]["notice_amount"] == "type_default"
    keys = [
        "title",
        "provider_id",
        "contract_type_id",
        "holder_person_id",
        "min_term_months",
        "renewal_months",
        "notice_amount",
        "notice_unit",
        "notice_basis",
    ]
    body = {k: contract[k] for k in keys} | {"start_date": "2024-01-01"}
    saved = client.put(f"/api/contracts/{contract['id']}", json=body).json()
    assert "type_default" not in saved["field_sources"].values()
