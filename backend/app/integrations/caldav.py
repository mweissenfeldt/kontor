"""Radicale (CalDAV): one reminder task (VTODO) per deadline.

The task becomes due 30 days before the deadline and, if it is still open then,
moves to 7 days before and finally to the deadline itself (SPEC.md: reminders
30 and 7 days before the last cancellation day). Completing the task in Super
Productivity marks the deadline as done in Kontor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx

# Cloudflare rejects some default client user agents.
USER_AGENT = "Kontor/1.0 (+https://kontor.marcoweissenfeldt.de)"


@dataclass(frozen=True)
class Reminder:
    uid: str
    summary: str
    description: str
    deadline: date
    completed: bool = False


def reminder_due(deadline: date, today: date, first_days: int = 30, second_days: int = 7) -> date:
    """Due date of the reminder task: first stage, then second stage, then the day itself."""
    first = deadline - timedelta(days=first_days)
    second = deadline - timedelta(days=second_days)
    if today <= first:
        return first
    if today <= second:
        return second
    return deadline


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Fold content lines longer than 75 octets (RFC 5545, 3.1)."""
    raw = line.encode()
    if len(raw) <= 75:
        return line
    parts, chunk = [], b""
    for ch in line:
        encoded = ch.encode()
        if len(chunk) + len(encoded) > (75 if not parts else 74):
            parts.append(chunk.decode())
            chunk = b""
        chunk += encoded
    parts.append(chunk.decode())
    return "\r\n ".join(parts)


def to_ics(reminder: Reminder, due: date, now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Kontor//Vertragsmanager//DE",
        "BEGIN:VTODO",
        f"UID:{reminder.uid}",
        f"DTSTAMP:{stamp}",
        f"SUMMARY:{_escape(reminder.summary)}",
        f"DESCRIPTION:{_escape(reminder.description)}",
        f"DUE;VALUE=DATE:{due:%Y%m%d}",
        "STATUS:COMPLETED" if reminder.completed else "STATUS:NEEDS-ACTION",
    ]
    if reminder.completed:
        lines.append(f"COMPLETED:{stamp}")
    lines += ["END:VTODO", "END:VCALENDAR"]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def is_completed(ics: str) -> bool:
    return any(line.strip().upper() == "STATUS:COMPLETED" for line in ics.splitlines())


class CalDavError(RuntimeError):
    pass


class CalDavClient:
    def __init__(
        self,
        base_url: str,
        user: str,
        password: str,
        collection: str,
        transport: httpx.BaseTransport | None = None,
    ):
        self._collection_url = f"{base_url.rstrip('/')}/{user}/{collection}/"
        self._http = httpx.Client(
            auth=(user, password),
            headers={"User-Agent": USER_AGENT},
            timeout=15,
            transport=transport,
        )

    def _url(self, uid: str) -> str:
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in uid)
        return f"{self._collection_url}{safe}.ics"

    def get(self, uid: str) -> str | None:
        res = self._http.get(self._url(uid))
        if res.status_code == 404:
            return None
        if res.is_error:
            raise CalDavError(f"Radicale GET {res.status_code}")
        return res.text

    def put(self, uid: str, ics: str) -> None:
        res = self._http.put(
            self._url(uid),
            content=ics.encode(),
            headers={"Content-Type": "text/calendar; charset=utf-8"},
        )
        if res.is_error:
            raise CalDavError(f"Radicale PUT {res.status_code}")

    def delete(self, uid: str) -> None:
        res = self._http.delete(self._url(uid))
        if res.is_error and res.status_code != 404:
            raise CalDavError(f"Radicale DELETE {res.status_code}")
