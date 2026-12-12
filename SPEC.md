# Kontor – Spezifikation des Haushalts-Vertragsmanagers

Stand: 10.11.2026 · Marco Weissenfeldt

## Ziel und Leitprinzipien

Eine selbst gehostete Web-App zeigt alle Verträge des Haushalts auf einer Seite: gruppiert nach Vertragsnehmer und Vertragsart, mit Kosten, Fristen und dem nächsten nötigen Schritt. Der Funktionsumfang orientiert sich an Omnipacto (Demo gesichtet am 10.11.2026), die Bedienung bewusst flacher.

**Leitprinzipien**

- **Eine Ebene statt Akkordeons:** Vertragsliste als sortier- und filterbare Tabelle; Vertragsdetail als eine Seite mit festen Blöcken (Stammdaten, Laufzeit, Kosten, Dokumente, Termine) statt zehn aufklappbarer Abschnitte.
- **Jede Frist ist erklärbar:** Neben jedem berechneten Datum steht die Regel, aus der es kommt ("12 Monate Laufzeit, 3 Monate Frist").
- **Erfassen in einer Minute:** PDF hochladen, KI schlägt die Felder vor, du bestätigst.
- **Nichts doppelt ablegen:** Das Dokument liegt in Paperless, Termine in Radicale, Auswertungen in Metabase. Die App ist die Steuerzentrale, nicht das Archiv.
- **Eigenständig gebaut:** Omnipacto dient nur als Funktionsvorbild. Kein Code, keine Texte, kein Name oder Design übernehmen.

**Bewusst später, aber eingeplant:** Kontoabgleich mit Bankumsätzen, Kündigungsversand per Mail oder Brief und KI-gestützter Tarifvergleich kommen als Stufe 4, sobald Datenmodell und Fristen stabil laufen. Das Datenmodell sieht die nötigen Felder (Gläubiger-ID, Mandatsreferenz, IBAN des Anbieters) von Anfang an vor.

## Funktionsumfang

Der MVP deckt Erfassen, Fristen, Erinnerungen und Kostenübersicht ab; Verbräuche und Optimierung folgen in Stufe 2 und 3, Anbindungen nach außen in Stufe 4.

| Bereich | Funktion | Stufe |
| --- | --- | --- |
| Übersicht | Startseite mit drei Spalten: Jetzt handeln (Frist < 30 Tage), Demnächst (< 90 Tage), Pflege (Daten fehlen, Dokument fehlt, Preis lange nicht geprüft) | MVP |
| Übersicht | Kennzahlen: laufende Verträge, Kosten pro Monat und Jahr, Kosten nach Bereich | MVP |
| Verträge | Tabelle mit Filter nach Person, Vertragsart, Bereich, Status; Gruppierung nach Vertragsnehmer oder Art | MVP |
| Verträge | Detailseite mit allen Feldern, Dokumenten, Terminen, Verlauf | MVP |
| Erfassen | Manuell oder per PDF-Upload mit KI-Vorschlag und Bestätigung je Feld | MVP |
| Fristen | Automatische Berechnung des letzten Kündigungstags inkl. Verlängerungslogik; Ampel | MVP |
| Fristen | Weitere Termine je Vertrag: Sonderkündigungsrecht, Wartung, TÜV, Beitragsanpassung | MVP |
| Erinnerungen | Aufgaben in Radicale (CalDAV) und Benachrichtigung per E-Mail oder ntfy | MVP |
| Kosten | Datierter Preisverlauf je Vertrag; Preiserhöhungen werden markiert | MVP |
| Entscheidung | Pro Vertrag: Behalten, Kündigung planen, Später; mit Datum festgehalten | MVP |
| Benutzer | Haushalt mit mehreren Konten und Rollen, Pflicht-2FA | MVP |
| Personen & Objekte | Personen (Vertragsnehmer, versicherte Person), Objekte (Haus, Auto, Zähler) | MVP |
| Verbrauch | Zählerstände Strom, Gas, Wasser; Jahresverbrauch und Vergleich zum Vorjahr über Anbieterwechsel hinweg | Stufe 2 |
| Verbrauch | Hochrechnung Nachzahlung oder Guthaben aus Zählerstand, Tarif und Abschlag | Stufe 2 |
| Kündigung | Kündigungsschreiben als PDF aus Vorlage, Status "gekündigt, Bestätigung offen" | Stufe 2 |
| Optimierung | Hinweise: Preis über Vergleichswert, Doppelversicherung, ungenutzte Verträge, rechtlich auffällige Laufzeit (umgesetzt 11.11.2026 als Prüfregeln „Doppelversicherung“, „Nutzung nachfragen“, „Preiserhöhung“, „Preis über Vergleichswert“ mit Vergleichswerten je Vertragsart, Karte „Sparpotenzial“ mit Ersparnis pro Jahr, Ausblenden je Vertrag) | Stufe 3 |
| Steuer | Markierung steuerrelevanter Verträge, Jahresexport für die Steuererklärung (umgesetzt 11.11.2026: Kategorie und Anteil am Vertrag, Seite „Steuern“ je Jahr nach Anlage und Person, Beträge laut Konto oder berechnet, CSV und Druck) | Stufe 3 |
| Kontoabgleich | Bankumsätze per CSV-Import einlesen und Verträgen zuordnen (FinTS verworfen, 11.11.2026) | Stufe 4 |
| Kündigungsversand | Versand per Mail oder Brief-API nach Freigabe | Stufe 4 |
| Tarifvergleich | KI-Recherche von Alternativen mit Quellen | Stufe 4 |
| MCP-Server | Lesender Zugriff für Claude auf Verträge, Fristen, Kosten | Stufe 4 |

