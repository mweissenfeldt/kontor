"""Outbox for neighbouring services (Radicale, Paperless).

Changes in Kontor only enqueue a job; a worker (and n8n via
/api/integrations/run) processes due jobs. Failed jobs are retried with
growing pauses and shown in the app, so a service outage never blocks Kontor
(SPEC.md, "Integrationen").
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.integrations.caldav import CalDavClient, Reminder, is_completed, reminder_due, to_ics
from app.integrations.paperless import PaperlessClient
from app.models import Contract, Deadline, Document, SyncJob
from app.models.contracts import DeadlineKind, DeadlineStatus, SyncKind

log = logging.getLogger("kontor.sync")

MAX_BACKOFF = timedelta(hours=6)

KIND_TEXT = {
    DeadlineKind.CANCELLATION: "Kündigen bis",
    DeadlineKind.SPECIAL_CANCELLATION: "Sonderkündigung bis",
    DeadlineKind.MAINTENANCE: "Wartung",
    DeadlineKind.INSPECTION: "Prüfung/TÜV",
    DeadlineKind.EXPIRY: "Ablauf",
    DeadlineKind.PRICE_GUARANTEE_END: "Ende Preisgarantie",
    DeadlineKind.PREMIUM_ADJUSTMENT: "Beitragsanpassung",
    DeadlineKind.FOLLOW_UP: "Wiedervorlage",
}


@dataclass
class Clients:
    caldav: CalDavClient | None
    paperless: PaperlessClient | None


def clients_from_settings(settings: Settings | None = None) -> Clients:
    s = settings or get_settings()
    return Clients(
        caldav=CalDavClient(s.caldav_url, s.caldav_user, s.caldav_password, s.caldav_collection)
        if s.caldav_enabled
        else None,
        paperless=PaperlessClient(s.paperless_url, s.paperless_token)
        if s.paperless_enabled
        else None,
    )


def _now() -> datetime:
    return datetime.now(UTC)


def enqueue(db: Session, household_id: uuid.UUID, kind: SyncKind, ref: str) -> None:
    """Add a job unless the same one is already waiting."""
    exists = db.scalar(
        select(SyncJob.id).where(
            SyncJob.kind == kind, SyncJob.ref == ref, SyncJob.done_at.is_(None)
        )
    )
    if exists is None:
        db.add(SyncJob(household_id=household_id, kind=kind, ref=ref, next_attempt_at=_now()))


def deadline_uid(deadline: Deadline) -> str:
    return deadline.caldav_uid or f"kontor-{deadline.id}@kontor"


def deadline_changed(db: Session, contract: Contract, deadline: Deadline) -> None:
    if get_settings().caldav_enabled:
        enqueue(db, contract.household_id, SyncKind.CALDAV_DEADLINE, str(deadline.id))


def deadline_removed(db: Session, household_id: uuid.UUID, deadline: Deadline) -> None:
    if deadline.caldav_uid and get_settings().caldav_enabled:
        enqueue(db, household_id, SyncKind.CALDAV_DELETE, deadline.caldav_uid)


# --- processing --------------------------------------------------------------------------


def _reminder(deadline: Deadline, contract: Contract, settings: Settings) -> Reminder:
    label = KIND_TEXT.get(deadline.kind, "Termin")
    description = [f"{label} {deadline.due_date:%d.%m.%Y} – {contract.title}"]
    if deadline.rule:
        description.append(deadline.rule)
    description.append(f"{settings.origin.rstrip('/')}/vertraege/{contract.id}")
    return Reminder(
        uid=deadline_uid(deadline),
        summary=f"{label} {deadline.due_date:%d.%m.%Y}: {contract.title}",
        description="\n".join(description),
        deadline=deadline.due_date,
        completed=deadline.status != DeadlineStatus.OPEN,
    )


def _sync_deadline(db: Session, job: SyncJob, clients: Clients, today: date) -> None:
    if clients.caldav is None:
        raise RuntimeError("Radicale ist nicht konfiguriert")
    deadline = db.get(Deadline, uuid.UUID(job.ref))
    if deadline is None:
        return  # removed in the meantime; a delete job takes care of the task
    contract = db.get(Contract, deadline.contract_id)
    settings = get_settings()
    uid = deadline_uid(deadline)
    if deadline.status == DeadlineStatus.OPEN:
        remote = clients.caldav.get(uid)
        if remote is not None and is_completed(remote):
            # Ticked off in Super Productivity: take it over in Kontor.
            deadline.status = DeadlineStatus.DONE
    reminder = _reminder(deadline, contract, settings)
    due = reminder_due(
        deadline.due_date, today, settings.reminder_days_first, settings.reminder_days_second
    )
    clients.caldav.put(uid, to_ics(reminder, due))
    deadline.caldav_uid = uid


def _sync_paperless_task(db: Session, job: SyncJob, clients: Clients) -> None:
    if clients.paperless is None:
        raise RuntimeError("Paperless ist nicht konfiguriert")
    document = db.get(Document, uuid.UUID(job.ref))
    if document is None or document.paperless_id is not None:
        return
    paperless_id = clients.paperless.task_document(document.paperless_task_id)
    if paperless_id is None:
        raise PendingError("Paperless verarbeitet das Dokument noch")
    document.paperless_id = paperless_id
    document.title = clients.paperless.document(paperless_id).title


class PendingError(RuntimeError):
    """Not a failure: try again later without counting as an error."""


def process(db: Session, clients: Clients, limit: int = 50, today: date | None = None) -> dict:
    """Run due jobs; returns counts for logging and the API."""
    today = today or date.today()
    jobs = db.scalars(
        select(SyncJob)
        .where(SyncJob.done_at.is_(None), SyncJob.next_attempt_at <= _now())
        .order_by(SyncJob.next_attempt_at)
        .limit(limit)
    ).all()
    done = failed = pending = 0
    for job in jobs:
        try:
            if job.kind == SyncKind.CALDAV_DEADLINE:
                _sync_deadline(db, job, clients, today)
            elif job.kind == SyncKind.CALDAV_DELETE:
                if clients.caldav is None:
                    raise RuntimeError("Radicale ist nicht konfiguriert")
                clients.caldav.delete(job.ref)
            elif job.kind == SyncKind.PAPERLESS_TASK:
                _sync_paperless_task(db, job, clients)
            job.done_at = _now()
            job.last_error = None
            done += 1
        except PendingError as exc:
            job.last_error = str(exc)
            job.next_attempt_at = _now() + timedelta(minutes=1)
            pending += 1
        except Exception as exc:  # noqa: BLE001 - any failure is retried later
            job.attempts += 1
            job.last_error = str(exc)[:500]
            job.next_attempt_at = _now() + min(timedelta(minutes=5) * 2**job.attempts, MAX_BACKOFF)
            failed += 1
            log.warning("sync job %s %s failed: %s", job.kind, job.ref, exc)
        db.commit()
    return {"done": done, "failed": failed, "pending": pending}


def refresh_reminders(db: Session) -> int:
    """Queue every open deadline once, so reminder stages advance and ticks are read back."""
    if not get_settings().caldav_enabled:
        return 0
    rows = db.execute(
        select(Deadline, Contract)
        .join(Contract, Deadline.contract_id == Contract.id)
        .where(Deadline.status == DeadlineStatus.OPEN)
    ).all()
    for deadline, contract in rows:
        enqueue(db, contract.household_id, SyncKind.CALDAV_DEADLINE, str(deadline.id))
    db.commit()
    return len(rows)
