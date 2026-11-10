"""Administrative commands.

    python -m app.cli create-admin --email marco@example.org --name "Marco" --household "Familie"
    python -m app.cli seed   # add missing default contract types and check rules
    KONTOR_METABASE_PASSWORD=… python -m app.cli metabase-user   # read-only role for Metabase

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


METABASE_ROLE = "kontor_metabase"
METABASE_VIEWS = (
    "v_kosten_monat",
    "v_kosten_bereich",
    "v_preisverlauf",
    "v_fristen",
    "v_verbrauch_jahr",
)


def metabase_user() -> None:
    """Create or update the read-only role for Metabase (password from KONTOR_METABASE_PASSWORD)."""
    import os

    from sqlalchemy import text

    password = os.environ.get("KONTOR_METABASE_PASSWORD", "")
    if len(password) < 16:
        sys.exit("KONTOR_METABASE_PASSWORD fehlt oder ist kürzer als 16 Zeichen.")
    with SessionLocal() as db:
        exists = db.scalar(text("select 1 from pg_roles where rolname = :r"), {"r": METABASE_ROLE})
        verb = "ALTER" if exists else "CREATE"
        # Identifiers cannot be bound parameters; the password is quoted by Postgres itself.
        quoted = db.scalar(text("select quote_literal(:p)"), {"p": password})
        db.execute(text(f"{verb} ROLE {METABASE_ROLE} LOGIN PASSWORD {quoted}"))
        db.execute(text(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {METABASE_ROLE}"))
        db.execute(text(f"GRANT USAGE ON SCHEMA public TO {METABASE_ROLE}"))
        db.execute(text(f"GRANT SELECT ON {', '.join(METABASE_VIEWS)} TO {METABASE_ROLE}"))
        db.commit()
    print(f"Rolle {METABASE_ROLE} {'aktualisiert' if exists else 'angelegt'}; liest nur die Views.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Verwalter-Konto anlegen")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--household", required=True)
    sub.add_parser("seed", help="Standard-Vertragsarten und Prüfregeln ergänzen")
    sub.add_parser("metabase-user", help="Lesenden Datenbankbenutzer für Metabase anlegen")
    args = parser.parse_args()

    if args.command == "create-admin":
        create_admin(args.email, args.name, args.household)
    elif args.command == "metabase-user":
        metabase_user()
    elif args.command == "seed":
        with SessionLocal() as db:
            ensure_defaults_for_all(db)


if __name__ == "__main__":
    main()