## Datenmodell

Kern ist die Tabelle `contract` mit festen Feldern für alles, was jeder Vertrag hat. Typspezifische Felder wie Versicherungssumme oder Zählernummer kommen aus einer Felddefinition je Vertragsart und liegen als JSONB am Vertrag. So bleiben neue Felder ohne Migration möglich.

| Entität | Wichtigste Felder |
| --- | --- |
| `household` | Name, Standardwährung, Absenderanschrift |
| `user` | E-Mail, Name, Rolle, Haushalt, 2FA-Faktoren (Passkey, TOTP), OIDC-Subject |
| `person` | Name, Geburtsdatum, Beziehung, verknüpftes Benutzerkonto (optional) |
| `object` | Typ (Immobilie, Fahrzeug, Zähler, Gerät), Bezeichnung, Kennung (Kennzeichen, Zählernummer) |
| `provider` | Name, Anschrift, Kündigungsadresse, E-Mail, Telefon, Kundenportal-URL, IBAN, Gläubiger-ID |
| `contract_type` | Name, Bereich (Energie, Absicherung, Wohnen, Mobilität, Kommunikation, Finanzen, Freizeit, Gesundheit), Felddefinitionen, Standard-Fristen |
| `contract` | Titel, Anbieter, Vertragsart, Vertragsnummer, Kundennummer, Vertragsnehmer, Status, Beginn, Mindestlaufzeit, Verlängerung, Kündigungsfrist, Fristart, Vertragsdatum, Zahlungsweise, Zahlungsweg, Mandatsreferenz, Zuständige Person, Notizen, `custom_fields` (JSONB), Datenherkunft je Feld |
| `contract_party` | Vertrag, Person, Rolle (Vertragsnehmer, versicherte Person, Bevollmächtigter, Begünstigter) |
| `contract_object` | Vertrag, Objekt (z. B. Kfz-Versicherung zum Auto) |
| `price_period` | Vertrag, gültig ab, Betrag, Intervall, Art (Beitrag, Abschlag, Grundpreis, Arbeitspreis je Einheit), zuletzt geprüft |
| `deadline` | Vertrag, Typ (Kündigung, Sonderkündigung, Wartung, Prüfung, Ablauf), Datum, berechnet oder manuell, Regel als Text, Status, CalDAV-UID |
| `decision` | Vertrag, Entscheidung (behalten, kündigen, später), Datum, Notiz, wiedervorlegen am |
| `document` | Vertrag, Paperless-Dokument-ID, Rolle (Vertrag, Police, Rechnung, Beitragsanpassung, Kündigungsbestätigung), gelesen von KI ja/nein |
| `meter_reading` | Objekt (Zähler), Datum, Stand, Einheit, Quelle |
| `extraction` | Dokument, Modell, Prompt-Version, Rohantwort, vorgeschlagene Felder, Konfidenz, übernommen von, am |
| `bank_match` (Stufe 4) | Buchungsdatum, Betrag, Gläubiger-ID, Mandatsreferenz, zugeordneter Vertrag, Ergebnis (passt, abweichend, ohne Vertrag) |
| `audit_log` | Benutzer, Entität, Feld, alt, neu, Zeitpunkt |

**Felddefinitionen je Vertragsart (Startset)**

