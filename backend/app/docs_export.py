"""Generate reference documentation from the code (data model and API).

    python -m app.docs_export datamodel > datenmodell.md
    python -m app.docs_export api > api.md

The data model page is built from the SQLAlchemy metadata, so table and column
lists can't drift from the code. Descriptions live in TABLES/COLUMNS below;
`tests/test_docs_export.py` fails if a table or column has none.
"""

import sys
from enum import Enum as PyEnum

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Table

from app.models import Base

COMMON = {
    "id": "Primärschlüssel (UUID v4)",
    "household_id": "Haushalt, zu dem der Datensatz gehört; Grundlage der Mandantentrennung",
    "created_at": "Anlagezeitpunkt (UTC)",
    "updated_at": "Zeitpunkt der letzten Änderung (UTC)",
}

AREA_ORDER = [
    "Verträge",
    "Stammdaten",
    "Anmeldung",
    "Protokoll",
    "Dokumente und KI",
    "Verbrauch",
    "Kontoabgleich",
]

# Table name -> (area, description)
TABLES: dict[str, tuple[str, str]] = {
    "household": (
        "Anmeldung",
        "Haushalt (Mandant). Alle fachlichen Daten hängen an genau einem Haushalt.",
    ),
    "user_account": ("Anmeldung", "Benutzerkonto mit Rolle und zweitem Faktor."),
    "passkey": ("Anmeldung", "Registrierter Passkey (WebAuthn) eines Benutzers."),
    "recovery_code": (
        "Anmeldung",
        "Einmal nutzbarer Wiederherstellungscode, nur als Hash gespeichert.",
    ),
    "user_session": (
        "Anmeldung",
        "Server-seitige Sitzung; der Browser hält nur das Token im Cookie.",
    ),
    "login_attempt": (
        "Anmeldung",
        "Protokoll der Anmeldeversuche, Grundlage der Sperre nach Fehlversuchen.",
    ),
    "api_token": (
        "Anmeldung",
        "Gerätetoken für den lesenden MCP-Zugriff von Claude; nur als Hash gespeichert.",
    ),
    "person": (
        "Stammdaten",
        "Person im Haushalt (Vertragsnehmer, versicherte Person usw.), optional mit Benutzerkonto verknüpft.",
    ),
    "household_object": (
        "Stammdaten",
        "Objekt, auf das sich Verträge beziehen (Immobilie, Fahrzeug, Zähler, Gerät).",
    ),
    "provider": ("Stammdaten", "Anbieter bzw. Vertragspartner mit Kontakt- und Zahlungsdaten."),
    "contract_area": (
        "Verträge",
        "Bereich für Auswertungen (Kosten, Übersicht, Metabase); in Stammdaten pflegbar.",
    ),
    "contract_type": (
        "Verträge",
        "Vertragsart mit Bereich, Zusatzfeld-Definitionen und Standardfristen.",
    ),
    "contract": (
        "Verträge",
        "Vertrag: Stammdaten, Eingaben der Fristen-Engine, Zahlung, Zusatzfelder.",
    ),
    "contract_party": ("Verträge", "Beteiligte Personen eines Vertrags mit ihrer Rolle."),
    "contract_object": (
        "Verträge",
        "Zuordnung Vertrag zu Objekt (z. B. Kfz-Versicherung zum Auto).",
    ),
    "price_period": (
        "Verträge",
        "Datierter Preisstand eines Vertrags; mehrere Stände ergeben den Preisverlauf.",
    ),
    "deadline": (
        "Verträge",
        "Termin zu einem Vertrag; berechnete Kündigungsfrist oder manuell erfasster Termin.",
    ),
    "decision": (
        "Verträge",
        "Festgehaltene Entscheidung zu einem Vertrag (behalten, kündigen, später).",
    ),
    "check_rule": (
        "Verträge",
        "Anpassbare Prüfregel; die Logik je Art steckt in app/domain/checks.py.",
    ),
    "document": (
        "Dokumente und KI",
        "Verweis auf ein Dokument in Paperless-ngx; die Datei selbst liegt dort.",
    ),
    "extraction": (
        "Dokumente und KI",
        "Ergebnis eines KI-Auslesens eines Dokuments, inkl. Rohantwort zur Nachvollziehbarkeit.",
    ),
    "scan_batch": (
        "Dokumente und KI",
        "Mit der Kamera gescanntes Dokument (Fotos Seite für Seite); wird zur PDF in Paperless. Die Fotos bleiben, bis der Vertrag bestätigt ist.",
    ),
    "scan_page": (
        "Dokumente und KI",
        "Eine fotografierte Seite: Originalfoto, Vorschau, zugeschnittenes Ergebnis und erkannte Ecken.",
    ),
    "tariff_search": (
        "Dokumente und KI",
        "Tarifvergleich über Hermes (Websuche); gespeichert wird genau, was gesendet wurde.",
    ),
    "meter_reading": ("Verbrauch", "Zählerstand eines Zähler-Objekts (Stufe 2)."),
    "bank_match": ("Kontoabgleich", "Zuordnung einer Bankbuchung zu einem Vertrag (Stufe 4)."),
    "sync_job": (
        "Protokoll",
        "Warteschlange für Aufrufe an Nachbardienste (Radicale, Paperless) mit Wiederholung.",
    ),
    "saved_view": (
        "Anmeldung",
        "Gespeicherte Ansicht der Vertragstabelle (Filter, Gruppierung, Spalten) je Benutzer.",
    ),
    "audit_log": (
        "Protokoll",
        "Änderungsprotokoll: eine Zeile je geändertem Feld bzw. Anlage/Löschung.",
    ),
}

