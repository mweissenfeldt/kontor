# Sicherheit

Kontor verwaltet Vertrags- und Zahlungsdaten eines Haushalts. Sicherheitsmeldungen nehme ich deshalb ernst.

## Wie die App geschützt ist

- **Anmeldung:** Passwort plus Pflicht-Zweitfaktor für alle Konten (Passkey/WebAuthn, TOTP-App oder einmaliger Wiederherstellungscode). Fehlversuche werden pro E-Mail gezählt; nach fünf Fehlversuchen in 15 Minuten wird gesperrt.
- **Sitzungen:** httpOnly-Cookies mit SameSite=Lax, `secure` bei HTTPS. Eine Sitzung erreicht fachliche Endpunkte erst nach bestätigtem Zweitfaktor.
- **Rechte:** Rollen Verwalter, Mitglied und Eingeschränkt; jede Abfrage ist auf den eigenen Haushalt begrenzt, private Verträge sehen nur Verwalter und die betroffene Person.
- **Nachvollziehbarkeit:** Änderungen landen im Audit-Log.
- **Betrieb:** gedacht für den Betrieb hinter einem Reverse Proxy mit TLS. Die Referenzinstallation liegt zusätzlich hinter einer vorgeschalteten Zugangskontrolle (Cloudflare Access).
- **Geheimnisse** (Datenbank, Paperless-Token, CalDAV-Passwort, API-Schlüssel) gehören in Umgebungsvariablen, nie ins Repository. Das Repository enthält keine echten Zugangsdaten und keine echten Vertragsdaten.

## Unterstützte Version

Unterstützt wird nur der aktuelle Stand des Branches `main`. Ältere Stände bekommen keine Korrekturen.

## Sicherheitslücke melden

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue.

Nutze stattdessen die private Meldung von GitHub: im Repository unter **Security → Report a vulnerability**. Beschreibe, was passiert, wie man es nachstellt und welche Auswirkung du erwartest. Bitte nutze dafür eine eigene Testinstallation mit dem Demo-Haushalt, nicht fremde Installationen.

Relevant sind zum Beispiel:

- Umgehen des Zweitfaktors, der Sperre nach Fehlversuchen oder der Sitzungsprüfung
- Zugriff auf Verträge eines anderen Haushalts oder auf private Verträge ohne Berechtigung
- Einschleusen von Code (XSS) über Vertragsfelder, importierte CSV-Dateien (Kontoabgleich, Wallos) oder Dokumenttexte
- Wege, auf denen Vertragsdaten ungewollt an externe Dienste gehen (z. B. beim KI-Auslesen oder Tarifvergleich)

Das ist ein privates Projekt: Ich melde mich in der Regel innerhalb von etwa einer Woche, behebe bestätigte Lücken so bald wie möglich und nenne dich auf Wunsch im Pull Request.