| Vertragsart | Zusatzfelder |
| --- | --- |
| Hausrat | Versicherungssumme, Wohnfläche, Selbstbeteiligung, Unterversicherungsverzicht, Elementar ja/nein, Glas ja/nein |
| Wohngebäude | Versicherungssumme bzw. Wert 1914, Selbstbeteiligung, Elementar, Photovoltaik mitversichert |
| Haftpflicht | Deckungssumme, Selbstbeteiligung, Familie/Single |
| Kfz | Kennzeichen, SF-Klasse Haftpflicht/Vollkasko, Kasko-Art, Selbstbeteiligung, Jahresfahrleistung |
| Leasing/Finanzierung | Fahrzeug, Rate, Laufzeitende, Restwert, Freikilometer, Rückgabedatum |
| Strom/Gas/Fernwärme | Zähler, Marktlokation, Arbeitspreis, Grundpreis, Abschlag, Preisgarantie bis, Jahresverbrauch laut Vertrag |
| Internet/Mobilfunk | Rufnummer, Tarif, Datenvolumen, Geschwindigkeit, Hardware |
| Leben/BU/Rente | Versicherungssumme, BU-Rente, Beitragsdynamik, Ablaufdatum, Rückkaufswert (Stichtag) |
| Abo/Mitgliedschaft | Tarif, Anzahl Nutzer, Konto-E-Mail |

## Fristen-Engine

Die Engine berechnet aus vier Eingaben das nächste Laufzeitende und den letzten Kündigungstag. Sie ist ein eigenes, reines Python-Modul ohne Datenbankzugriff und wird vollständig mit Tests abgedeckt.

**Eingaben je Vertrag**

- Beginn (Datum)
- Mindestlaufzeit (Monate, 0 = keine)
- Verlängerung: um n Monate oder "unbefristet" (dann monatlich kündbar)
- Kündigungsfrist (Tage, Wochen oder Monate) und Fristart: zum Laufzeitende, zum Monatsende, zum Quartalsende, jederzeit

**Berechnung**

1. Laufzeitende = Beginn + Mindestlaufzeit; liegt es in der Vergangenheit, so lange um die Verlängerung weiterschieben, bis es in der Zukunft liegt.
2. Letzter Kündigungstag = Laufzeitende − Kündigungsfrist. Ist er schon vorbei, gilt das übernächste Laufzeitende.
3. Bei "unbefristet" nach Ablauf der Mindestlaufzeit: frühestes Ende = heute + Kündigungsfrist, aufgerundet auf die Fristart.
4. Kosten bei Nichthandeln = Preis × Verlängerungszeitraum, als Satz angezeigt ("verlängert sich am … um 12 Monate, das sind … €").
5. Ampel: rot < 30 Tage, gelb < 90 Tage, grün sonst; grau, wenn Angaben fehlen.
6. Vorauszahlung (ergänzt 11.11.2026): Ein unbefristeter Vertrag, der seltener als monatlich bezahlt wird, wird zum Ende des bezahlten Zeitraums entschieden statt „heute + Frist“. Die Zeiträume laufen ab „Fällig am“, sonst ab Beginn; Kosten bei Nichthandeln = nächste Zahlung.
7. Fehlt der Beginn, ersetzt „Fällig am“ ihn bei Verträgen mit Verlängerung (Vertragsjahr ab Fälligkeit, als „angenommen“ gekennzeichnet).
8. Fristart „nicht kündbar“ (Steuern, Gebühren): keine Frist, keine Ampel, kein Pflegehinweis; die Kosten zählen mit.

**Zahlungsplan und Liquiditätsvorschau (ergänzt 11.11.2026):** Am Vertrag „Fällig am“ (ein beliebiger Zahlungstermin); mit der Zahlungsweise ergeben sich alle Fälligkeiten. Die Seite „Kosten“ zeigt die Zahlungen der nächsten 12 Monate je Monat (Betrag = Festpreise für den Zahlungszeitraum zum Preisstand am Fälligkeitstag), gekündigte Verträge bis zum Kündigungstermin. Monatliche Zahlungen ohne Datum gelten zum Monatsersten; seltenere ohne Datum werden getrennt aufgeführt.

**Prüfregeln als Hinweis, nicht als Rechtsauskunft**

- Verbraucherverträge ab 01.03.2022: stillschweigende Verlängerung nur noch unbefristet mit höchstens einem Monat Frist. Ein erfasster Vertrag mit 12 Monaten Verlängerung und Abschluss nach diesem Datum bekommt den Hinweis "Regel bitte prüfen".
- Versicherungen folgen dem VVG und dürfen sich weiterhin jährlich verlängern; Sonderkündigungsrecht bei Beitragserhöhung und nach einem Schadensfall als eigener Termintyp.
- Energie: Sonderkündigung bei Preisänderung; Preisgarantie-Ende als Termin.
- Jede Regel liegt als Datensatz vor und kann angepasst werden, statt im Code zu stecken.