# "table.column" -> description (columns in COMMON need no entry)
COLUMNS: dict[str, str] = {
    "household.name": "Anzeigename des Haushalts",
    "household.currency": "Standardwährung (ISO 4217)",
    "household.sender_address": "Absenderanschrift für Schreiben (z. B. Kündigungen)",
    "household.emergency_notes": "Hinweise für den Notfall (wo Ordner, Zugänge, Dokumente liegen), "
    "stehen vorne in der Notfall-Übersicht; keine Passwörter",
    "user_account.email": "Anmelde-E-Mail, eindeutig, klein geschrieben",
    "user_account.name": "Anzeigename",
    "user_account.role": "Rolle: Verwalter, Mitglied, Eingeschränkt",
    "user_account.password_hash": "Passwort-Hash (Argon2id)",
    "user_account.is_active": "Deaktivierte Konten können sich nicht anmelden",
    "user_account.totp_secret": "Geheimnis der Authenticator-App (Base32); gesetzt ab Einrichtungsbeginn",
    "user_account.totp_confirmed_at": "Zeitpunkt der bestätigten TOTP-Einrichtung; leer = keine TOTP",
    "user_account.oidc_subject": "Kennung bei einem späteren zentralen Login (OIDC), derzeit ungenutzt",
    "user_account.last_seen_at": "Letzte vollständige Anmeldung",
    "user_account.activity_seen_at": "Bis hierhin hat der Benutzer die Änderungen anderer gesehen (Startseite)",
    "saved_view.user_id": "Benutzerkonto",
    "saved_view.name": "Name der Ansicht, eindeutig je Benutzer",
    "saved_view.config": "Einstellungen (JSON): Filter, Gruppierung, Spalten",
    "decision.created_at": "Anlagezeitpunkt (UTC), für die Reihenfolge am selben Tag",
    "passkey.user_id": "Benutzerkonto",
    "passkey.credential_id": "WebAuthn-Credential-ID",
    "passkey.public_key": "Öffentlicher Schlüssel (COSE)",
    "passkey.sign_count": "Signaturzähler zur Erkennung geklonter Authenticatoren",
    "passkey.name": "Anzeigename (z. B. „iPhone“)",
    "passkey.transports": "Vom Browser gemeldete Transportwege (internal, usb, hybrid …)",
    "passkey.last_used_at": "Letzte Verwendung",
    "recovery_code.user_id": "Benutzerkonto",
    "recovery_code.code_hash": "Hash des Codes (Argon2id)",
    "recovery_code.used_at": "Zeitpunkt der Verwendung; leer = noch gültig",
    "api_token.user_id": "Benutzerkonto, als das der Zugriff erfolgt (gleiche Sichtbarkeit wie in der App)",
    "api_token.name": "Gerätename (z. B. „MacBook“)",
    "api_token.token_hash": "SHA-256 des Tokens; das Token selbst wird nur beim Anlegen einmal angezeigt",
    "api_token.created_at": "Anlagezeitpunkt (UTC)",
    "api_token.last_used_at": "Letzte Verwendung durch einen MCP-Client",
    "user_session.user_id": "Benutzerkonto",
    "user_session.token_hash": "SHA-256 des Sitzungstokens aus dem Cookie",
    "user_session.state": "pending_2fa, enroll_2fa oder active",
    "user_session.challenge": "Offene WebAuthn-Challenge dieser Sitzung",
    "user_session.created_at": "Anlagezeitpunkt (UTC)",
    "user_session.expires_at": "Ablauf: 10 Minuten im Anmeldevorgang, 30 Tage aktiv",
    "user_session.user_agent": "Browser-Kennung zur Anzeige",
    "login_attempt.email": "Verwendete E-Mail (auch unbekannte)",
    "login_attempt.ip": "Client-IP (X-Forwarded-For)",
    "login_attempt.success": "Erfolgreich ja/nein",
    "login_attempt.at": "Zeitpunkt (UTC)",
    "person.name": "Name",
    "person.birth_date": "Geburtsdatum",
    "person.relationship_label": "Beziehung im Haushalt (frei, z. B. „Tochter“)",
    "person.user_id": "Verknüpftes Benutzerkonto; steuert Sichtbarkeit eigener Verträge",
    "household_object.kind": "Typ des Objekts",
    "household_object.label": "Bezeichnung",
    "household_object.identifier": "Kennung, z. B. Kennzeichen oder Zählernummer",
    "household_object.medium": "Nur Zähler: Sparte (Strom, Gas, Wasser, Wärme)",
    "provider.name": "Name des Anbieters",
    "provider.address": "Postanschrift",
    "provider.cancellation_address": "Abweichende Kündigungsanschrift",
    "provider.email": "E-Mail",
    "provider.phone": "Telefon",
    "provider.portal_url": "Kundenportal",
    "provider.iban": "IBAN des Anbieters (für Kontoabgleich)",
    "provider.creditor_id": "Gläubiger-ID (SEPA, für Kontoabgleich)",
    "contract_type.name": "Name, eindeutig je Haushalt",
    "contract_type.area": "Kürzel des Bereichs (contract_area.key desselben Haushalts)",
    "contract_area.key": "Festes Kürzel, eindeutig je Haushalt; wird in contract_type.area gespeichert",
    "contract_area.name": "Anzeigename, frei änderbar",
    "contract_area.position": "Reihenfolge in Auswahllisten",
    "contract_type.field_definitions": "Zusatzfelder als JSON-Liste: key, label, type, unit, options",
    "contract_type.default_terms": "Vorschlagswerte für Laufzeit und Frist beim Anlegen",
    "contract_type.benchmark_monthly": "Vergleichswert: übliche Kosten pro Monat; teurere Verträge "
    "bekommen den Sparhinweis „Preis über Vergleichswert“",
    "contract_type.benchmark_unit_price": "Vergleichswert Arbeitspreis in € je kWh (Energie)",
    "contract.title": "Bezeichnung des Vertrags",
    "contract.provider_id": "Anbieter",
    "contract.contract_type_id": "Vertragsart",
    "contract.contract_number": "Vertragsnummer beim Anbieter",
    "contract.customer_number": "Kundennummer beim Anbieter",
    "contract.holder_person_id": "Hauptvertragsnehmer (für Gruppierung); weitere Personen in contract_party",
    "contract.status": "Entwurf, aktiv, gekündigt, beendet",
    "contract.start_date": "Vertragsbeginn (Fristen-Engine)",
    "contract.min_term_months": "Mindestlaufzeit in Monaten, 0 = keine (Fristen-Engine)",
    "contract.renewal_months": "Verlängerung in Monaten; leer = unbefristet (Fristen-Engine)",
    "contract.notice_amount": "Kündigungsfrist, Zahl (Fristen-Engine)",
    "contract.notice_unit": "Kündigungsfrist, Einheit (Fristen-Engine)",
    "contract.notice_basis": "Fristart: zum Laufzeitende, Monatsende, Quartalsende, jederzeit, "
    "nicht kündbar (Steuern, Gebühren)",
    "contract.cancelled_to": "Gekündigt zum (Datum); dann keine weitere Frist",
    "contract.cancellation_sent_on": "Kündigungsschreiben verschickt am (Status „Bestätigung offen“)",
    "contract.cancellation_confirmed_on": "Kündigungsbestätigung erhalten am",
    "contract.contract_date": "Abschlussdatum (für Prüfregeln)",
    "contract.payment_frequency_months": "Zahlungsweise in Monaten (1, 3, 6, 12)",
    "contract.dismissed_hints": "Ausgeblendete Sparhinweise je Art mit Datum (JSON); "
    "Preis-Hinweise kommen nach einer Preisänderung wieder",
    "contract.tax_category": "Steuerkategorie (Steuer-Übersicht): Vorsorge, Altersvorsorge, "
    "Werbungskosten, Fahrzeug, haushaltsnahe Dienstleistungen, Handwerker, Spenden, Betrieb",
    "contract.tax_share_percent": "Steuerlich relevanter Anteil in Prozent (z. B. beruflicher "
    "Anteil, Lohnanteil, Haftpflichtanteil); Standard 100",
    "contract.payment_due_date": "Fällig am: ein beliebiger Zahlungstermin; mit der Zahlungsweise "
    "ergibt sich der Zahlungsplan (Liquiditätsvorschau, Fristen bei Vorauszahlung)",
    "contract.payment_method": "Zahlungsweg (frei, z. B. Lastschrift)",
    "contract.mandate_reference": "SEPA-Mandatsreferenz (für Kontoabgleich)",
    "contract.responsible_user_id": "Zuständiges Konto: bekommt Erinnerungen, darf bearbeiten",
    "contract.is_private": "Nur für Verwalter und beteiligte Personen sichtbar",
    "contract.notes": "Notizen",
    "contract.custom_fields": "Werte der Zusatzfelder (JSON), geprüft gegen contract_type.field_definitions",
    "contract.field_sources": "Herkunft je Feld (JSON): manual, wallos, type_default, document_confirmed (aus Dokument bestätigt), bank (aus dem Kontoabgleich)",
    "contract_party.contract_id": "Vertrag",
    "contract_party.person_id": "Person",
    "contract_party.role": "Rolle der Person im Vertrag",
    "contract_object.contract_id": "Vertrag",
    "contract_object.object_id": "Objekt",
    "price_period.contract_id": "Vertrag",
    "price_period.valid_from": "Gültig ab",
    "price_period.amount": "Betrag je Intervall",
    "price_period.interval_months": "Intervall in Monaten (1 = monatlich, 12 = jährlich)",
    "price_period.kind": "Preisart; Monatskosten = Summe aus Beitrag, Abschlag, Grundpreis",
    "price_period.unit": "Einheit bei Arbeitspreisen (kWh, m³)",
    "price_period.last_checked_at": "Zuletzt geprüft (für Hinweis „Preis lange nicht geprüft“)",
    "deadline.contract_id": "Vertrag",
    "deadline.kind": "Termintyp",
    "deadline.due_date": "Fälligkeit; bei Kündigung der letzte Kündigungstag",
    "deadline.is_calculated": "Von der Fristen-Engine berechnet (wird bei jeder Vertragsänderung aktualisiert)",
    "deadline.rule": "Regel als Satz, aus der das Datum stammt",
    "deadline.status": "offen, erledigt, verworfen",
    "deadline.caldav_uid": "UID der Aufgabe in Radicale (ab Phase 4)",
    "decision.contract_id": "Vertrag",
    "decision.decision": "Entscheidung",
    "decision.decided_on": "Datum der Entscheidung",
    "decision.decided_by_id": "Entscheidendes Konto",
    "decision.note": "Begründung",
    "decision.follow_up_on": "Wiedervorlage am",
    "check_rule.kind": "Regelart (Schlüssel der Logik in app/domain/checks.py), eindeutig je Haushalt",
    "check_rule.label": "Anzeigename",
    "check_rule.message": "Hinweistext am Vertrag, wenn die Regel greift",
    "check_rule.params": "Parameter der Regel (JSON), z. B. Stichtag, ausgenommene Bereiche",
    "check_rule.enabled": "Aktiv ja/nein",
    "document.contract_id": "Vertrag (leer, solange noch nicht zugeordnet)",
    "document.paperless_id": "Dokument-ID in Paperless-ngx; leer, solange Paperless noch verarbeitet",
    "document.role": "Rolle des Dokuments",
    "document.read_by_ai": "Bereits per KI ausgelesen",
    "document.paperless_task_id": "Verarbeitungsauftrag in Paperless, bis die Dokument-ID bekannt ist",
    "document.title": "Titel des Dokuments (aus Paperless übernommen)",
    "document.uploaded_by_id": "Konto, das das Dokument hochgeladen oder verknüpft hat",
    "sync_job.kind": "Art des Auftrags",
    "sync_job.ref": "Bezug: ID des Termins, Dokuments oder die CalDAV-UID",
    "sync_job.attempts": "Bisherige Versuche",
    "sync_job.last_error": "Letzte Fehlermeldung",
    "sync_job.next_attempt_at": "Frühester nächster Versuch (UTC)",
    "sync_job.done_at": "Erledigt am (UTC); leer = offen",
    "tariff_search.contract_id": "Vertrag, für den Alternativen gesucht wurden",
    "tariff_search.status": "Stand: running (läuft), done (fertig), failed (fehlgeschlagen)",
    "tariff_search.query": "Gesendete Angaben (JSON): nur Vertragsart, PLZ, Verbrauch, Preis",
    "tariff_search.offers": "Gefundene Alternativen (JSON): Anbieter, Tarif, Preise, Laufzeit, "
    "Preisgarantie, Quelle, Hinweis, Ersparnis",
    "tariff_search.current_yearly": "Jahreskosten des aktuellen Vertrags zum Zeitpunkt der Suche",
    "tariff_search.raw_response": "Rohantwort von Hermes",
    "tariff_search.error": "Fehlermeldung, wenn die Suche fehlgeschlagen ist",
    "tariff_search.started_by_id": "Konto, das die Suche gestartet hat",
    "tariff_search.finished_at": "Ende der Suche",
    "extraction.document_id": "Dokument",
    "extraction.status": "Stand: running (läuft), done (fertig), failed (fehlgeschlagen)",
    "extraction.error": "Fehlermeldung, wenn das Auslesen fehlgeschlagen ist",
    "extraction.started_by_id": "Konto, das das Auslesen gestartet hat",
    "extraction.model": "Verwendetes Sprachmodell (z. B. ollama:gemma3:4b, claude:claude-opus-5-5)",
    "extraction.prompt_version": "Version des Prompts",
    "extraction.raw_response": "Rohantwort des Modells",
    "extraction.suggested_fields": "Vorschlag je Feld (JSON): Wert, Fundstelle, Konfidenz",
    "extraction.confidence": "Gesamtkonfidenz 0–1",
    "extraction.accepted_by_id": "Konto, das den Vorschlag bestätigt hat",
    "extraction.accepted_at": "Zeitpunkt der Bestätigung",
    "extraction.created_at": "Zeitpunkt des Auslesens (UTC)",
    "scan_batch.contract_id": "Vertrag; leer = das fertige Dokument kommt in den Eingang („Aus Dokument anlegen“)",
    "scan_batch.role": "Rolle des entstehenden Dokuments",
    "scan_batch.document_id": "Fertiges Dokument; leer, solange der Scan offen ist",
    "scan_batch.created_by_id": "Konto, das scannt",
    "scan_page.batch_id": "Scan, zu dem die Seite gehört",
    "scan_page.position": "Reihenfolge der Seite (ab 0)",
    "scan_page.filename": "Dateiname des Fotos",
    "scan_page.content_type": "Dateityp des Fotos (z. B. image/jpeg, image/heic)",
    "scan_page.original": "Originalfoto, unverändert",
    "scan_page.preview": "Verkleinertes Foto für das Setzen der Ecken",
    "scan_page.result": "Zugeschnittene, entzerrte Seite (JPEG), so kommt sie in die PDF",
    "scan_page.detected_corners": "Von der Randerkennung gefundene Ecken (JSON, 0–1, oben links im Uhrzeigersinn)",
    "scan_page.confidence": "Sicherheit der Randerkennung 0–1; unter 0,6 wird nicht automatisch zugeschnitten",
    "scan_page.corners": "Angewendeter Zuschnitt (JSON); leer = ganzes Foto",
    "scan_page.manual": "Zuschnitt von Hand festgelegt (Ecken verschoben oder ganzes Foto gewählt)",
    "scan_page.enhanced": "Schatten ausgeglichen und Papier aufgehellt („Verbessert“) statt „Original“",
    "meter_reading.object_id": "Zähler-Objekt",
    "meter_reading.read_on": "Ablesedatum",
    "meter_reading.value": "Zählerstand",
    "meter_reading.unit": "Einheit (kWh, m³)",
    "meter_reading.source": "Quelle (manuell, Foto, Abrechnung)",
    "meter_reading.new_meter": "Erster Stand eines neuen Zählers; die Zählung beginnt neu",
    "bank_match.booked_on": "Buchungsdatum",
    "bank_match.amount": "Betrag",
    "bank_match.creditor_id": "Gläubiger-ID der Lastschrift",
    "bank_match.mandate_reference": "Mandatsreferenz der Lastschrift",
    "bank_match.contract_id": "Zugeordneter Vertrag",
    "bank_match.result": "Ergebnis: passt, abweichend, ohne Vertrag",
    "audit_log.user_id": "Ändernder Benutzer",
    "audit_log.entity": "Art des Datensatzes (z. B. contract)",
    "audit_log.entity_id": "ID des Datensatzes",
    "audit_log.field": "Geändertes Feld; leer bei Anlage/Löschung",
    "audit_log.old_value": "Alter Wert als Text",
    "audit_log.new_value": "Neuer Wert als Text bzw. „angelegt“/„gelöscht“",
    "audit_log.at": "Zeitpunkt (UTC)",
}


