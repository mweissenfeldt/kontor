# Kontor

Selbst gehosteter Vertragsmanager für einen Privathaushalt: alle Verträge auf einer Seite,
mit Kosten, Fristen und dem nächsten nötigen Schritt.

- **App:** https://kontor.marcoweissenfeldt.de
- **Dokumentation:** Docmost, Space „Kontor“ → „Entwicklerdokumentation (arc42)“
  (Architektur, Datenmodell, API, Betrieb)
- **Fachliche Anforderungen:** [SPEC.md](SPEC.md)
- **Konventionen und Befehle für die Entwicklung:** [CLAUDE.md](CLAUDE.md)
- **API-Referenz der laufenden App:** `/api/docs`

## Schnellstart (lokal)

Voraussetzungen: Docker, [uv](https://docs.astral.sh/uv/), Node.js ≥ 22.

```bash
docker compose -f compose.dev.yml up -d
cd backend
printf 'KONTOR_DATABASE_URL=postgresql+psycopg://kontor:kontor@localhost:5433/kontor\n' > .env
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-admin --email du@example.org --name "Du" --household "Test"
uv run uvicorn app.main:app --reload --port 8010
```

In einem zweiten Terminal:

```bash
cd frontend && npm ci && npm run dev   # http://localhost:5180
```

Tests: `cd backend && uv run pytest -q` · Frontend-Typprüfung: `cd frontend && npm run build`

## Aufbau

```
backend/    FastAPI, SQLAlchemy, Alembic (app/domain = Fachlogik ohne DB)
frontend/   React, Vite, TypeScript, Tailwind
docker-compose.yml   Produktion auf Coolify (backend + web)
compose.dev.yml      lokale Datenbank
```

Datenmodell- und API-Doku werden aus dem Code erzeugt:
`cd backend && uv run python -m app.docs_export datamodel` bzw. `… api`.
