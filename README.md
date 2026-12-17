# Kontor

**Alle Verträge eines Haushalts an einem Ort: mit Kosten, Kündigungsfristen und dem nächsten nötigen Schritt.**
Kontor ist eine selbst gehostete Web-App für Privathaushalte. Sie rechnet für jeden Vertrag aus, bis wann man spätestens kündigen muss, erinnert rechtzeitig daran und zeigt, was der Haushalt im Monat und im Jahr wirklich für Versicherungen, Energie, Abos und Finanzierungen ausgibt.

![Kontor im Überblick: Anmeldung, Übersicht, Vertrag, Termine, Kosten (Demo mit erfundenen Daten)](docs/kontor-feature.gif)

▶ [Feature-Video ansehen (ca. 1 Min., ohne Ton, MP4)](docs/kontor-feature-video.mp4?raw=true) · Alle Bilder und das Video zeigen einen **erfundenen Demo-Haushalt**, keine echten Verträge.

## Warum es die App gibt

Verträge verlängern sich still, Beiträge steigen nebenbei, und die Kündigungsfrist fällt einem erst auf, wenn sie vorbei ist. Die Unterlagen liegen verteilt in Ordnern, Mails und Kundenportalen, und im Haushalt weiß nicht jeder, was schon entschieden ist.

Kontor ist die Steuerzentrale dafür. Jede Frist ist nachvollziehbar berechnet (BGB §§ 187, 188, mit Verlängerungslogik und den Regeln für Verbraucherverträge seit 2022), und neben jedem Datum steht die Regel, aus der es kommt. Die App ist bewusst flach gehalten: eine Tabelle statt verschachtelter Menüs, eine Vertragsseite statt zehn aufklappbarer Abschnitte. Sie ist für einen echten Familienhaushalt entstanden und läuft dort im Alltag.

## Einblicke

| | |
|---|---|
| ![Übersicht mit Fristen, Kosten und Sparpotenzial](docs/screenshots/02-uebersicht.png) | ![Vertragsliste mit Filtern und Ampel](docs/screenshots/03-vertraege.png) |
| **Übersicht:** was jetzt ansteht, Zeitleiste der nächsten zwölf Monate | **Verträge:** filtern, gruppieren, Ansichten speichern |
| ![Vertragsseite mit Frist und nächstem Schritt](docs/screenshots/04-vertrag.png) | ![Termine nach Monat](docs/screenshots/05-termine.png) |
| **Vertrag:** Frist mit Begründung, nächster Schritt, Entscheidung | **Termine:** Kündigungstage und Wiedervorlagen nach Monat |
| ![Kosten und Zahlungsplan](docs/screenshots/06-kosten.png) | ![Verbrauch und Hochrechnung](docs/screenshots/07-verbrauch.png) |
| **Kosten:** Zahlungen der nächsten zwölf Monate, nach Bereich und Person | **Verbrauch:** Zählerstände, Jahresvergleich, Nachzahlung oder Guthaben |
| ![Steuer-Übersicht je Jahr](docs/screenshots/08-steuern.png) | ![Eingebaute Hilfe](docs/screenshots/09-hilfe.png) |
| **Steuern:** steuerlich relevante Zahlungen je Jahr und Anlage | **Hilfe:** Einführung und Begriffe in einfacher Sprache |

## Funktionen

