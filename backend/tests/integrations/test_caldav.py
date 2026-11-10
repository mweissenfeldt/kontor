from datetime import date, datetime

import httpx

from app.integrations.caldav import CalDavClient, Reminder, is_completed, reminder_due, to_ics

DEADLINE = date(2026, 12, 31)


def test_reminder_moves_from_first_to_second_stage_to_the_day():
    assert reminder_due(DEADLINE, date(2026, 11, 1)) == date(2026, 12, 1)
    assert reminder_due(DEADLINE, date(2026, 12, 1)) == date(2026, 12, 1)
    assert reminder_due(DEADLINE, date(2026, 12, 2)) == date(2026, 12, 24)
    assert reminder_due(DEADLINE, date(2026, 12, 25)) == DEADLINE


def test_ics_contains_task_fields_and_escapes_text():
    reminder = Reminder(
        uid="kontor-1@kontor",
        summary="Kündigen bis 31.12.2026: Strom, Gas",
        description="Regel; Link https://kontor.example/vertraege/1",
        deadline=DEADLINE,
    )
    ics = to_ics(reminder, date(2026, 12, 1), now=datetime(2026, 11, 10, 12, 0))
    assert "BEGIN:VTODO" in ics and "UID:kontor-1@kontor" in ics
    assert "DUE;VALUE=DATE:20261201" in ics
    assert "SUMMARY:Kündigen bis 31.12.2026: Strom\\, Gas" in ics
    assert "STATUS:NEEDS-ACTION" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    done = to_ics(Reminder(**{**reminder.__dict__, "completed": True}), DEADLINE)
    assert is_completed(done) and "COMPLETED:" in done


def test_client_puts_gets_and_deletes_with_auth_and_user_agent():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(404)
        return httpx.Response(201 if request.method == "PUT" else 204)

    client = CalDavClient(
        "https://cal.example", "marco", "pw", "abc-123", transport=httpx.MockTransport(handler)
    )
    assert client.get("kontor-1@kontor") is None
    client.put("kontor-1@kontor", "ICS")
    client.delete("kontor-1@kontor")
    put = seen[1]
    assert str(put.url) == "https://cal.example/marco/abc-123/kontor-1_kontor.ics"
    assert put.headers["authorization"].startswith("Basic ")
    assert put.headers["user-agent"].startswith("Kontor/")
