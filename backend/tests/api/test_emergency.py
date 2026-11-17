from app.models import Provider, Role

from .helpers import make_household, make_user, sign_in


def _setup(client, db):
    household = make_household(db)
    admin = make_user(db, household, "marco@example.org")
    member = make_user(db, household, "anna@example.org", role=Role.MEMBER)
    provider = Provider(household_id=household.id, name="seewind", phone="040 123456")
    db.add(provider)
    db.commit()
    sign_in(client, admin)
    client.post(
        "/api/contracts",
        json={
            "title": "Kfz-Versicherung",
            "provider_id": str(provider.id),
            "notice_amount": 3,
            "notice_unit": "months",
        },
    )
    client.post("/api/contracts", json={"title": "Geheim", "is_private": True})
    client.post("/api/contracts", json={"title": "Alt", "status": "ended"})
    return admin, member


def test_notes_only_admins_change(client, db):
    admin, member = _setup(client, db)
    assert client.get("/api/emergency/notes").json() == {"notes": ""}
    res = client.put("/api/emergency/notes", json={"notes": " Ordner im Arbeitszimmer \n"})
    assert res.json() == {"notes": "Ordner im Arbeitszimmer"}
    sign_in(client, member)
    assert client.get("/api/emergency/notes").json()["notes"] == "Ordner im Arbeitszimmer"
    assert client.put("/api/emergency/notes", json={"notes": "x"}).status_code == 403


def test_pdf_with_visible_running_contracts(client, db):
    from app.api.emergency import entries
    from app.models import User

    admin, member = _setup(client, db)
    res = client.get("/api/emergency/pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")
    assert "Notfall-Uebersicht" in res.headers["content-disposition"]

    from datetime import date

    titles = {e.title for e in entries(db, db.get(User, admin.id), date.today())}
    assert titles == {"Kfz-Versicherung", "Geheim"}  # not the ended one
    kfz = next(e for e in entries(db, db.get(User, admin.id), date.today()) if e.provider)
    assert kfz.phone == "040 123456"
    assert kfz.notice == "3 Monate zum Laufzeitende"
    member_titles = {e.title for e in entries(db, db.get(User, member.id), date.today())}
    assert member_titles == {"Kfz-Versicherung"}  # private one hidden
