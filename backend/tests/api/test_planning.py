from datetime import date, timedelta

import pytest

from app.models import Role
from tests.api.helpers import make_household, make_user, sign_in


@pytest.fixture
def household(db):
    return make_household(db)


@pytest.fixture
def admin(db, household):
    return make_user(db, household, "marco@example.org")


@pytest.fixture
def partner(db, household):
    return make_user(db, household, "anna@example.org")


def create(client, **fields):
    res = client.post("/api/contracts", json={"title": "Vertrag", **fields})
    assert res.status_code == 201, res.text
    return res.json()


def test_decision_is_recorded_and_shown_on_the_contract(client, admin):
    sign_in(client, admin)
    contract = create(client)
    assert contract["decision"] is None
    res = client.post(
        f"/api/contracts/{contract['id']}/decisions",
        json={"decision": "cancel", "note": "zu teuer", "follow_up_on": "2027-01-15"},
    )
    assert res.status_code == 201
    decision = res.json()["decision"]
    assert decision["decision"] == "cancel"
    assert decision["decided_on"] == date.today().isoformat()
    assert decision["decided_by_name"] == "marco"

    client.post(f"/api/contracts/{contract['id']}/decisions", json={"decision": "keep"})
    assert client.get(f"/api/contracts/{contract['id']}").json()["decision"]["decision"] == "keep"
    history = client.get(f"/api/contracts/{contract['id']}/decisions").json()
    assert [d["decision"] for d in history] == ["keep", "cancel"]


def test_deadlines_list_calculated_and_manual(client, admin):
    sign_in(client, admin)
    contract = create(
        client,
        title="Hausrat",
        start_date="2025-01-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
    )
    due = (date.today() + timedelta(days=40)).isoformat()
    res = client.post(
        f"/api/contracts/{contract['id']}/deadlines",
        json={"kind": "inspection", "due_date": due, "rule": "TÜV"},
    )
    assert res.status_code == 201
    manual = res.json()

    items = client.get("/api/deadlines").json()
    kinds = {d["kind"]: d for d in items}
    assert kinds["cancellation"]["is_calculated"] is True
    assert kinds["inspection"]["contract_title"] == "Hausrat"
    assert [d["due_date"] for d in items] == sorted(d["due_date"] for d in items)

    done = client.put(f"/api/deadlines/{manual['id']}", json={"status": "done"})
    assert done.json()["status"] == "done"
    assert all(d["id"] != manual["id"] for d in client.get("/api/deadlines").json())
    assert client.delete(f"/api/deadlines/{manual['id']}").status_code == 204


def test_calculated_deadline_cannot_be_deleted_or_moved(client, admin):
    sign_in(client, admin)
    create(
        client,
        start_date="2025-01-01",
        min_term_months=12,
        renewal_months=12,
        notice_amount=3,
        notice_unit="months",
    )
    calc = client.get("/api/deadlines").json()[0]
    res = client.put(
        f"/api/deadlines/{calc['id']}", json={"status": "open", "due_date": "2030-01-01"}
    )
    assert res.json()["due_date"] == calc["due_date"]
    assert client.delete(f"/api/deadlines/{calc['id']}").status_code == 409


def test_history_and_activity_of_others(client, admin, partner):
    sign_in(client, admin)
    contract = create(client, title="Strom", notes="alt")
    body = {"title": "Strom", "notes": "neu"}
    client.put(f"/api/contracts/{contract['id']}", json=body)
    history = client.get(f"/api/contracts/{contract['id']}/history").json()
    assert {(h["field"], h["new_value"]) for h in history} >= {("notes", "neu")}
    # Own changes are not "activity".
    assert client.get("/api/activity").json()["items"] == []

    sign_in(client, partner)
    activity = client.get("/api/activity").json()["items"]
    assert activity and activity[0]["user_name"] == "marco"
    assert activity[0]["contract_title"] == "Strom"
    assert client.post("/api/activity/seen").status_code == 204
    assert client.get("/api/activity").json()["items"] == []


def test_restricted_user_cannot_add_deadlines(client, db, household, admin):
    sign_in(client, admin)
    contract = create(client)
    viewer = make_user(db, household, "oma@example.org", role=Role.RESTRICTED)
    sign_in(client, viewer)
    res = client.post(
        f"/api/contracts/{contract['id']}/deadlines",
        json={"kind": "inspection", "due_date": "2027-01-01"},
    )
    assert res.status_code == 404


def test_saved_views_are_per_user(client, admin, partner):
    sign_in(client, admin)
    res = client.post(
        "/api/views",
        json={"name": "Versicherungen", "config": {"area": "insurance", "group": "holder"}},
    )
    assert res.status_code == 201
    view = res.json()
    # Same name overwrites.
    client.post("/api/views", json={"name": "Versicherungen", "config": {"area": "insurance"}})
    views = client.get("/api/views").json()
    assert len(views) == 1 and views[0]["config"] == {"area": "insurance"}

    sign_in(client, partner)
    assert client.get("/api/views").json() == []
    assert client.delete(f"/api/views/{view['id']}").status_code == 404