def describe_column(table: Table, column) -> str:
    return COMMON.get(column.name) or COLUMNS.get(f"{table.name}.{column.name}", "")


def _type(column) -> str:
    if isinstance(column.type, SAEnum):
        return "Text (Auswahl)"
    name = column.type.__class__.__name__
    if name == "String":
        return f"Text({column.type.length})"
    if name == "Numeric":
        return f"Dezimal({column.type.precision},{column.type.scale})"
    return {
        "Uuid": "UUID",
        "Text": "Text",
        "Integer": "Ganzzahl",
        "Boolean": "Ja/Nein",
        "Date": "Datum",
        "DateTime": "Zeitpunkt",
        "JSONB": "JSON",
        "LargeBinary": "Binär",
    }.get(name, name)


def _keys(column) -> str:
    parts = []
    if column.primary_key:
        parts.append("PK")
    for fk in column.foreign_keys:
        parts.append(f"FK → {fk.column.table.name}")
    if column.unique:
        parts.append("eindeutig")
    if column.index and not column.primary_key:
        parts.append("Index")
    return ", ".join(parts)


def _enum_values(column) -> str:
    if not isinstance(column.type, SAEnum):
        return ""
    enum_cls = column.type.enum_class
    if enum_cls and issubclass(enum_cls, PyEnum):
        return ", ".join(f"`{m.value}`" for m in enum_cls)
    return ", ".join(f"`{v}`" for v in column.type.enums)