**Pflichttests (Beispiele):** Beginn 31. Januar plus 1 Monat; Schaltjahr; Frist "3 Monate zum Laufzeitende" bei Laufzeitende am 1. statt Monatsletzten; bereits gekündigter Vertrag; Vertrag ohne Mindestlaufzeit.

## Upload und KI-Auslesen

Das PDF geht zuerst nach Paperless, das die Texterkennung bereits erledigt. Die App holt den erkannten Text über die Paperless-API und lässt ein Sprachmodell daraus einen Feldvorschlag als JSON erzeugen. Du bestätigst jedes Feld, erst dann wird gespeichert.

**Ablauf**

1. Upload in der App (oder Dokument liegt schon in Paperless und wird per Tag `vertrag-neu` erkannt).
2. App lädt es per API nach Paperless hoch, setzt Korrespondent, Dokumenttyp und Tag, wartet auf den Abschluss der Verarbeitung.
3. App holt den Volltext und schickt ihn mit einem festen JSON-Schema an das Modell: Anbieter, Vertragsart, Vertrags- und Kundennummer, Beginn, Laufzeit, Verlängerung, Frist, Beitrag, Intervall, versicherte Personen, typspezifische Felder der erkannten Vertragsart.
4. Das Modell liefert zu jedem Feld den Wert, die Fundstelle im Text und eine Konfidenz.
5. Prüfmaske: Dokument links, Felder rechts; Felder mit niedriger Konfidenz gelb markiert; Klick auf ein Feld springt zur Fundstelle.
6. Nach Bestätigung: Vertrag anlegen oder bestehenden aktualisieren (z. B. Beitragsanpassung erzeugt neuen Preisstand), Fristen neu berechnen, Herkunft je Feld als "aus Dokument, bestätigt" speichern.

**Modellanbindung**

- Entschieden: Ollama auf dem VPS als Standard, damit Vertragsdaten im eigenen Netz bleiben. Die Claude-API springt ein, wenn Ollama ausfällt, ein Pflichtfeld fehlt oder die Konfidenz unter einem Schwellwert liegt; dieser Fallback ist pro Dokument abschaltbar. Beide laufen über einen gemeinsamen Adapter mit OpenAI-kompatibler Schnittstelle. Auf dem CX43 läuft ein 7- bis 8-Milliarden-Parameter-Modell ohne GPU; pro Dokument ist eher mit einer Minute als mit Sekunden zu rechnen, für gelegentliche Uploads reicht das.
- Hermes ist als Agent eher für Recherche gebaut. Für reines Auslesen ist ein direkter Modellaufruf mit festem Schema schneller und besser testbar. Hermes passt später für den Tarifvergleich in Stufe 4.
- Modellwahl im Test entscheiden: 10 echte Verträge als Prüfset, Trefferquote je Feld messen.
- Rohantwort und Prompt-Version werden in `extraction` gespeichert, damit Verbesserungen am Prompt nachvollziehbar sind.

## Integrationen

Vier bestehende Dienste übernehmen Ablage, Erinnerung, Automatisierung und Auswertung, damit die App selbst schlank bleibt.

| Dienst | Aufgabe | Anbindung |
| --- | --- | --- |
| Paperless-ngx | Ablage und Texterkennung aller Vertragsdokumente | REST-API mit Token; Dokument-ID am Vertrag; Link "in Paperless öffnen"; Vorschau über Thumbnail-Endpunkt; benutzerdefiniertes Feld "Vertrags-ID" in Paperless für den Rückweg |
| Radicale | Kündigungs- und Termin-Erinnerungen als Aufgaben, die in Super Productivity auftauchen | CalDAV: je Frist ein VTODO mit fester UID, Fälligkeit 30 Tage und erneut 7 Tage vor dem letzten Kündigungstag (einheitlich für alle Verträge), Link zum Vertrag in der Beschreibung; bei Fristverschiebung aktualisieren, bei Erledigung schließen |
| n8n | Zeitgesteuerte Abläufe und Benachrichtigungen | Täglicher Aufruf eines App-Endpunkts "Fälligkeiten"; Versand per Migadu-Mail oder ntfy; Webhook der App bei neuen Paperless-Dokumenten mit Tag `vertrag-neu` |
| Metabase | Statistiken über den Bestand hinaus | Lesender Postgres-Benutzer auf Views wie `v_kosten_monat`, `v_kosten_bereich`, `v_preisverlauf`, `v_verbrauch_jahr`; die App zeigt nur die Kernkennzahlen selbst |

