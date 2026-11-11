"""Meters, readings and consumption (SPEC.md, Stufe 2 "Verbrauch").

Meters are household objects of kind "meter". The energy contract linked to a
meter (contract ↔ object) supplies tariff and billing period for the forecast.
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.contracts import Context
from app.api.deps import CurrentUser, DbSession
from app.domain import consumption as cons
from app.models import Contract, ContractObject, HouseholdObject, MeterReading, Role, User
from app.models.contracts import ContractStatus, MeterMedium, ObjectKind, PriceKind
from app.services import contracts as svc
from app.services.access import can_view

router = APIRouter(prefix="/api", tags=["consumption"])

# Gas meters count m³, gas is billed in kWh (m³ × calorific value × state number).
GAS_KWH_PER_M3 = Decimal("10.5")

UNITS = {
    MeterMedium.ELECTRICITY: "kWh",
    MeterMedium.GAS: "m³",
    MeterMedium.WATER: "m³",
    MeterMedium.HEAT: "kWh",
}


class ReadingIn(BaseModel):
    read_on: date
    value: Decimal = Field(max_digits=14, decimal_places=3)
    new_meter: bool = False
    source: str | None = Field(default=None, max_length=50)


class ReadingOut(BaseModel):
    id: uuid.UUID
    read_on: date
    value: Decimal
    new_meter: bool
    source: str | None


class YearOut(BaseModel):
    year: int
    consumption: Decimal
    complete: bool


class ForecastOut(BaseModel):
    contract_id: uuid.UUID
    contract_title: str
    period_start: date
    period_end: date
    consumption_so_far: Decimal | None
    days_measured: int
    projected_consumption: Decimal | None
    unit_price: Decimal | None
    base_price_month: Decimal | None
    installment_month: Decimal | None
    projected_cost: Decimal | None
    paid: Decimal | None
    balance: Decimal | None
    reliable: bool
    missing: list[str]
    notes: list[str] = []


class MeterOut(BaseModel):
    id: uuid.UUID
    label: str
    identifier: str | None
    medium: MeterMedium | None
    unit: str
    readings: list[ReadingOut]
    years: list[YearOut]
    change_percent: float | None  # last complete year against the one before
    forecast: ForecastOut | None


def _meter(db: DbSession, user: User, object_id: uuid.UUID) -> HouseholdObject:
    meter = db.get(HouseholdObject, object_id)
    if meter is None or meter.household_id != user.household_id or meter.kind != ObjectKind.METER:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Zähler nicht gefunden")
    return meter


def _readings(db: DbSession, meter_id: uuid.UUID) -> list[MeterReading]:
    return list(
        db.scalars(
            select(MeterReading)
            .where(MeterReading.object_id == meter_id)
            .order_by(MeterReading.read_on, MeterReading.new_meter)
        )
    )


def _domain(rows: list[MeterReading]) -> list[cons.Reading]:
    return [cons.Reading(r.read_on, r.value, r.new_meter) for r in rows]


def _monthly(contract: Contract, kind: PriceKind, today: date) -> Decimal | None:
    for price in svc.current_prices(contract.prices, today):
        if price.kind == kind:
            if kind == PriceKind.UNIT_PRICE:
                return price.amount
            return price.amount / price.interval_months
    return None


def _custom_money(contract: Contract, key: str) -> Decimal | None:
    value = (contract.custom_fields or {}).get(key)
    return Decimal(str(value)) if value not in (None, "") else None


def tariff_of(contract: Contract, today: date) -> cons.Tariff:
    """Prices from the price history, else from the energy type's fields."""
    return cons.Tariff(
        unit_price=_monthly(contract, PriceKind.UNIT_PRICE, today)
        or _custom_money(contract, "unit_price"),
        base_price_month=_monthly(contract, PriceKind.BASE_PRICE, today)
        or _custom_money(contract, "base_price"),
        installment_month=_monthly(contract, PriceKind.INSTALLMENT, today)
        or _custom_money(contract, "installment"),
    )


def _contract_for(db: DbSession, user: User, ctx: Context, meter: HouseholdObject):
    contracts = db.scalars(
        select(Contract)
        .join(ContractObject, ContractObject.contract_id == Contract.id)
        .where(
            ContractObject.object_id == meter.id,
            Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.CANCELLED]),
        )
    ).all()
    visible = [c for c in contracts if can_view(user, c, ctx.person_ids)]
    return max(visible, key=lambda c: c.start_date or date.min, default=None)


def result_ok(readings: list[cons.Reading]) -> bool:
    return len(readings) >= 2