def datamodel_markdown() -> str:
    lines = [
        "Automatisch aus dem Code erzeugt (`python -m app.docs_export datamodel`). "
        "Bei Abweichungen gilt der Code in `backend/app/models/`.",
        "",
        "Konventionen: Primärschlüssel sind UUIDs; Auswahlwerte werden als Text gespeichert "
        "(neue Werte ohne Migration); fachliche Tabellen tragen `household_id`; Zeitpunkte "
        "in UTC.",
        "",
    ]
    tables = sorted(
        Base.metadata.sorted_tables,
        key=lambda t: (AREA_ORDER.index(TABLES[t.name][0]), t.name),
    )
    area = None
    for table in tables:
        if TABLES[table.name][0] != area:
            area = TABLES[table.name][0]
            lines += [f"## {area}", ""]
        lines += [f"### `{table.name}`", "", TABLES[table.name][1], ""]
        lines += [
            "| Feld | Typ | Pflicht | Schlüssel | Beschreibung |",
            "| --- | --- | --- | --- | --- |",
        ]
        # Primary key first, then the model's column order.
        for column in sorted(table.columns, key=lambda c: not c.primary_key):
            description = describe_column(table, column)
            values = _enum_values(column)
            if values:
                description += f". Werte: {values}"
            lines.append(
                f"| `{column.name}` | {_type(column)} | {'nein' if column.nullable else 'ja'} "
                f"| {_keys(column)} | {description} |"
            )
        uniques = [
            c
            for c in table.constraints
            if c.__class__.__name__ == "UniqueConstraint" and len(c.columns) > 1
        ]
        for constraint in uniques:
            cols = ", ".join(f"`{c.name}`" for c in constraint.columns)
            lines.append("")
            lines.append(f"Eindeutig: {cols}")
        lines.append("")
    return "\n".join(lines)


def api_markdown() -> str:
    from app.main import app

    spec = app.openapi()
    lines = [
        "Automatisch aus dem Code erzeugt (`python -m app.docs_export api`). Die vollständige, "
        "interaktive Referenz mit allen Feldern liefert FastAPI unter `/api/docs` "
        "(OpenAPI-JSON: `/api/openapi.json`).",
        "",
        "Alle Endpunkte außer `/api/health` und `/api/auth/login` brauchen das Sitzungs-Cookie "
        "`kontor_session`. Fachliche Endpunkte verlangen eine aktive Sitzung (zweiter Faktor "
        "bestätigt). Anfragen mit Inhalt nur als JSON.",
        "",
    ]
    by_tag: dict[str, list[tuple[str, str, str]]] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            tag = (op.get("tags") or ["allgemein"])[0]
            by_tag.setdefault(tag, []).append((method.upper(), path, op.get("summary", "")))
    for tag, ops in by_tag.items():
        lines += [f"## {tag}", "", "| Methode | Pfad | Funktion |", "| --- | --- | --- |"]
        lines += [f"| {m} | `{p}` | {s} |" for m, p, s in ops]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "datamodel"
    print(datamodel_markdown() if target == "datamodel" else api_markdown())
