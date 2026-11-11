import pytest

from app.models import ContractType, Role
from app.services.defaults import ensure_defaults

from .helpers import make_household, make_user, sign_in


@pytest.fixture
def admin(db):
    return make_user(db, make_household(db), "marco@example.org")


def _areas(client):
    return client.get("/api/areas").json()


def test_household_starts_with_nine_areas_including_business(client, admin):
    sign_in(client, admin)
    areas = _areas(client)
    assert [a["key"] for a in areas][-1] == "business"
    assert len(areas) == 9
    insurance = next(a for a in areas if a["key"] == "insurance")
    assert insurance["name"] == "Absicherung" and insurance["type_count"] > 0


def test_create_rename_and_use_area(client, admin):
    sign_in(client, admin)
    res = client.post("/api/areas", json={"name": "Haus & Garten"})
    assert res.status_code == 201, res.text
    area = res.json()
    assert area["key"] == "haus_garten" and area["position"] == 9
    assert client.post("/api/areas", json={"name": "haus & garten"}).status_code == 409

    res = client.post(
        "/api/contract-types",
        json={"name": "Gärtner", "area": "haus_garten", "field_definitions": []},
    )
    assert res.status_code == 201, res.text
    bad = client.post("/api/contract-types", json={"name": "X", "area": "gibt_es_nicht"})
    assert bad.status_code == 400

    renamed = client.put(f"/api/areas/{area['id']}", json={"name": "Garten", "position": 0})
    assert renamed.status_code == 200
    assert renamed.json()["key"] == "haus_garten"  # key stays, only the name changes
    first = [a["name"] for a in _areas(client) if a["position"] == 0]
    assert "Garten" in first


def test_contract_reports_use_area_key(client, admin):
    sign_in(client, admin)
    business = next(a for a in _areas(client) if a["key"] == "business")
    type_id = client.post(
        "/api/contract-types", json={"name": "Coworking", "area": business["key"]}
    ).json()["id"]
    contract = client.post(
        "/api/contracts", json={"title": "Desk", "contract_type_id": type_id}
    ).json()
    assert contract["area"] == "business"
    listed = client.get("/api/contracts", params={"area": "business"}).json()
    assert [c["title"] for c in listed] == ["Desk"]


def test_delete_only_unused_areas(client, admin):
    sign_in(client, admin)
    areas = {a["key"]: a for a in _areas(client)}
    assert client.delete(f"/api/areas/{areas['insurance']['id']}").status_code == 409
    assert client.delete(f"/api/areas/{areas['business']['id']}").status_code == 204
    assert "business" not in {a["key"] for a in _areas(client)}


def test_deleted_defaults_stay_deleted_after_restart_seed(client, db, admin):
    sign_in(client, admin)
    business = next(a for a in _areas(client) if a["key"] == "business")
    client.delete(f"/api/areas/{business['id']}")
    sonstiges = next(
        t for t in client.get("/api/contract-types").json() if t["name"] == "Sonstiges"
    )
    assert client.delete(f"/api/contract-types/{sonstiges['id']}").status_code == 204
    ensure_defaults(db, admin.household_id)  # runs on every container start
    db.commit()
    assert "business" not in {a["key"] for a in _areas(client)}
    names = set(db.query(ContractType.name).filter(ContractType.household_id == admin.household_id))
    assert ("Sonstiges",) not in names


def test_only_admins_change_areas(client, db, admin):
    from app.models import Household

    member = make_user(db, db.get(Household, admin.household_id), "a@example.org", role=Role.MEMBER)
    sign_in(client, member)
    assert len(_areas(client)) == 9
    assert client.post("/api/areas", json={"name": "Neu"}).status_code == 403


def test_other_household_cannot_touch_areas(client, db, admin):
    sign_in(client, admin)
    area = _areas(client)[0]
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert client.put(f"/api/areas/{area['id']}", json={"name": "X"}).status_code == 404
    assert client.delete(f"/api/areas/{area['id']}").status_code == 404
