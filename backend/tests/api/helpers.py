from datetime import UTC, datetime

import pyotp

from app.models import Household, Person, Role, User
from app.services import security
from app.services.defaults import ensure_defaults

PASSWORD = "richtig-langes-passwort"


def make_household(db, name="Test") -> Household:
    household = Household(name=name)
    db.add(household)
    db.flush()
    ensure_defaults(db, household.id)
    db.commit()
    return household


def make_user(db, household, email, role=Role.ADMIN, with_person=True) -> User:
    """User with a confirmed TOTP factor and (optionally) a linked person."""
    user = User(
        household_id=household.id,
        email=email,
        name=email.split("@")[0],
        role=role,
        password_hash=security.hash_password(PASSWORD),
        totp_secret=pyotp.random_base32(),
        totp_confirmed_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()
    if with_person:
        db.add(Person(household_id=household.id, name=user.name, user_id=user.id))
    db.commit()
    return user


def sign_in(client, user: User) -> None:
    client.cookies.clear()
    res = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert res.status_code == 200, res.text
    res = client.post("/api/auth/totp/verify", json={"code": pyotp.TOTP(user.totp_secret).now()})
    assert res.status_code == 200, res.text
