"""Contract data model (SPEC.md, section "Datenmodell")."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.deadlines import NoticeBasis, NoticeUnit
from app.domain.tax import TaxCategory
from app.models.auth import str_enum
from app.models.base import Base, HouseholdMixin, IdMixin, TimestampMixin


class Area(StrEnum):
    """Keys of the areas every household starts with (see contract_area for names)."""

    ENERGY = "energy"  # Energie
    INSURANCE = "insurance"  # Absicherung
    HOUSING = "housing"  # Wohnen
    MOBILITY = "mobility"  # Mobilität
    COMMUNICATION = "communication"  # Kommunikation
    FINANCE = "finance"  # Finanzen
    LEISURE = "leisure"  # Freizeit
    HEALTH = "health"  # Gesundheit
    BUSINESS = "business"  # Business


class MeterMedium(StrEnum):
    ELECTRICITY = "electricity"  # Strom, kWh
    GAS = "gas"  # Gas, kWh (Abrechnung) oder m³
    WATER = "water"  # Wasser, m³
    HEAT = "heat"  # Wärme, kWh


class ObjectKind(StrEnum):
    PROPERTY = "property"
    VEHICLE = "vehicle"
    METER = "meter"
    DEVICE = "device"


class ContractStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    CANCELLED = "cancelled"  # gekündigt, läuft bis zum Kündigungstermin
    ENDED = "ended"


class PartyRole(StrEnum):
    HOLDER = "holder"  # Vertragsnehmer
    INSURED = "insured"  # versicherte Person
    AUTHORIZED = "authorized"  # Bevollmächtigter
    BENEFICIARY = "beneficiary"  # Begünstigter


class PriceKind(StrEnum):
    PREMIUM = "premium"  # Beitrag
    INSTALLMENT = "installment"  # Abschlag
    BASE_PRICE = "base_price"  # Grundpreis
    UNIT_PRICE = "unit_price"  # Arbeitspreis je Einheit


class DeadlineKind(StrEnum):
    CANCELLATION = "cancellation"
    SPECIAL_CANCELLATION = "special_cancellation"
    MAINTENANCE = "maintenance"
    INSPECTION = "inspection"
    EXPIRY = "expiry"
    PRICE_GUARANTEE_END = "price_guarantee_end"
    PREMIUM_ADJUSTMENT = "premium_adjustment"
    FOLLOW_UP = "follow_up"  # Wiedervorlage aus einer Entscheidung


class DeadlineStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    DISMISSED = "dismissed"


class DecisionKind(StrEnum):
    KEEP = "keep"
    CANCEL = "cancel"
    LATER = "later"


class DocumentRole(StrEnum):
    CONTRACT = "contract"
    POLICY = "policy"
    INVOICE = "invoice"
    PREMIUM_ADJUSTMENT = "premium_adjustment"
    CANCELLATION_CONFIRMATION = "cancellation_confirmation"
    CANCELLATION_LETTER = "cancellation_letter"


class ExtractionStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class BankMatchResult(StrEnum):
    MATCH = "match"
    DEVIATION = "deviation"
    NO_CONTRACT = "no_contract"


class Person(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "person"

    name: Mapped[str] = mapped_column(String(200))
    birth_date: Mapped[date | None] = mapped_column(Date)
    relationship_label: Mapped[str | None] = mapped_column(String(100))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL"), unique=True
    )


class HouseholdObject(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "household_object"

    kind: Mapped[ObjectKind] = mapped_column(str_enum(ObjectKind))
    label: Mapped[str] = mapped_column(String(200))
    identifier: Mapped[str | None] = mapped_column(String(100))  # Kennzeichen, Zählernummer
    # Meters only: what is measured (decides the unit and groups the consumption page).
    medium: Mapped[MeterMedium | None] = mapped_column(str_enum(MeterMedium))


class Provider(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "provider"

    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    cancellation_address: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(50))
    portal_url: Mapped[str | None] = mapped_column(String(500))
    iban: Mapped[str | None] = mapped_column(String(34))
    creditor_id: Mapped[str | None] = mapped_column(String(35))  # Gläubiger-ID


class ContractArea(IdMixin, TimestampMixin, HouseholdMixin, Base):
    """Area for reports (Kosten, Übersicht, Metabase); editable in Stammdaten."""

    __tablename__ = "contract_area"
    __table_args__ = (UniqueConstraint("household_id", "key"),)

    # Stable key stored in contract_type.area; the name may change freely.
    key: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)


class ContractType(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "contract_type"
    __table_args__ = (UniqueConstraint("household_id", "name"),)

    name: Mapped[str] = mapped_column(String(100))
    # Key of a contract_area of the same household.
    area: Mapped[str] = mapped_column(String(32))
    # [{"key": "sum_insured", "label": "Versicherungssumme", "type": "money"}, ...]
    field_definitions: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    # Default terms suggested when a contract of this type is created.
    default_terms: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Reference values for the optimization hint "price above benchmark".
    benchmark_monthly: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    benchmark_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))


class Contract(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "contract"

    title: Mapped[str] = mapped_column(String(200))
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("provider.id", ondelete="SET NULL"), index=True
    )
    contract_type_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract_type.id", ondelete="SET NULL"), index=True
    )
    contract_number: Mapped[str | None] = mapped_column(String(100))
    customer_number: Mapped[str | None] = mapped_column(String(100))
    holder_person_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("person.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[ContractStatus] = mapped_column(
        str_enum(ContractStatus), default=ContractStatus.ACTIVE
    )

    # Inputs of the deadline engine.
    start_date: Mapped[date | None] = mapped_column(Date)
    min_term_months: Mapped[int] = mapped_column(Integer, default=0)
    renewal_months: Mapped[int | None] = mapped_column(Integer)  # NULL = unbefristet
    notice_amount: Mapped[int | None] = mapped_column(Integer)
    notice_unit: Mapped[NoticeUnit | None] = mapped_column(str_enum(NoticeUnit))
    notice_basis: Mapped[NoticeBasis] = mapped_column(
        str_enum(NoticeBasis), default=NoticeBasis.TERM_END
    )
    cancelled_to: Mapped[date | None] = mapped_column(Date)
    # Cancellation letter sent / confirmation received ("gekündigt, Bestätigung offen").
    cancellation_sent_on: Mapped[date | None] = mapped_column(Date)
    cancellation_confirmed_on: Mapped[date | None] = mapped_column(Date)

    contract_date: Mapped[date | None] = mapped_column(Date)
    payment_frequency_months: Mapped[int | None] = mapped_column(Integer)
    # Any one due date; with the frequency it gives the payment schedule.
    payment_due_date: Mapped[date | None] = mapped_column(Date)
    tax_category: Mapped[TaxCategory | None] = mapped_column(str_enum(TaxCategory))
    tax_share_percent: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    payment_method: Mapped[str | None] = mapped_column(String(50))
    mandate_reference: Mapped[str | None] = mapped_column(String(35))
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    custom_fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Origin per field, e.g. {"start_date": "document_confirmed", "title": "manual"}.
    field_sources: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Optimization hints the user dismissed: {"price_increase": "2026-11-11", ...}.
    dismissed_hints: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )

    parties: Mapped[list["ContractParty"]] = relationship(cascade="all, delete-orphan")
    prices: Mapped[list["PricePeriod"]] = relationship(cascade="all, delete-orphan")
    deadlines: Mapped[list["Deadline"]] = relationship(cascade="all, delete-orphan")
    decisions: Mapped[list["Decision"]] = relationship(
        cascade="all, delete-orphan", order_by="Decision.created_at.desc()"
    )


class ContractParty(IdMixin, Base):
    __tablename__ = "contract_party"
    __table_args__ = (UniqueConstraint("contract_id", "person_id", "role"),)

    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"))
    role: Mapped[PartyRole] = mapped_column(str_enum(PartyRole))


class ContractObject(IdMixin, Base):
    __tablename__ = "contract_object"
    __table_args__ = (UniqueConstraint("contract_id", "object_id"),)

    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_object.id", ondelete="CASCADE")
    )


class PricePeriod(IdMixin, TimestampMixin, Base):
    __tablename__ = "price_period"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    valid_from: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    interval_months: Mapped[int] = mapped_column(Integer, default=1)
    kind: Mapped[PriceKind] = mapped_column(str_enum(PriceKind), default=PriceKind.PREMIUM)
    unit: Mapped[str | None] = mapped_column(String(20))  # kWh, m³ for unit prices
    last_checked_at: Mapped[date | None] = mapped_column(Date)


class SyncKind(StrEnum):
    CALDAV_DEADLINE = "caldav_deadline"  # create/update/close the Radicale task of a deadline
    CALDAV_DELETE = "caldav_delete"  # remove a Radicale task (ref = CalDAV UID)
    PAPERLESS_TASK = "paperless_task"  # wait for Paperless to consume an upload


class SyncJob(IdMixin, TimestampMixin, HouseholdMixin, Base):
    """Outbox for calls to neighbouring services, retried until they succeed."""

    __tablename__ = "sync_job"

    kind: Mapped[SyncKind] = mapped_column(str_enum(SyncKind))
    ref: Mapped[str] = mapped_column(String(255), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class Deadline(IdMixin, TimestampMixin, Base):
    __tablename__ = "deadline"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[DeadlineKind] = mapped_column(str_enum(DeadlineKind))
    due_date: Mapped[date] = mapped_column(Date, index=True)
    is_calculated: Mapped[bool] = mapped_column(Boolean, default=False)
    rule: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DeadlineStatus] = mapped_column(
        str_enum(DeadlineStatus), default=DeadlineStatus.OPEN
    )
    caldav_uid: Mapped[str | None] = mapped_column(String(255), unique=True)


class Decision(IdMixin, Base):
    __tablename__ = "decision"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    decision: Mapped[DecisionKind] = mapped_column(str_enum(DecisionKind))
    decided_on: Mapped[date] = mapped_column(Date)
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(Text)
    follow_up_on: Mapped[date | None] = mapped_column(Date)


class Document(IdMixin, TimestampMixin, HouseholdMixin, Base):
    __tablename__ = "document"

    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )  # empty while the document waits in the intake ("Aus Dokument anlegen")
    # Set once Paperless has consumed the upload; until then only the task id is known.
    paperless_id: Mapped[int | None] = mapped_column(Integer, index=True)
    paperless_task_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str | None] = mapped_column(String(300))
    role: Mapped[DocumentRole] = mapped_column(str_enum(DocumentRole))
    read_by_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )


class ScanBatch(IdMixin, TimestampMixin, HouseholdMixin, Base):
    """Photos of one paper document, scanned page by page (see app/api/scans.py).

    Open while `document_id` is empty. Finishing builds the PDF, hands it to
    Paperless and links the new document; the photos stay until the contract is
    confirmed (intake: contract created; contract: reading applied).
    """

    __tablename__ = "scan_batch"

    # Empty: the finished document goes to the intake ("Aus Dokument anlegen").
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[DocumentRole] = mapped_column(str_enum(DocumentRole))
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    pages: Mapped[list["ScanPage"]] = relationship(
        back_populates="batch",
        order_by="ScanPage.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ScanPage(IdMixin, TimestampMixin, HouseholdMixin, Base):
    """One photographed page: the original photo and the cropped result."""

    __tablename__ = "scan_page"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_batch.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str | None] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(50))
    # Images are loaded only when asked for (deferred), lists stay light.
    original: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    preview: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    result: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    # Corners of the sheet, normalised 0..1: [[x, y] x 4], TL, TR, BR, BL.
    detected_corners: Mapped[list] = mapped_column(JSONB)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    # Applied crop; empty = whole photo (detection unsure and not yet adjusted).
    corners: Mapped[list | None] = mapped_column(JSONB)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)
    enhanced: Mapped[bool] = mapped_column(Boolean, default=True)

    batch: Mapped[ScanBatch] = relationship(back_populates="pages")


class MeterReading(IdMixin, HouseholdMixin, Base):
    __tablename__ = "meter_reading"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_object.id", ondelete="CASCADE"), index=True
    )
    read_on: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(20))
    source: Mapped[str | None] = mapped_column(String(50))
    # First reading of a replaced meter: counting starts again from this value.
    new_meter: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Extraction(IdMixin, Base):
    __tablename__ = "extraction"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ExtractionStatus] = mapped_column(
        str_enum(ExtractionStatus), default=ExtractionStatus.RUNNING, server_default="done"
    )
    error: Mapped[str | None] = mapped_column(Text)
    started_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(50))
    raw_response: Mapped[str] = mapped_column(Text)
    # {"start_date": {"value": "...", "source_text": "...", "confidence": 0.93}, ...}
    suggested_fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    accepted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TariffSearch(IdMixin, HouseholdMixin, Base):
    """Tariff comparison via Hermes (web research); `query` is exactly what was sent."""

    __tablename__ = "tariff_search"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ExtractionStatus] = mapped_column(
        str_enum(ExtractionStatus), default=ExtractionStatus.RUNNING
    )
    query: Mapped[dict] = mapped_column(JSONB, default=dict)
    offers: Mapped[list] = mapped_column(JSONB, default=list)
    current_yearly: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    raw_response: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    started_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BankMatch(IdMixin, HouseholdMixin, Base):
    """Stage 4: bank transactions matched to contracts."""

    __tablename__ = "bank_match"

    booked_on: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    creditor_id: Mapped[str | None] = mapped_column(String(35))
    mandate_reference: Mapped[str | None] = mapped_column(String(35))
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract.id", ondelete="SET NULL"), index=True
    )
    result: Mapped[BankMatchResult] = mapped_column(str_enum(BankMatchResult))


class AuditLog(IdMixin, HouseholdMixin, Base):
    __tablename__ = "audit_log"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    field: Mapped[str | None] = mapped_column(String(100))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class CheckRuleRecord(IdMixin, TimestampMixin, HouseholdMixin, Base):
    """Adjustable check rule (logic per `kind` in app.domain.checks)."""

    __tablename__ = "check_rule"
    __table_args__ = (UniqueConstraint("household_id", "kind"),)

    kind: Mapped[str] = mapped_column(String(50))
    label: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class SavedView(IdMixin, TimestampMixin, Base):
    """Saved filter, grouping and column choice of the contract table, per user."""

    __tablename__ = "saved_view"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