- **Übersicht** mit Ampel: „Jetzt handeln“ (Kündigungstag in weniger als 30 Tagen), „Demnächst“ (weniger als 90 Tage), „Pflege“ (fehlende Angaben), dazu Kennzahlen und eine Zeitleiste der nächsten zwölf Monate
- **Fristen-Engine:** letzter Kündigungstag aus Beginn, Mindestlaufzeit, Verlängerung und Kündigungsfrist (zum Laufzeitende, Monats- oder Quartalsende, jederzeit), inklusive bereits gekündigter, vorausbezahlter und nicht kündbarer Verträge. Eigene Tests decken Randfälle wie Monatsenden und Schaltjahre ab.
- **Vertragsseite** mit Kopfzeile (Beitrag, nächste Zahlung, Kündigen bis), nächstem Schritt, Preisverlauf, Terminen, Verlauf und Dokumenten
- **Entscheidungen festhalten:** Behalten, Kündigen oder Später entscheiden, mit Begründung und Wiedervorlage für den ganzen Haushalt
- **Kündigungsschreiben** als PDF aus einer Vorlage, danach Status „gekündigt, Bestätigung offen“ mit Erinnerung
- **Vertragsarten mit eigenen Feldern** (z. B. SF-Klasse, Zählernummer, Versicherungssumme), Standardfristen je Art, frei definierbare Bereiche
- **Kosten:** Zahlungsplan der nächsten zwölf Monate inklusive jährlicher Zahlungen, Kosten nach Bereich, Person, Zahlungsweg und größten Posten
- **Sparhinweise:** Preiserhöhung, Preis über Vergleichswert, Doppelversicherung, ungenutzte Abos, mit geschätzter Ersparnis pro Jahr
- **Verbrauch:** Zählerstände für Strom, Gas, Wasser und Wärme, Jahresverbrauch über Anbieterwechsel hinweg, Hochrechnung von Nachzahlung oder Guthaben
- **Steuern:** steuerlich relevante Verträge je Jahr nach Anlage und Person, mit CSV-Export und Druckansicht
- **Kontoabgleich** per CSV-Import aus dem Online-Banking: Abbuchungen werden Verträgen zugeordnet (Mandatsreferenz, IBAN, Gläubiger-ID, Name), fehlende Fälligkeiten und Preise werden vorgeschlagen. Umsätze ohne Vertragsbezug werden verworfen.
- **Scannen mit dem Handy:** Vertrag Seite für Seite fotografieren; Kontor erkennt das Blatt (OpenCV), schneidet es zu, entzerrt die Perspektive und gleicht Schatten aus. Ist die Erkennung unsicher, ziehst du vier Eckpunkte. Daraus wird eine PDF für Paperless
- **Aus Dokument anlegen:** PDF hochladen oder scannen, Paperless-ngx erkennt den Text, ein Sprachmodell schlägt die Felder mit Fundstelle und Konfidenz vor, du bestätigst jedes Feld
- **Tarifvergleich auf Knopfdruck** über einen Recherche-Agenten, der nur Vertragsart, Postleitzahl, Verbrauch und aktuellen Preis bekommt
- **Notfall-Übersicht** als PDF für den Notfallordner und eine **Monatsmail** je Person (über n8n)
- **Haushalt mit Rollen:** Verwalter, Mitglied, Eingeschränkt (z. B. für erwachsene Kinder), private Verträge, Audit-Log und „Neu seit deinem letzten Blick“
- **Anmeldung mit Pflicht-Zweitfaktor:** Passkey, TOTP-App oder Wiederherstellungscode
- **MCP-Server für Claude** (nur lesend): Verträge suchen, Fristen und Kosten abfragen, z. B. „Was läuft im Januar aus?“. Zugriff mit eigenem Token je Gerät, ohne Bankdaten, mit denselben Sichtbarkeitsregeln wie in der App
- **Eingebaute Hilfe** auf jeder Seite, in der Du-Form und ohne Technikwissen
- **Wallos-Import** für alle, die ihre Abos bisher in [Wallos](https://github.com/ellite/Wallos) gepflegt haben

## Technik

```
backend/   Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17
  app/domain/        reine Fachlogik ohne Datenbank (Fristen, Kosten, Steuern, Abgleich …)
  app/models/        SQLAlchemy-Modelle
  app/api/           FastAPI-Router
  app/mcp_server.py  MCP-Server für Claude unter /api/mcp (nur lesend)
  app/integrations/  Paperless-ngx, Radicale (CalDAV), Sprachmodelle (Ollama, Claude), Hermes
  alembic/versions/  Migrationen
frontend/  React 19, Vite, TypeScript, Tailwind CSS 4, TanStack Query
ops/       n8n-Workflows (Fälligkeiten, Monatsmail) und Metabase-Dashboard
tools/demo/          Demo-Haushalt, Screenshots und Video (Playwright)
docker-compose.yml   Produktion (Backend und Web-Frontend mit nginx)
compose.dev.yml      lokale Datenbank
```

Im Browser läuft alles über einen Origin: nginx liefert das Frontend aus und leitet `/api/` an das Backend weiter. Fachliche Grundlage ist die [Spezifikation](SPEC.md), die Konventionen für die Entwicklung stehen in [CLAUDE.md](CLAUDE.md). Die CI prüft bei jedem Push Linting, Formatierung, Migrationen und rund 370 Backend-Tests sowie den Typecheck und Build des Frontends.

**Anbindungen, alle optional:** Kontor funktioniert allein. Wer [Paperless-ngx](https://docs.paperless-ngx.com/) (Dokumentenarchiv), [Radicale](https://radicale.org/) (Erinnerungen als CalDAV-Aufgaben), [n8n](https://n8n.io/) (Benachrichtigungen), [Metabase](https://www.metabase.com/) (Auswertungen) oder ein Sprachmodell betreibt, schaltet die jeweilige Anbindung über Umgebungsvariablen ein (siehe `backend/app/config.py`). Fällt ein Dienst aus, läuft die App weiter; Abgleiche landen in einer Warteschlange.

## Selbst ausprobieren

Voraussetzungen: Docker, [uv](https://docs.astral.sh/uv/), Node.js ≥ 22.

```bash
docker compose -f compose.dev.yml up -d          # PostgreSQL auf Port 5433
cd backend
printf 'KONTOR_DATABASE_URL=postgresql+psycopg://kontor:kontor@localhost:5433/kontor\n' > .env
uv sync && uv run alembic upgrade head
uv run python ../tools/demo/seed_demo.py         # erfundener Demo-Haushalt
uv run uvicorn app.main:app --reload --port 8010
```

In einem zweiten Terminal:

```bash
cd frontend && npm ci && npm run dev             # http://localhost:5180
```

Anmelden mit `demo@example.org` und `demo-passwort-kontor`. Den Code für den Zweitfaktor erzeugt jede Authenticator-App aus dem Geheimnis, das `seed_demo.py` ausgibt.

Einen leeren Haushalt statt der Demo legst du so an:
`uv run python -m app.cli create-admin --email du@example.org --name "Du" --household "Familie"`

Tests: `cd backend && uv run pytest -q` · Frontend-Typprüfung: `cd frontend && npm run build`

**Produktion:** `docker-compose.yml` ist auf [Coolify](https://coolify.io/) mit einer separaten PostgreSQL-Ressource zugeschnitten. Für einen eigenen Betrieb mindestens `KONTOR_DATABASE_URL`, `KONTOR_ORIGIN` und `KONTOR_RP_ID` (Domain für Passkeys) setzen und die externen Netzwerke an die eigene Umgebung anpassen. Kontor gehört hinter einen Reverse Proxy mit TLS.

### Screenshots und Video neu aufnehmen

```bash
cd tools/demo && npm i --no-save playwright && npx playwright install chromium   # einmalig
SHOTS=1 node record.js                           # Screenshots nach docs/screenshots/
node record.js && ./make-media.sh                # Video und GIF nach docs/
```

Vorher eine leere Datenbank mit dem Demo-Haushalt füllen und Backend und Frontend starten (siehe oben). Das Skript meldet sich selbst an und klickt sich durch die echte App.

## Datenschutz

- **Keine echten Daten im Repository.** Screenshots, Video und Tests verwenden ausschließlich erfundene Personen, Anbieter, Nummern und Beträge. Die Git-Historie wurde vor der Veröffentlichung mit [gitleaks](https://github.com/gitleaks/gitleaks) und manuell auf Zugangsdaten, Vertragsdokumente und persönliche Angaben geprüft.
- **Daten bleiben beim Haushalt.** Kontor speichert nur Vertragsdaten und Regeln in der eigenen Datenbank (dazu Scan-Fotos, bis der Vertrag bestätigt ist). Dokumente liegen in Paperless, Erinnerungen in Radicale. Es gibt kein Tracking und keine Telemetrie.
- **KI-Auslesen:** Standard ist ein lokales Modell über Ollama, damit Vertragstexte im eigenen Netz bleiben. Ist zusätzlich ein Claude-API-Schlüssel hinterlegt, springt Claude ein, wenn das lokale Modell scheitert; dann geht der Dokumenttext an Anthropic. Mit `KONTOR_EXTRACTION_MODE=ollama` bleibt es ausschließlich lokal.
- **Tarifvergleich:** Nach außen gehen nur Vertragsart, Postleitzahl, Verbrauch und aktueller Preis, nie Name, Vertragsnummer oder Kundenkonto.
- **Kontoabgleich:** Die CSV-Datei wird nur ausgewertet; Umsätze ohne Vertragsbezug werden nicht gespeichert.

## Hinweis zur Entstehung (KI-Transparenz)

Kontor ist **mit dem KI-Modell Claude von Anthropic entwickelt** worden. Programmcode, Tests, Migrationen, Hilfetexte, die Spezifikation in ihrer ausformulierten Form, dieses README, die Screenshots und das Feature-Video wurden von der KI erzeugt. Das Video ist eine automatisierte Bildschirmaufnahme der echten App (Playwright) mit einem erfundenen Demo-Haushalt.

**Mensch als Ideengeber, Product Owner und Reviewer:** Marco Weissenfeldt hat die Idee eingebracht, Anforderungen, Reihenfolge und fachliche Regeln festgelegt, alle Entscheidungen getroffen (sie sind mit Datum in der [SPEC](SPEC.md) dokumentiert) und jede Änderung geprüft, bevor sie in Betrieb ging.

Dieser Hinweis soll offenlegen, welche Inhalte KI-generiert sind, so wie es die Transparenzregeln für KI-Inhalte (z. B. Art. 50 der EU-KI-Verordnung) anstreben. Er ist eine freiwillige Kennzeichnung und keine rechtliche Bewertung. Kontor ersetzt keine Rechts- oder Steuerberatung; berechnete Fristen und Beträge bitte im Zweifel mit dem Vertrag abgleichen.

## Mitmachen

Fehler, Ideen und vor allem Hinweise auf falsch berechnete Fristen sind willkommen. Wie das geht, steht in [CONTRIBUTING.md](CONTRIBUTING.md). Es gilt der [Verhaltenskodex](CODE_OF_CONDUCT.md). Sicherheitslücken bitte vertraulich melden, siehe [SECURITY.md](SECURITY.md).

## Lizenz

[Apache License 2.0](LICENSE) · Copyright 2026 Marco Weissenfeldt.
Wer Kontor weitergibt oder darauf aufbaut, muss den Urhebervermerk in der Datei [NOTICE](NOTICE) beibehalten.
