import pyotp
import pytest

from app.models import Household, Role, User
from app.services import security

PASSWORD = "richtig-langes-passwort"


@pytest.fixture
def household(db):
    h = Household(name="Test")
    db.add(h)
    db.commit()
    return h


def make_user(db, household, email="marco@example.org", role=Role.ADMIN, totp_secret=None):
    user = User(
        household_id=household.id,
        email=email,
        name=email.split("@")[0],
        role=role,
        password_hash=security.hash_password(PASSWORD),
    )
    if totp_secret:
        from datetime import UTC, datetime

        user.totp_secret = totp_secret
        user.totp_confirmed_at = datetime.now(UTC)
    db.add(user)
    db.commit()
    return user


def login(client, email="marco@example.org", password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def enroll_totp(client) -> tuple[str, list[str]]:
    secret_uri = client.post("/api/auth/totp/setup").json()["uri"]
    secret = pyotp.parse_uri(secret_uri).secret
    res = client.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()})
    assert res.status_code == 200, res.text
    return secret, res.json()["recovery_codes"]


def test_wrong_password_is_rejected(client, db, household):
    make_user(db, household)
    assert login(client, password="falsch").status_code == 401
    assert login(client, email="unbekannt@example.org").status_code == 401


def test_first_login_requires_enrollment_before_access(client, db, household):
    make_user(db, household)
    res = login(client)
    assert res.status_code == 200
    assert res.json()["state"] == "enroll_2fa"
    # Protected endpoints stay closed until a second factor is set up.
    assert client.get("/api/users").status_code == 403


def test_totp_enrollment_activates_session_and_issues_recovery_codes(client, db, household):
    make_user(db, household)
    login(client)
    old_cookie = client.cookies.get("kontor_session")
    _, codes = enroll_totp(client)
    assert len(codes) == security.RECOVERY_CODE_COUNT
    assert client.get("/api/auth/me").json()["state"] == "active"
    assert client.cookies.get("kontor_session") != old_cookie  # token rotated
    assert client.get("/api/users").status_code == 200


def test_second_login_requires_totp(client, db, household):
    secret = pyotp.random_base32()
    make_user(db, household, totp_secret=secret)
    assert login(client).json()["state"] == "pending_2fa"
    assert client.get("/api/users").status_code == 403
    assert client.post("/api/auth/totp/verify", json={"code": "000000"}).status_code == 400
    res = client.post("/api/auth/totp/verify", json={"code": pyotp.TOTP(secret).now()})
    assert res.status_code == 200
    assert res.json()["state"] == "active"


def test_pending_session_cannot_set_up_a_new_factor(client, db, household):
    make_user(db, household, totp_secret=pyotp.random_base32())
    login(client)
    assert client.post("/api/auth/totp/setup").status_code == 403
    assert client.post("/api/auth/passkey/register/options").status_code == 403


def test_recovery_code_works_once(client, db, household):
    make_user(db, household)
    login(client)
    _, codes = enroll_totp(client)
    client.post("/api/auth/logout")

    login(client)
    assert client.post("/api/auth/recovery/verify", json={"code": codes[0]}).json()["state"] == (
        "active"
    )
    client.post("/api/auth/logout")

    login(client)
    assert client.post("/api/auth/recovery/verify", json={"code": codes[0]}).status_code == 400


def test_login_is_locked_after_repeated_failures(client, db, household):
    make_user(db, household)
    for _ in range(5):
        assert login(client, password="falsch").status_code == 401
    assert login(client).status_code == 429


def test_logout_ends_session(client, db, household):
    make_user(db, household)
    login(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_passkey_options_are_offered(client, db, household):
    make_user(db, household)
    login(client)
    options = client.post("/api/auth/passkey/register/options").json()
    assert options["rp"]["id"] == "localhost"
    assert options["user"]["name"] == "marco@example.org"
    assert options["challenge"]


def test_only_admins_manage_users(client, db, household):
    make_user(db, household, email="kind@example.org", role=Role.MEMBER)
    login(client, email="kind@example.org")
    enroll_totp(client)
    assert client.get("/api/users").status_code == 403


def test_admin_creates_user(client, db, household):
    make_user(db, household)
    login(client)
    enroll_totp(client)
    res = client.post(
        "/api/users",
        json={
            "email": "Anna@Example.org",
            "name": "Anna",
            "role": "admin",
            "password": "noch-ein-langes-passwort",
        },
    )
    assert res.status_code == 201
    assert res.json()["email"] == "anna@example.org"
    assert res.json()["has_second_factor"] is False
