# Kontor

Selbst gehosteter Vertragsmanager für einen Privathaushalt. Fachliche Grundlage ist
[SPEC.md](SPEC.md): vor Abweichungen von der SPEC nachfragen.

## Architektur

```
frontend/  React 19 + Vite + TypeScript + Tailwind 4, TanStack Query
backend/   Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17
  app/domain/        reine Fachlogik ohne DB (z. B. deadlines.py = Fristen-Engine)
  app/models/        SQLAlchemy-Modelle (auth.py, contracts.py)
  app/api/           FastAPI-Router, deps.py = Sitzung, Rollen
  app/services/      Querschnitt (security.py: Passwort, TOTP, Tokens)
  app/integrations/  Paperless, Radicale, Modell-Adapter (ab Phase 4)
  app/mcp_server.py  MCP-Server für Claude unter /api/mcp (nur lesend, Gerätetoken)
  alembic/versions/  Migrationen
docker-compose.yml   Produktion auf Coolify (backend, web); DB ist eine eigene
                     Coolify-PostgreSQL-Ressource (ADR-001)
compose.dev.yml      lokale Datenbank auf Port 5433
```

Im Browser läuft alles über einen Origin: `web` (nginx) liefert das Frontend aus und
leitet `/api/` an `backend:8000` weiter. Lokal übernimmt das der Vite-Proxy.

## Befehle

```bash
docker compose -f compose.dev.yml up -d            # lokale DB
cd backend && uv run alembic upgrade head          # Migrationen anwenden
cd backend && uv run uvicorn app.main:app --reload --port 8010 # API auf :8010
cd frontend && npm run dev                         # Oberfläche auf :5180
cd backend && uv run pytest -q                     # Tests (legen DB kontor_test an)
cd backend && uv run ruff check . && uv run ruff format .
cd backend && uv run alembic revision --autogenerate -m "..."  # neue Migration
cd backend && uv run python -m app.cli create-admin --email … --name … --household …
cd frontend && npm run build                       # Typecheck + Build
```

## Konventionen

- Code, Bezeichner und Kommentare auf Englisch; Oberflächentexte und API-Fehlermeldungen
  auf Deutsch.
- Keine Funktion in `app/domain/` ohne Test. Neue Fachregeln testgetrieben.
- Fristen: Laufzeitende = letzter Tag der Laufzeit (inklusive), Berechnung nach
  BGB §§ 187, 188; Details im Modulkopf von `app/domain/deadlines.py`.
- Enums werden als Strings gespeichert (`str_enum`), neue Werte brauchen keine Migration.
- Alle fachlichen Tabellen hängen am Haushalt (`HouseholdMixin`); Abfragen immer nach
  `household_id` filtern.
- Typspezifische Vertragsfelder liegen in `contract.custom_fields` (JSONB), definiert in
  `contract_type.field_definitions`.
- Nach jeder Modelländerung: Migration erzeugen, `alembic check` muss sauber sein, und
  Tabellen-/Feldbeschreibung in `app/docs_export.py` ergänzen (Test erzwingt das).
- Nutzerhilfe: Neue oder geänderte Seiten/Funktionen im selben Commit in
  `frontend/src/help/content.ts` beschreiben (Thema, `topicFor`); Du-Form, für
  Haushaltsmitglieder ohne Technikwissen.

## Anmeldung

Passwort → Sitzung `pending_2fa` (Faktor vorhanden) oder `enroll_2fa` (noch keiner) →
Passkey, TOTP oder Wiederherstellungscode → Token wird erneuert, Sitzung `active`
(30 Tage). Nur `active` kommt an fachliche Endpunkte (`CurrentUser`, `AdminUser`).
Fehlversuche werden pro E-Mail gezählt (5 in 15 Minuten → Sperre).
Cookies: httpOnly, SameSite=Lax, `secure` bei https-Origin. Die API nimmt nur JSON an.

## Betrieb

- Coolify auf dem Hetzner-VPS, Build Pack „Docker Compose“.
- Domain: kontor.marcoweissenfeldt.de, zusätzlich hinter Cloudflare Access.
- Änderungen am VPS nur nach Absprache mit Marco.
- Doku in Docmost, Space „Kontor“ (docmost.example.org), gegliedert nach arc42. Nach jeder Phase
  Phasen-Log und betroffene Kapitel aktualisieren; Anhang A/B mit
  `uv run python -m app.docs_export datamodel|api` neu erzeugen.
- Deploy bewusst manuell (Entscheidung Marco, 14.11.2026): nach Push und grüner CI per
  Coolify-API über SSH deployen (siehe Docmost, Anhang C); braucht den entsperrten
  1Password-Agent. Kein Auto-Deploy, kein SSH-Zugang für GitHub, kein Poller auf dem VPS.