def _forecast(db, user, ctx, meter, readings) -> ForecastOut | None:
    contract = _contract_for(db, user, ctx, meter)
    if contract is None:
        return None
    start, end = cons.billing_period(contract.start_date, ctx.today)
    tariff = tariff_of(contract, ctx.today)
    notes = []
    if meter.medium == MeterMedium.GAS and tariff.unit_price is not None:
        # Price per kWh applied to m³: convert the price instead of the readings.
        tariff = cons.Tariff(
            tariff.unit_price * GAS_KWH_PER_M3, tariff.base_price_month, tariff.installment_month
        )
        notes.append(
            "Gas: Umrechnung mit 10,5 kWh je m³ angenommen; "
            "der genaue Wert steht auf der Gasrechnung."
        )
    if not result_ok(readings):
        notes.append("Für eine Hochrechnung braucht es mindestens zwei Zählerstände.")
    result = cons.forecast(readings, start, end, tariff, ctx.today)
    missing = []
    if tariff.unit_price is None:
        missing.append("Arbeitspreis")
    if tariff.installment_month is None:
        missing.append("Abschlag")
    if contract.start_date is None:
        missing.append("Vertragsbeginn (Abrechnungsjahr = Kalenderjahr angenommen)")
    return ForecastOut(
        contract_id=contract.id,
        contract_title=contract.title,
        period_start=result.period_start,
        period_end=result.period_end,
        consumption_so_far=result.consumption_so_far,
        days_measured=result.days_measured,
        projected_consumption=result.projected_consumption,
        unit_price=tariff.unit_price,
        base_price_month=tariff.base_price_month.quantize(Decimal("0.01"))
        if tariff.base_price_month is not None
        else None,
        installment_month=tariff.installment_month.quantize(Decimal("0.01"))
        if tariff.installment_month is not None
        else None,
        projected_cost=result.projected_cost,
        paid=result.paid,
        balance=result.balance,
        reliable=result.reliable,
        missing=missing,
        notes=notes,
    )


def _meter_out(db, user, ctx, meter: HouseholdObject) -> MeterOut:
    rows = _readings(db, meter.id)
    readings = _domain(rows)
    years = cons.yearly(readings, ctx.today)
    complete = [y for y in years if y.complete]
    change = None
    if len(complete) >= 2 and complete[-2].consumption:
        change = round(
            float((complete[-1].consumption - complete[-2].consumption) / complete[-2].consumption)
            * 100,
            1,
        )
    return MeterOut(
        id=meter.id,
        label=meter.label,
        identifier=meter.identifier,
        medium=meter.medium,
        unit=UNITS.get(meter.medium, "kWh"),
        readings=[
            ReadingOut(
                id=r.id, read_on=r.read_on, value=r.value, new_meter=r.new_meter, source=r.source
            )
            for r in reversed(rows)
        ],
        years=[YearOut(year=y.year, consumption=y.consumption, complete=y.complete) for y in years],
        change_percent=change,
        forecast=_forecast(db, user, ctx, meter, readings),
    )


@router.get("/meters", response_model=list[MeterOut])
def list_meters(user: CurrentUser, db: DbSession):
    ctx = Context(db, user)
    meters = db.scalars(
        select(HouseholdObject)
        .where(
            HouseholdObject.household_id == user.household_id,
            HouseholdObject.kind == ObjectKind.METER,
        )
        .order_by(HouseholdObject.label)
    )
    return [_meter_out(db, user, ctx, m) for m in meters]


@router.post("/meters/{object_id}/readings", response_model=MeterOut, status_code=201)
def add_reading(object_id: uuid.UUID, data: ReadingIn, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    ctx = Context(db, user)
    meter = _meter(db, user, object_id)
    existing = _domain(_readings(db, meter.id))
    problem = cons.check_reading(
        existing, cons.Reading(data.read_on, data.value, data.new_meter), ctx.today
    )
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    db.add(
        MeterReading(
            household_id=user.household_id,
            object_id=meter.id,
            read_on=data.read_on,
            value=data.value,
            unit=UNITS.get(meter.medium, "kWh"),
            source=data.source or "manuell",
            new_meter=data.new_meter,
        )
    )
    db.commit()
    return _meter_out(db, user, ctx, meter)


@router.delete("/readings/{reading_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reading(reading_id: uuid.UUID, user: CurrentUser, db: DbSession):
    if user.role == Role.RESTRICTED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine Berechtigung")
    reading = db.get(MeterReading, reading_id)
    if reading is None or reading.household_id != user.household_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Zählerstand nicht gefunden")
    db.delete(reading)
    db.commit()
