import pytest

from app.models import Household, Role

from .helpers import make_household, make_user, sign_in


@pytest.fixture
def admin(client, db):
    user = make_user(db, make_household(db), "marco@example.org")
    sign_in(client, user)
    return user


def _rule(client, kind="consumer_auto_renewal"):
    rules = client.get("/api/check-rules").json()
    return next(r for r in rules if r["kind"] == kind)


def _contract(client, **extra):
    body = {
        "title": "Handyvertrag",
        "contract_date": "2023-05-01",
        "start_date": "2023-06-01",
        "min_term_months": 24,
        "renewal_months": 12,
        "notice_amount": 1,
        "notice_unit": "months",
        "custom_fields": {},
        **extra,
    }
    res = client.post("/api/contracts", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _update(client, rule, **changes):
    body = {k: rule[k] for k in ("label", "message", "params", "enabled")}
    body.update(changes)
    return client.put(f"/api/check-rules/{rule['id']}", json=body)


def test_list_shows_description_and_matches(client, admin):
    contract = _contract(client)
    _contract(client, title="Alt", contract_date="2020-01-01", start_date="2020-01-01")
    rule = _rule(client)
    assert "01.03.2022" in rule["description"]
    assert rule["has_default"] is True
    assert [m["id"] for m in rule["matches"]] == [contract["id"]]


def test_disabling_removes_hint_but_keeps_matches(client, admin):
    contract = _contract(client)
    assert client.get(f"/api/contracts/{contract['id']}").json()["hints"]
    res = _update(client, _rule(client), enabled=False)
    assert res.status_code == 200, res.text
    assert res.json()["matches"]  # still shown, so the user sees the effect
    assert client.get(f"/api/contracts/{contract['id']}").json()["hints"] == []


def test_parameters_change_the_result(client, admin):
    _contract(client)
    rule = _rule(client)
    res = _update(client, rule, params={**rule["params"], "since": "2024-01-01"})
    assert res.status_code == 200
    assert res.json()["matches"] == []
    assert "01.01.2024" in res.json()["description"]


def test_exempt_area_must_exist(client, admin):
    rule = _rule(client)
    res = _update(client, rule, params={**rule["params"], "exempt_areas": ["gibt_es_nicht"]})
    assert res.status_code == 400
    assert "Bereich" in res.json()["detail"]


def test_invalid_params_are_refused(client, admin):
    rule = _rule(client)
    res = _update(client, rule, params={**rule["params"], "since": ""})
    assert res.status_code == 400
    assert "Stichtag" in res.json()["detail"]


def test_reset_restores_default_text(client, admin):
    rule = _rule(client)
    _update(client, rule, label="Meine Regel", message="Eigener Text", enabled=False)
    res = client.post(f"/api/check-rules/{rule['id']}/reset")
    assert res.status_code == 200
    out = res.json()
    assert out["label"] == rule["label"] and out["message"] == rule["message"]
    assert out["enabled"] is False  # reset does not switch the rule back on


def test_only_admins_change_rules(client, db, admin):
    member = make_user(db, db.get(Household, admin.household_id), "m@example.org", role=Role.MEMBER)
    rule = _rule(client)
    sign_in(client, member)
    assert client.get("/api/check-rules").status_code == 200
    assert _update(client, rule, enabled=False).status_code == 403
    assert client.post(f"/api/check-rules/{rule['id']}/reset").status_code == 403


def test_other_household_cannot_change(client, db, admin):
    rule = _rule(client)
    stranger = make_user(db, make_household(db, "Andere"), "fremd@example.org")
    sign_in(client, stranger)
    assert _update(client, rule, enabled=False).status_code == 404
