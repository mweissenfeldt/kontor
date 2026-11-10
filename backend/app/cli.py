"""Administrative commands.

    python -m app.cli create-admin --email marco@example.org --name "Marco" --household "Familie"
    python -m app.cli seed   # add missing default contract types and check rules

The password is asked for interactively. The second factor is set up at the
first login in the web app.
"""

import argparse
import getpass
import sys

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Household, Role, User
from app.services import security
from app.services.defaults import ensure_defaults, ensure_defaults_for_all


def create_admin(email: str, name: str, household_name: str) -> None:
    password = getpass.getpass("Passwort: ")
    if len(password) < security.MIN_PASSWORD_LENGTH:
        sys.exit(f"Passwort muss mindestens {security.MIN_PASSWORD_LENGTH} Zeichen haben.")
    if password != getpass.getpass("Passwort wiederholen: "):
        sys.exit("Passwörter stimmen nicht überein.")

    with SessionLocal() as db:
        if db.scalar(select(User).where(func.lower(User.email) == email.lower())):
            sys.exit(f"{email} existiert bereits.")
        household = db.scalar(select(Household).where(Household.name == household_name))
        if household is None:
            household = Household(name=household_name)
            db.add(household)
            db.flush()
            ensure_defaults(db, household.id)
        db.add(
            User(
                household_id=household.id,
                email=email.lower(),
                name=name,
                role=Role.ADMIN,
                password_hash=security.hash_password(password),
            )
        )
        db.commit()
    print(f"Verwalter {email} angelegt (Haushalt „{household_name}“).")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Verwalter-Konto anlegen")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--household", required=True)
    sub.add_parser("seed", help="Standard-Vertragsarten und Prüfregeln ergänzen")
    args = parser.parse_args()

    if args.command == "create-admin":
        create_admin(args.email, args.name, args.household)
    elif args.command == "seed":
        with SessionLocal() as db:
            ensure_defaults_for_all(db)


if __name__ == "__main__":
    main()
