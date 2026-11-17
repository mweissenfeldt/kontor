"""Emergency overview: household notes and the PDF for the paper folder (8.23)."""

from datetime import date

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.config import get_settings
from app.domain import deadlines
from app.domain import emergency as em
from app.models import Contract, ContractType, Household, Person, Provider
from app.services import contracts as svc
from app.services.access import can_view, own_person_ids
from app.services.emergency_pdf import render

router = APIRouter(prefix="/api/emergency", tags=["emergency"])

_UNITS = {"days": ("Tag", "Tage"), "weeks": ("Woche", "Wochen"), "months": ("Monat", "Monate")}
_BASIS = {
    "term_end": "zum Laufzeitende",
    "month_end": "zum Monatsende",
    "quarter_end": "zum Quartalsende",
    "anytime": "",
}


def notice_text(contract: Contract) -> str | None:
    if contract.notice_amount is None or contract.notice_unit is None:
        return "jederzeit" if str(contract.notice_basis) == "anytime" else None
    one, many = _UNITS[str(contract.notice_unit)]
    unit = one if contract.notice_amount == 1 else many
    basis = _BASIS.get(str(contract.notice_basis), "")
    return f"{contract.notice_amount} {unit} {basis}".strip()


class NotesIn(BaseModel):
    notes: str


class NotesOut(BaseModel):
    notes: str


@router.get("/notes", response_model=NotesOut)
def get_notes(user: CurrentUser, db: DbSession):
    return NotesOut(notes=db.get(Household, user.household_id).emergency_notes or "")


@router.put("/notes", response_model=NotesOut)
def put_notes(data: NotesIn, user: AdminUser, db: DbSession):
    household = db.get(Household, user.household_id)
    household.emergency_notes = data.notes.strip() or None
    db.commit()
    return NotesOut(notes=household.emergency_notes or "")


def entries(db: DbSession, user, today: date) -> list[em.Entry]:
    hh = user.household_id
    person_ids = own_person_ids(db, user)
    providers = {p.id: p for p in db.scalars(select(Provider).where(Provider.household_id == hh))}
    persons = {p.id: p.name for p in db.scalars(select(Person).where(Person.household_id == hh))}
    types = {
        t.id: t.name
        for t in db.scalars(select(ContractType).where(ContractType.household_id == hh))
    }
    result = []
    for c in db.scalars(
        select(Contract).where(Contract.household_id == hh).options(selectinload(Contract.prices))
    ):
        if not em.included(c.status.value) or not can_view(user, c, person_ids):
            continue
        p = providers.get(c.provider_id)
        every = c.payment_frequency_months or 1
        deadline = deadlines.compute_deadline(svc.terms_of(c), today)
        result.append(
            em.Entry(
                title=c.title,
                holder=persons.get(c.holder_person_id),
                type_name=types.get(c.contract_type_id),
                provider=p.name if p else None,
                contract_number=c.contract_number,
                customer_number=c.customer_number,
                phone=p.phone if p else None,
                email=p.email if p else None,
                portal=p.portal_url if p else None,
                address=p.address if p else None,
                cancellation_address=p.cancellation_address if p else None,
                amount=svc.period_cost(c.prices, today, every),
                every_months=every,
                monthly=svc.monthly_cost(c.prices, today),
                payment_method=c.payment_method,
                mandate_reference=c.mandate_reference,
                status=c.status.value,
                last_cancellation_day=deadline.last_cancellation_day,
                not_cancellable=deadline.not_cancellable,
                cancelled_to=c.cancelled_to,
                notice=notice_text(c),
            )
        )
    return result


@router.get("/pdf")
def emergency_pdf(user: CurrentUser, db: DbSession):
    """The overview with the contracts the signed-in person may see."""
    today = date.today()
    settings = get_settings()
    household = db.get(Household, user.household_id)
    links = [("Kontor", settings.origin.rstrip("/"))]
    if settings.paperless_public_url:
        links.append(("Paperless", settings.paperless_public_url.rstrip("/")))
    pdf = render(
        household.name,
        user.name,
        today,
        household.emergency_notes,
        em.group(entries(db, user, today)),
        links,
    )
    filename = f"Notfall-Uebersicht-{today.isoformat()}.pdf"
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
