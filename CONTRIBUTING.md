# Mitmachen

Schön, dass du helfen möchtest! Kontor ist für einen einzelnen Haushalt entstanden und wird nebenbei gepflegt. Antworten können deshalb ein paar Tage dauern, und nicht jede Idee passt zum Ziel der App (siehe [SPEC.md](SPEC.md)).

Bitte halte dich an den [Verhaltenskodex](CODE_OF_CONDUCT.md).

## Bitte keine echten Daten

Lade in Issues, Pull Requests und Tests **niemals echte Verträge, Kontoauszüge, Kundennummern, IBANs oder Namen** hoch, auch nicht geschwärzt. Für Beispiele gibt es den erfundenen Demo-Haushalt in [`tools/demo/seed_demo.py`](tools/demo/seed_demo.py). In Tests gelten:

- Personen: erfundene Vornamen und `@example.org`-Adressen
- Anbieter: erfundene Namen und Domains auf `.example`
- IBANs, Gläubiger-IDs und Kennzeichen: offensichtliche Musterwerte (z. B. `DE89 3704 0044 0532 0130 00`, `HH-AB 123`)

## Fehler melden und Ideen einbringen

Öffne ein [Issue](../../issues) und beschreibe:

- was du gemacht hast und was passiert ist
- was du erwartet hättest
- bei Fristen: Beginn, Mindestlaufzeit, Verlängerung und Kündigungsfrist des (erfundenen) Beispiels

Besonders hilfreich sind Hinweise auf **falsch berechnete Fristen**. Die Regeln stehen im Kopf von [`backend/app/domain/deadlines.py`](backend/app/domain/deadlines.py) und folgen BGB §§ 187, 188. Ein Hinweis ist keine Rechtsberatung, aber ein Testfall mit Begründung hilft sehr.

Sicherheitslücken bitte **nicht** als öffentliches Issue melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.

## Code beitragen

1. Repository forken und einen Branch anlegen.
2. Lokal starten, wie im [README](README.md#selbst-ausprobieren) beschrieben.
3. Tests und Prüfungen laufen lassen:
   ```bash
   cd backend && uv run pytest -q && uv run ruff check . && uv run ruff format --check .
   cd frontend && npm run build
   ```
4. Pull Request mit einer kurzen Beschreibung öffnen: was, warum, wie getestet.

Ein paar Grundsätze aus [CLAUDE.md](CLAUDE.md):

- **Code, Bezeichner und Kommentare auf Englisch**, Oberflächentexte und API-Fehlermeldungen auf Deutsch.
- **Fachlogik in `backend/app/domain/` nur mit Test**, neue Fachregeln testgetrieben.
- **Nach jeder Modelländerung** eine Alembic-Migration erzeugen; `alembic check` muss sauber sein, und `app/docs_export.py` braucht die Beschreibung der neuen Felder.
- **Abfragen immer nach Haushalt filtern** (`household_id`).
- **Neue oder geänderte Seiten** in der eingebauten Hilfe (`frontend/src/help/content.ts`) beschreiben, in der Du-Form und ohne Fachjargon.
- Ändert sich das Aussehen deutlich, lassen sich Screenshots und Video mit `tools/demo/record.js` neu aufnehmen (siehe README).

## KI-Unterstützung

Kontor wurde mit dem KI-Modell Claude entwickelt (siehe README). Beiträge mit KI-Hilfe sind willkommen. Schreib im Pull Request kurz dazu, dass und wofür du KI genutzt hast, und prüfe das Ergebnis selbst, bevor du es einreichst.

## Lizenz

Mit einem Beitrag erklärst du dich einverstanden, dass er unter der Lizenz des Projekts steht: [Apache License 2.0](LICENSE). Der Urhebervermerk in [NOTICE](NOTICE) bleibt erhalten.
