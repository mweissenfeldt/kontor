"""Who may see and edit which contract (SPEC.md, "Benutzer und Rechte").

- Verwalter (admin): everything.
- Mitglied (member): sees all contracts except private ones of others; edits
  contracts where their person is a party or they are responsible.
- Eingeschränkt (restricted): sees only contracts where their person is holder
  or party; read-only.
- Private contracts: only admins and the persons involved.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Contract, Person, Role, User


def own_person_ids(db: Session, user: User) -> set[uuid.UUID]:
    return set(db.scalars(select(Person.id).where(Person.user_id == user.id)))


def _involved(contract: Contract, person_ids: set[uuid.UUID]) -> bool:
    if contract.holder_person_id in person_ids:
        return True
    return any(p.person_id in person_ids for p in contract.parties)


def can_view(user: User, contract: Contract, person_ids: set[uuid.UUID]) -> bool:
    if contract.household_id != user.household_id:
        return False
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.RESTRICTED or contract.is_private:
        return _involved(contract, person_ids)
    return True


def can_edit(user: User, contract: Contract, person_ids: set[uuid.UUID]) -> bool:
    if not can_view(user, contract, person_ids):
        return False
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.MEMBER:
        return contract.responsible_user_id == user.id or _involved(contract, person_ids)
    return False


def can_write_master_data(user: User) -> bool:
    """Persons, objects and providers: admins and members."""
    return user.role in (Role.ADMIN, Role.MEMBER)