**Grundsatz:** Fällt ein Dienst aus, funktioniert die App weiter. Fehlgeschlagene Synchronisationen landen in einer Warteschlange mit Wiederholung und werden in der Pflege-Spalte angezeigt.

## Stufe 4: Kontoabgleich, Kündigungsversand, Tarifvergleich

Alle drei Funktionen sind mit vertretbarem Aufwand machbar. Der Kontoabgleich bringt den größten Nutzen, weil er fehlende Verträge und Preiserhöhungen automatisch aufdeckt.

**Kontoabgleich mit Bankumsätzen**

- **Was er leistet:** Lastschriften und Daueraufträge werden Verträgen zugeordnet (über Gläubiger-ID, Mandatsreferenz, IBAN, Betrag und Verwendungszweck). Daraus folgen drei Hinweise: wiederkehrende Abbuchung ohne Vertrag (fehlt im Bestand), Betrag weicht vom erfassten Preis ab (Preiserhöhung oder Fehler), Abbuchung nach Kündigungstermin (Kündigung nicht umgesetzt).
- **Zugang zur Bank:** Direkt per FinTS mit der Bibliothek [python-fints](https://github.com/raphaelm/python-fints). Sie unterstützt das Abrufen von Kontoauszügen und Salden mit PIN/TAN und läuft komplett auf dem eigenen Server. Wegen PSD2 verlangt die Bank etwa alle 90 Tage eine TAN; die App erinnert daran und fragt die TAN in der Oberfläche ab.
- **Nicht mehr verfügbar:** GoCardless Bank Account Data (früher Nordigen) nimmt laut [Actual-Budget-Doku](https://actualbudget.org/docs/advanced/bank-sync/gocardless/) seit Juli 2025 keine neuen Konten mehr an.
- **Rückfalloption:** Import von CSV- oder CAMT-Dateien aus dem Online-Banking, falls eine Bank FinTS nicht sauber unterstützt.
- **Umgesetzt zuerst (11.11.2026, mit Marco abgestimmt):** CSV-Import statt FinTS, weil er ohne PIN/TAN auf dem Server auskommt und 13 Monate Verlauf auf einmal liefert (nötig für Jahreszahlungen). Unterstützt: DKB (neues Online-Banking), C24 (Mandat und Gläubiger-ID aus dem Verwendungszweck), übrige Banken mit „Buchungsdatum“ und „Betrag“. Zusätzlich zu den drei Hinweisen schlägt der Abgleich Zahlungsweise, „Fällig am“, Mandatsreferenz und Gläubiger-ID vor; manuelle Zuordnung unerkannter Abbuchungen.
- **Entscheidung (11.11.2026, Marco):** Kein FinTS. Der CSV-Import reicht und läuft mit echten DKB- und C24-Exporten; damit entfallen Bank-PIN auf dem Server und die TAN alle 90 Tage. Die Punkte „Zugang zur Bank“ und „PIN als Geheimnis in Coolify“ oben gelten nicht mehr.
- **Sicherheit:** Nur lesender Zugriff, keine Überweisungen. PIN als Geheimnis in Coolify, nicht in der Datenbank. Umsätze ohne Vertragsbezug werden nach dem Abgleich verworfen statt gespeichert.

**Claude-Anbindung per MCP**

- Die App bekommt einen eigenen MCP-Server mit lesenden Werkzeugen: Verträge suchen, Fristen abfragen, Kostenübersicht, nicht zugeordnete Abbuchungen.
- Damit kannst du in Claude fragen "Welche Abbuchungen haben keinen Vertrag?" oder "Was läuft im Dezember aus?". Schreibende Werkzeuge (Entscheidung festhalten, Vertrag anlegen) erst später und mit Bestätigung.
- Die Bankdaten bleiben in der App; Claude sieht nur, was ein Werkzeug gezielt zurückgibt.
- **Entscheidung (17.11.2026, Marco):** Bewusste Ausnahme von „Daten bleiben lokal“. Nur lesende Werkzeuge (Verträge, Fristen, Kosten), keine Bankbuchungen; Zugriff nur von Marcos Geräten mit eigenem Token je Gerät, erreichbar über SSH-Tunnel oder Cloudflare Access, nicht offen im Netz.

**Kündigungsversand**

1. App erzeugt das Kündigungsschreiben als PDF aus einer Vorlage (Vertragsnummer, Termin, Bitte um schriftliche Bestätigung).
2. Versandweg je Anbieter: E-Mail über Migadu, Link zum Kündigungsbutton des Anbieters oder echter Brief über einen Druck- und Versanddienst mit API. [LetterXpress](https://www.letterxpress.de/briefe-uebertragen/api) (Winsen/Luhe) bietet eine REST-API mit Testmodus und Einschreiben innerhalb Deutschlands; [Pingen](https://glama.ai/mcp/servers/sapn95/pingen-mcp) (Schweiz) hat zusätzlich einen fertigen MCP-Server.
3. Versand nur nach deiner ausdrücklichen Freigabe in der App, nie automatisch.
4. Danach Status "gekündigt, Bestätigung offen" und ein Termin 14 Tage später, um die Bestätigung nachzuhalten. Sendeprotokoll oder Einschreibenachweis geht nach Paperless.

**Tarifvergleich**

- Auslöser: Preiserhöhung erkannt, Preisgarantie läuft aus oder Kündigungsfrist in 60 Tagen.
- Ablauf: Die App übergibt Vertragsart, Verbrauch, Postleitzahl und aktuellen Preis an Hermes oder Claude mit Websuche. Ergebnis sind zwei bis drei Alternativen mit Preis, Laufzeit, Quelle und Abrufdatum, gespeichert als Vergleichsangebot am Vertrag.
- Grenzen: Vergleichsportale bieten Privatnutzern keine bekannten offenen Schnittstellen; die Ergebnisse sind deshalb Recherche mit Quellenangabe, kein verbindliches Angebot.
- Ohne KI möglich: eigene Kennzahlen wie Preis je kWh im Vergleich zum Vorjahr oder Beitrag je 1.000 € Versicherungssumme.
- **Entscheidung (17.11.2026, Marco):** Websuche ohne Vertragsdaten. Nach außen gehen nur Vertragsart, Postleitzahl, Verbrauch und aktueller Preis, nie Name, Vertragsnummer oder Anbieterkonto. Ergebnis: zwei bis drei Alternativen mit Quelle und Abrufdatum, die du bestätigst. Welcher Suchdienst bzw. welches Modell, wird vor der Umsetzung festgelegt.

## Benutzer und Rechte

Ein Haushalt, mehrere Konten, drei Rollen. Rechte hängen an der Rolle und optional an der Person, der ein Vertrag zugeordnet ist.

| Rolle | Darf |
| --- | --- |
| Verwalter | Alles: Verträge aller Personen, Benutzer, Vertragsarten, Integrationen, Export |
| Mitglied | Alle Verträge sehen; eigene und zugewiesene Verträge bearbeiten; Dokumente hochladen |
| Eingeschränkt | Nur Verträge sehen, bei denen die eigene Person Vertragsnehmer oder versichert ist (z. B. für erwachsene Kinder) |

- Startkonten: Marco und ein zweites erwachsenes Haushaltsmitglied, beide Verwalter.
- Anmeldung mit Passwort plus Pflicht-2FA für alle Konten: bevorzugt Passkey (WebAuthn, z. B. Face ID oder Touch ID), alternativ TOTP-App. Wiederherstellungscodes einmalig anzeigen und in den Notfallordner legen. Sitzungen laufen nach 30 Tagen ab, Anmeldeversuche werden begrenzt. Als zweite Schutzschicht Cloudflare Access vor der Subdomain (DNS liegt ohnehin bei Cloudflare), damit die Login-Seite gar nicht öffentlich erreichbar ist. Vorbereitet für OIDC, falls später ein zentraler Login dazukommt.
- Verträge können als "privat" markiert werden und sind dann nur für Verwalter und die betroffene Person sichtbar.
- Jede Änderung landet im `audit_log`; auf der Startseite steht, was andere seit dem letzten Besuch geändert haben.
- Zuständigkeit je Vertrag: Wer bekommt die Erinnerung, wer entscheidet.

## Architektur, Oberfläche und Betrieb

Eigenes Repo, unabhängig von anderen Projekten: FastAPI, React/Vite und PostgreSQL in einem Docker-Compose-Projekt auf Coolify. Die App hält nur Vertragsdaten und Regeln; Dokumente, Erinnerungen und Auswertungen liegen in den vorhandenen Diensten.

```
Browser / Handy
      │
      ▼
┌─ Kontor auf Coolify ───────────────┐
│  React-Oberfläche                  │
│        │                           │
│  FastAPI-Backend ◄──► Paperless-ngx (Dokumente, Texterkennung)
│  (Fristen-Engine,  ───► Radicale (Erinnerungs-Aufgaben)
│   KI-Adapter, Sync) ◄──► Sprachmodell (Ollama, Fallback Claude-API)
│        │          ◄─── n8n (ruft Fälligkeiten ab, Mail und ntfy)
│  PostgreSQL ──────────► Metabase (Statistiken, nur lesend)
└────────────────────────────────────┘
```

n8n ruft täglich die Fälligkeiten der App ab und verschickt die Benachrichtigungen; Metabase liest nur über einen lesenden Datenbankbenutzer.

**Oberfläche**

- Vier Hauptseiten: Übersicht, Verträge, Termine, Kosten (Verbrauch ab Stufe 2). Personen und Objekte als Filter, nicht als eigene Welt.
- Vertragstabelle mit umschaltbarer Gruppierung: nach Vertragsnehmer, nach Vertragsart, nach Bereich. Spalten frei wählbar, Ansichten speicherbar.
- Detailseite ohne Akkordeons: oben Kosten, Frist und nächster Schritt; darunter Stammdaten und Zusatzfelder in zwei Spalten; Dokumente, Termine und Verlauf als Reiter.
- Mobil nutzbar (Progressive Web App), damit Zählerstände und Fotos von Briefen direkt vom Handy kommen.

**Betrieb**

- Erreichbar unter kontor.marcoweissenfeldt.de, nur über Traefik mit TLS und zusätzlich hinter Cloudflare Access.
- Geheimnisse (Paperless-Token, CalDAV-Passwort, API-Schlüssel, FinTS-PIN) als Coolify-Umgebungsvariablen.
- Backup gemäß Backup-Konzept unten.
- Speicherbedarf gering: Dokumente liegen in Paperless, die Datenbank bleibt im Megabyte-Bereich.

## Umsetzungsplan für Claude Code

Sechs Phasen, jede endet mit einem lauffähigen Stand auf Coolify. Erst die Fristen-Engine und das Datenmodell stabil bauen, dann Oberfläche und KI.

1. **Grundgerüst:** Repo, Docker Compose, FastAPI + Postgres + Alembic, React/Vite, Login mit Rollen und Pflicht-2FA, CI mit Tests. Deploy auf Coolify.
2. **Kern:** Datenmodell, Vertragsarten mit Felddefinitionen, Fristen-Engine mit Testsuite, CRUD für Verträge, Personen, Objekte, Anbieter. Wallos-Abgleich: Wallos-Export einlesen, mit dem Bestand vergleichen, fehlende Verträge mit Vorschlägen übernehmen (ADR-002); Vertragsbeginn und Fristen später per Dokument bestätigen.
3. **Oberfläche:** Startseite mit drei Spalten, Vertragstabelle mit Filtern und Gruppierung, Detailseite, Preisverlauf, Entscheidungen.
4. **Integrationen:** Paperless (Upload, Verknüpfung, Vorschau), Radicale-Aufgaben, Fälligkeits-Endpunkt für n8n, Metabase-Views.
5. **KI-Auslesen:** Modell-Adapter, Schema, Prüfmaske, Prüfset mit 10 Verträgen.
6. **Stufe 2 bis 4:** Zählerstände und Verbrauch, Kündigungsschreiben, Optimierungshinweise; danach Kontoabgleich, Kündigungsversand, Tarifvergleich und MCP-Server.
7. **Ausbau (eingeplant 17.11.2026, Reihenfolge mit Marco):**
   1. **„Fällig am“ auslesen:** Das KI-Auslesen erkennt die Fälligkeit (Tag und Monat der ersten Zahlung im Jahr) und schlägt sie in Abgleich und „Aus Dokument anlegen“ vor.
   2. **Vertragsseite überarbeiten:** Die Seite ist bei Vertragsdaten, Fristen und aktuellem Beitrag unübersichtlich geworden. Oben eine feste Kopfzeile mit Status, aktuellem Beitrag (Monat und Zahlweise), nächster Zahlung, nächster Frist mit Ampel und Entscheidung; darunter klar getrennte Blöcke „Laufzeit und Kündigung“, „Kosten“, „Vertragsdaten“, „Zusatzfelder“. Ansehen und Bearbeiten trennen. Handy zuerst.
   3. **Anbieterdaten aus dem Dokument:** Das Auslesen erkennt Anschrift, Kündigungsanschrift, E-Mail, Telefon, Portal, IBAN und Gläubiger-ID des Anbieters und schlägt sie für die Stammdaten vor (nur leere Felder vorausgewählt, Abweichungen nie).
   4. **Monatliche Mail:** Einmal im Monat über n8n an beide Verwalter, je Empfänger nur sichtbare Verträge: große Zahlungen der nächsten 6 Wochen (ab Schwellwert), Fristen und offene Entscheidungen der nächsten 60 Tage, neue Sparhinweise und fehlende Angaben.
   5. **Notfall-Übersicht:** PDF für den Notfallordner: alle laufenden Verträge je Person mit Anbieter, Vertrags- und Kundennummer, Kontaktweg, Kündigungsweg, Beitrag und Frist; dazu Hinweise, wo Dokumente und Zugänge liegen. Keine Passwörter.
   6. **Tarifvergleich:** Siehe Stufe 4, Websuche ohne Vertragsdaten.
   7. **MCP-Server:** Siehe Stufe 4, nur lesend.

**Start-Prompt für die erste Sitzung** (diese Spezifikation als `SPEC.md` ins Repo legen):

```
Lies SPEC.md vollständig. Wir bauen "Kontor", einen selbst gehosteten Vertragsmanager für einen Privathaushalt.
Stack: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17, React + Vite + TypeScript, TanStack Table, Tailwind.
Deployment: Docker Compose, später Coolify auf Hetzner.

Aufgabe für diese Sitzung (Phase 1 und Beginn Phase 2):
1. Lege eine CLAUDE.md mit Architektur, Konventionen und Befehlen an.
2. Baue das Grundgerüst inkl. Login mit den drei Rollen und Pflicht-2FA (Passkey oder TOTP) aus SPEC.md.
3. Implementiere die Fristen-Engine als reines Modul `app/domain/deadlines.py` testgetrieben:
   zuerst die Pflichttests aus SPEC.md, dann die Implementierung.
4. Lege das Datenmodell aus SPEC.md als Alembic-Migration an, custom_fields als JSONB.

Regeln: Keine Funktion ohne Test in der Domain-Schicht. Deutsche Oberflächentexte, englischer Code.
Frag nach, bevor du von SPEC.md abweichst. Zeig mir am Ende, was läuft und was offen ist.
```

## Entscheidungen

Alles ist entschieden; die App heißt Kontor. Konten: Marco und ein zweites erwachsenes Haushaltsmitglied, beide als Verwalter mit vollen Rechten, beide mit Pflicht-2FA.

| Thema | Entscheidung |
| --- | --- |
| Name | **Kontor**: das klassische Hamburger Handelsbüro, in dem Verträge und Fristen verwaltet wurden |
| Domain | Privat: kontor.marcoweissenfeldt.de (DNS bei Cloudflare, TLS über Traefik) |
| Modell zum Auslesen | Ollama auf dem VPS als Standard, Claude-API als Fallback bei Ausfall oder niedriger Konfidenz |
| Repo | Eigenes Repo, keine Verbindung zu Meridian |
| Erinnerungsvorlauf | Einheitlich 30 und 7 Tage vor dem letzten Kündigungstag; zusätzlich eine Entscheidungsfrage 60 Tage vorher bei Verträgen über 200 € im Jahr |
| Wallos | Abgleich mit Import (geändert 10.11.2026, ADR-002): Export einlesen, für fehlende Verträge Anbieter, Vertragsart, Person, Nummern, Zahlung und Preis vorschlagen, nach Prüfung in einem Schritt übernehmen; bestehende Verträge können leere Felder ergänzen. Vertragsbeginn und genaue Fristen kommen weiterhin aus dem Dokument. |
| Backup | Siehe unten |

**Backup-Konzept**

- **Datenbank:** Täglicher Postgres-Dump, verschlüsselt mit BorgBackup, Aufbewahrung 14 tägliche und 6 monatliche Stände. Umgesetzt (10./11.11.2026) über ein eigenes Skript statt der Coolify-Funktion: über Kreuz auf dem VPS und zusätzlich auf eine Hetzner Storage Box an einem anderen Standort (Schlüssel dort nur „append-only“). Details: Docmost, Anhang C.1.
- **Dokumente:** Liegen in Paperless; dessen Export im selben Rhythmus in denselben Speicher, damit Verträge und Dokumente zusammen wiederherstellbar sind.
- **Server:** Hetzner-Snapshots als zweite Ebene für den Totalausfall.
- **Probe:** Einmal nach dem Go-live und danach quartalsweise eine Wiederherstellung in eine Testdatenbank; als wiederkehrende Aufgabe in Radicale.

- [ ] Subdomain kontor.marcoweissenfeldt.de bei Cloudflare anlegen
