"""Reading contract data from document text (SPEC.md: "Upload und KI-Auslesen").

Pure functions around the language model call:

- `targets_for` lists the fields to read: the general contract fields plus the
  type-specific fields of the contract type.
- `select_text` cuts long documents down to the passages that carry data, so a
  small local model with a short context window still sees them.
- `response_schema` / `build_prompt` describe the request; every field comes
  back as {value, source_text, confidence}.
- `parse_response` normalises German notation (17.02.2022, 497,71 EUR, 48 Monate)
  and lowers the confidence when the quoted source is not in the document.
- `compare` puts the suggestion next to what Kontor has stored.

The model never writes to a contract; the user confirms each field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from app.domain.custom_fields import FieldDefinition, FieldType

PROMPT_VERSION = "2026-11-17.2"
CUSTOM_PREFIX = "custom_fields."
DUE_KEY = "payment_due_date"
PROVIDER_PREFIX = "provider."

# Confidence is capped at this value when the quoted source cannot be found.
UNVERIFIED_CONFIDENCE = 0.3


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    type: FieldType
    hint: str
    options: tuple[str, ...] = ()


BASE_TARGETS: tuple[Target, ...] = (
    Target(
        "provider_name", "Anbieter", FieldType.TEXT, "Vertragspartner, der die Leistung erbringt"
    ),
    Target(
        "contract_number",
        "Vertragsnummer",
        FieldType.TEXT,
        "Vertrags-, Policen- oder Versicherungsscheinnummer",
    ),
    Target("customer_number", "Kundennummer", FieldType.TEXT, "Kundennummer beim Anbieter"),
    Target(
        "contract_date",
        "Vertragsdatum",
        FieldType.DATE,
        "Datum, an dem der Vertrag geschlossen oder ausgestellt wurde",
    ),
    Target(
        "start_date",
        "Vertragsbeginn",
        FieldType.DATE,
        "Beginn der Laufzeit bzw. des Versicherungsschutzes",
    ),
    Target(
        "min_term_months",
        "Mindestlaufzeit",
        FieldType.NUMBER,
        "Mindest- oder Erstlaufzeit in Monaten",
    ),
    Target(
        "renewal_months",
        "Verlängerung",
        FieldType.NUMBER,
        "Monate, um die sich der Vertrag ohne Kündigung verlängert; "
        "leer bei unbefristet oder ohne Verlängerung",
    ),
    Target(
        "notice_amount",
        "Kündigungsfrist",
        FieldType.NUMBER,
        "Zahl der Kündigungsfrist, z. B. 3 bei „3 Monate“",
    ),
    Target(
        "notice_unit",
        "Fristeinheit",
        FieldType.SELECT,
        "Einheit der Kündigungsfrist",
        ("days", "weeks", "months"),
    ),
    Target(
        "payment_frequency_months",
        "Zahlungsweise",
        FieldType.NUMBER,
        "Abstand der Zahlungen in Monaten: 1 monatlich, 3 vierteljährlich, 12 jährlich",
    ),
    Target(
        DUE_KEY,
        "Fällig am",
        FieldType.DATE,
        "Tag, an dem eine Zahlung fällig ist, z. B. Hauptfälligkeit „01.03.“ oder "
        "„erste Rate am 15.04.2023“; bei monatlicher Zahlung leer lassen, "
        "wenn kein Tag genannt ist",
    ),
    Target(
        "payment_method",
        "Zahlungsweg",
        FieldType.TEXT,
        "z. B. Lastschrift (SEPA), Überweisung, Kreditkarte",
    ),
    Target("mandate_reference", "Mandatsreferenz", FieldType.TEXT, "SEPA-Mandatsreferenz"),
    Target(
        "price_amount",
        "Betrag",
        FieldType.MONEY,
        "regelmäßiger Beitrag, Rate oder Abschlag in Euro inkl. MwSt. je Zahlung",
    ),
)

# Provider master data (Stammdaten); the keys after the prefix are Provider columns.
# Read in a pass of their own: a small model given all fields at once drops some
# contract fields (start, due date) it finds reliably otherwise.
PROVIDER_TARGETS: tuple[Target, ...] = (
    Target(
        PROVIDER_PREFIX + "address",
        "Anschrift des Anbieters",
        FieldType.TEXT,
        "Postanschrift des Anbieters (Name, Straße oder Postfach, PLZ, Ort); "
        "nicht die Anschrift des Kunden",
    ),
    Target(
        PROVIDER_PREFIX + "cancellation_address",
        "Kündigungsanschrift",
        FieldType.TEXT,
        "Anschrift für Kündigungen, nur wenn das Dokument eine eigene nennt",
    ),
    Target(
        PROVIDER_PREFIX + "email",
        "E-Mail des Anbieters",
        FieldType.TEXT,
        "E-Mail-Adresse des Anbieters für Kontakt oder Kündigung",
    ),
    Target(PROVIDER_PREFIX + "phone", "Telefon des Anbieters", FieldType.TEXT, "Servicenummer"),
    Target(
        PROVIDER_PREFIX + "portal_url",
        "Kundenportal",
        FieldType.TEXT,
        "Web-Adresse des Kundenportals oder der Website des Anbieters",
    ),
    Target(
        PROVIDER_PREFIX + "creditor_id",
        "Gläubiger-ID",
        FieldType.TEXT,
        "Gläubiger-Identifikationsnummer für SEPA-Lastschriften (beginnt mit DE und enthält ZZZ); "
        "leer lassen, wenn keine im Text steht",
    ),
    Target(
        PROVIDER_PREFIX + "iban",
        "IBAN des Anbieters",
        FieldType.TEXT,
        "Konto des Anbieters für Überweisungen; nicht das Konto des Kunden, von dem abgebucht wird",
    ),
)

_UNIT_WORDS = {
    "tag": "days",
    "tage": "days",
    "tagen": "days",
    "days": "days",
    "woche": "weeks",
    "wochen": "weeks",
    "weeks": "weeks",
    "monat": "months",
    "monate": "months",
    "monaten": "months",
    "months": "months",
}
_MONTHS_PER_WORD = {
    "monatlich": 1,
    "vierteljährlich": 3,
    "quartalsweise": 3,
    "halbjährlich": 6,
    "jährlich": 12,
    "pro jahr": 12,
    "zweimonatlich": 2,
}

# Words that mark passages with contract data; used to pick text for small models.
_KEYWORDS = (
    "vertrag",
    "nummer",
    "beginn",
    "laufzeit",
    "kündig",
    "frist",
    "beitrag",
    "rate",
    "eur",
    "€",
    "zahlung",
    "lastschrift",
    "mandat",
    "versicherungsschein",
    "police",
    "kunde",
    "abschlag",
    "preis",
    "monat",
    "jahr",
    "datum",
    "verläng",
    "fällig",
    "iban",
    "gläubiger",
    "@",
    "telefon",
    "www",
    "postfach",
    "anschrift",
)


def targets_for(field_definitions: list[dict] | None) -> list[Target]:
    """General fields, the type-specific fields of the contract type, provider fields."""
    targets = list(BASE_TARGETS)
    for raw in field_definitions or []:
        definition = FieldDefinition.from_json(raw)
        if definition.type == FieldType.BOOL:
            field_type, options = FieldType.SELECT, ("ja", "nein")
        else:
            field_type, options = definition.type, definition.options
        hint = definition.label + (f" ({definition.unit})" if definition.unit else "")
        targets.append(
            Target(CUSTOM_PREFIX + definition.key, definition.label, field_type, hint, options)
        )
    return targets + list(PROVIDER_TARGETS)


def is_provider(target: Target) -> bool:
    return target.key.startswith(PROVIDER_PREFIX)


# --- text selection ---------------------------------------------------------------


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def select_text(text: str, budget: int) -> str:
    """The document as is if it fits, else its start plus the richest passages.

    Paragraphs keep their original order, so the model still reads the
    document top to bottom.
    """
    if len(text) <= budget:
        return text
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    head_budget = budget // 5
    chosen: set[int] = set()
    used = 0
    for i, p in enumerate(paragraphs):
        if used + len(p) > head_budget:
            break
        chosen.add(i)
        used += len(p) + 2

    def score(p: str) -> float:
        low = p.lower()
        hits = sum(low.count(k) for k in _KEYWORDS)
        digits = sum(c.isdigit() for c in p)
        return (hits * 3 + digits) / (len(p) ** 0.5 + 1)

    ranked = sorted(
        (i for i in range(len(paragraphs)) if i not in chosen),
        key=lambda i: score(paragraphs[i]),
        reverse=True,
    )
    for i in ranked:
        size = len(paragraphs[i]) + 2
        if used + size > budget:
            continue
        chosen.add(i)
        used += size
    return "\n\n".join(paragraphs[i] for i in sorted(chosen))


# --- request ------------------------------------------------------------------------


def response_schema(targets: list[Target]) -> dict:
    field = {
        "type": "object",
        "properties": {
            "value": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "source_text": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "confidence": {"type": "number"},
        },
        "required": ["value", "source_text", "confidence"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {t.key: field for t in targets},
        "required": [t.key for t in targets],
        "additionalProperties": False,
    }


SYSTEM_PROMPT = "\n".join(
    (
        "Du liest Vertragsdaten aus deutschen Vertragsdokumenten (Text aus der Texterkennung).",
        "Antworte nur mit JSON nach dem vorgegebenen Schema. Für jedes Feld:",
        "- value: der Wert, oder null, wenn er im Text nicht steht. Nicht raten, nichts berechnen.",
        "- source_text: die Stelle im Text, wörtlich und kurz (höchstens 200 Zeichen), "
        "aus der der Wert stammt; null, wenn value null ist.",
        "- confidence: 0 bis 1, wie sicher der Wert genau dieses Feld meint.",
        "Formate: Datum als JJJJ-MM-TT, Beträge als Zahl mit Punkt (497.71), "
        "Anzahlen als ganze Zahl.",
        "Gibt es mehrere Beträge, nimm den regelmäßigen Betrag je Zahlung inklusive Steuer, "
        "keine Einmalzahlung.",
        "Ein Datum nur dann setzen, wenn der Text es ausdrücklich für dieses Feld nennt; "
        "das Vertragsdatum nicht für andere Datumsfelder wiederholen.",
    )
)


def build_prompt(targets: list[Target], text: str, contract_type: str | None = None) -> str:
    lines = [f"- {t.key}: {t.label} – {t.hint}" for t in targets]
    for t in targets:
        if t.options:
            lines.append(f"  Erlaubte Werte für {t.key}: {', '.join(t.options)}")
    kind = f"Vertragsart laut Kontor: {contract_type}\n\n" if contract_type else ""
    return f"{kind}Felder:\n" + "\n".join(lines) + "\n\nDokument:\n<<<\n" + text.strip() + "\n>>>"


# --- response -----------------------------------------------------------------------


@dataclass(frozen=True)
class Suggestion:
    key: str
    label: str
    value: str | int | None
    raw_value: str | None
    source_text: str | None
    confidence: float
    verified: bool
    note: str | None = None  # why the value is doubtful, shown next to it

    def to_json(self) -> dict:
        return {
            "value": self.value,
            "raw_value": self.raw_value,
            "source_text": self.source_text,
            "confidence": round(self.confidence, 3),
            "verified": self.verified,
            "note": self.note,
        }


def parse_date(raw: str) -> str | None:
    raw = raw.strip()
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        pass
    m = re.search(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{2,4})", raw)
    if not m:
        return None
    day, month, year = (int(g) for g in m.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _day_month(raw: str) -> tuple[int, int] | None:
    """Day and month of a date written without year ("01.03." or "1.3.")."""
    m = re.search(r"(?<![\d.])(\d{1,2})\.\s?(\d{1,2})\.(?!\s?\d)", raw)
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))
    return (day, month) if 1 <= month <= 12 and 1 <= day <= 31 else None


def _due_without_year(raw: str, reference_year: int) -> str | None:
    found = _day_month(raw)
    if found is None:
        return None
    day, month = found
    try:
        return date(reference_year, month, day).isoformat()
    except ValueError:
        return None


_MONTHLY_DAY = re.compile(r"(?<![\d.])(\d{1,2})\.?\s+(?:eines|jedes|des)\s+(?:kalender)?monats")


def _monthly_day(quote: str | None) -> int | None:
    """Day of a monthly due date ("zum 15. eines Monats")."""
    m = _MONTHLY_DAY.search((quote or "").lower())
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= 28 else None


def _reference_date(targets: list[Target], data: dict) -> date:
    """Anchor for a due date given without year: contract start, else contract date, else now."""
    keys = {t.key for t in targets}
    for key in ("start_date", "contract_date"):
        item = data.get(key)
        raw = item.get("value") if isinstance(item, dict) else item
        if key in keys and raw and (parsed := parse_date(str(raw))):
            return date.fromisoformat(parsed)
    return date.today()


# --- provider master data ---------------------------------------------------------

CHECK_DIGITS_WRONG = "Prüfziffer stimmt nicht"
IBAN_REVIEW = "Prüfen: Konto des Anbieters, nicht dein eigenes?"
# An IBAN in a contract is often the customer's own account (direct debit from …).
IBAN_MAX_CONFIDENCE = 0.5
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _mod97(text: str) -> int:
    return int("".join(str(int(c, 36)) for c in text)) % 97


def iban_valid(iban: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        return False
    return _mod97(iban[4:] + iban[:4]) == 1


def creditor_id_valid(creditor_id: str) -> bool:
    """SEPA creditor identifier: country, check digits, business code, national id."""
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{3}[A-Z0-9]{1,28}", creditor_id):
        return False
    return _mod97(creditor_id[7:] + creditor_id[:4]) == 1


def normalise_provider(key: str, value: str) -> str | None:
    field = key.removeprefix(PROVIDER_PREFIX)
    if field in ("iban", "creditor_id"):
        return re.sub(r"\s", "", value).upper() or None
    if field == "email":
        m = _EMAIL.search(value)
        return m.group(0).lower() if m else None
    if field == "portal_url":
        url = value.strip().rstrip(".,;")
        if " " in url or "." not in url:
            return None
        return url if re.match(r"https?://", url) else "https://" + url
    return value.strip() or None


LOOKS_LIKE_IBAN = "Sieht aus wie eine IBAN, nicht wie eine Mandatsreferenz"


def _looks_like_iban(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", re.sub(r"\s", "", value).upper()))


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def provider_problem(key: str, value: str, quote: str | None) -> tuple[str, float] | None:
    """(note, highest confidence) for a doubtful provider value, or None."""
    field = key.removeprefix(PROVIDER_PREFIX)
    if field not in ("iban", "creditor_id"):
        return None
    if quote and _alnum(value) not in _alnum(quote):
        return VALUE_NOT_IN_QUOTE, UNVERIFIED_CONFIDENCE
    valid = iban_valid(value) if field == "iban" else creditor_id_valid(value)
    if not valid:
        return CHECK_DIGITS_WRONG, UNVERIFIED_CONFIDENCE
    if field == "iban":
        return IBAN_REVIEW, IBAN_MAX_CONFIDENCE
    return None


def parse_money(raw: str) -> str | None:
    m = re.search(r"-?\d[\d.,]*", raw.replace(" ", ""))
    if not m:
        return None
    number = m.group(0).rstrip(".,")
    if "," in number and "." in number:
        # German 1.234,56 or English 1,234.56: the later separator is the decimal one.
        if number.rfind(",") > number.rfind("."):
            number = number.replace(".", "").replace(",", ".")
        else:
            number = number.replace(",", "")
    elif "," in number:
        number = number.replace(",", ".")
    elif number.count(".") == 1 and len(number.split(".")[1]) == 3:
        number = number.replace(".", "")  # 1.234 = thousands
    try:
        return str(Decimal(number).quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


def frequency_from_words(text: str) -> int | None:
    """Months between payments named in words ("monatlich", "vierteljährlich" …)."""
    low = text.lower()
    # Longest first: "vierteljährlich" before "jährlich", "zweimonatlich" before "monatlich".
    for word in sorted(_MONTHS_PER_WORD, key=len, reverse=True):
        if word in low:
            return _MONTHS_PER_WORD[word]
    return None


def parse_number(raw: str, key: str) -> int | float | None:
    low = raw.strip().lower()
    if key == "payment_frequency_months" and (months := frequency_from_words(low)):
        return months
    m = re.search(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?", low)
    if not m:
        return None
    digits = m.group(0)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", digits):
        digits = digits.replace(".", "")  # German thousands separator: 50.000
    number = float(digits.replace(",", "."))
    if key in ("min_term_months", "renewal_months") and re.search(r"jahr", low):
        number *= 12
    return int(number) if number.is_integer() else number


def parse_value(target: Target, raw: object) -> str | int | float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in ("null", "none", "-", "n/a", "unbekannt"):
        return None
    match target.type:
        case FieldType.DATE:
            return parse_date(text)
        case FieldType.MONEY:
            return parse_money(text)
        case FieldType.NUMBER:
            return parse_number(text, target.key)
        case FieldType.SELECT:
            low = text.lower()
            if target.key == "notice_unit":
                for word, unit in _UNIT_WORDS.items():
                    if word in low.split() or low == word:
                        return unit
            for option in target.options:
                if option.lower() == low:
                    return option
            return None
        case _:
            return text[:200]


def _found_in(source: str | None, document: str) -> bool:
    if not source:
        return False
    needle = _squash(source)
    if len(needle) < 3:
        return False
    hay = _squash(document)
    if needle in hay:
        return True
    # OCR and models both shuffle whitespace and punctuation; compare alphanumerics.
    strip = lambda s: re.sub(r"[^0-9a-zäöüß]", "", s)  # noqa: E731
    return strip(needle) in strip(hay)


def parse_response(targets: list[Target], data: dict, document: str) -> list[Suggestion]:
    result = []
    for target in targets:
        item = data.get(target.key) or {}
        if not isinstance(item, dict):
            item = {"value": item}
        raw = item.get("value")
        value = parse_value(target, raw)
        if target.key == DUE_KEY and value is None and raw:
            # "Hauptfälligkeit 01.03." has no year; any year of the cycle anchors the plan.
            reference = _reference_date(targets, data)
            value = _due_without_year(str(raw), reference.year)
            if value is None and (day := _monthly_day(item.get("source_text"))):
                value = date(reference.year, reference.month, day).isoformat()
        if target.key.startswith(PROVIDER_PREFIX) and value is not None:
            value = normalise_provider(target.key, str(value))
        quote = item.get("source_text")
        if target.key == "payment_frequency_months" and quote:
            # Small models mix up "12" and "monatlich"; the quoted words are the evidence.
            value = frequency_from_words(str(quote)) or value
        source = item.get("source_text")
        source = str(source)[:300] if source else None
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence") or 0)))
        except (TypeError, ValueError):
            confidence = 0.0
        verified = _found_in(source, document)
        note = None
        if value is None:
            confidence = 0.0
        elif not verified:
            confidence = min(confidence, UNVERIFIED_CONFIDENCE)
        elif (problem := quote_problem(target, value, source)) is not None:
            confidence = min(confidence, UNVERIFIED_CONFIDENCE)
            note = problem
        elif target.key == "mandate_reference" and _looks_like_iban(str(value)):
            confidence = min(confidence, UNVERIFIED_CONFIDENCE)
            note = LOOKS_LIKE_IBAN
        elif target.key.startswith(PROVIDER_PREFIX) and (
            flagged := provider_problem(target.key, str(value), source)
        ):
            note, cap = flagged
            confidence = min(confidence, cap)
        result.append(
            Suggestion(
                key=target.key,
                label=target.label,
                value=value,
                raw_value=None if raw is None else str(raw)[:200],
                source_text=source,
                confidence=confidence,
                verified=verified,
                note=note,
            )
        )
    return check_dates(targets, result)


VALUE_NOT_IN_QUOTE = "Wert steht nicht in der Fundstelle"
NAME_NOT_IN_QUOTE = "Feldname steht nicht in der Fundstelle"


def _dates_in(text: str) -> set[str]:
    found = {
        d
        for d in (
            parse_date(m.group(0)) for m in re.finditer(r"\d{1,2}\.\s?\d{1,2}\.\s?\d{2,4}", text)
        )
        if d
    }
    found |= set(re.findall(r"\d{4}-\d{2}-\d{2}", text))
    return found


def _amounts_in(text: str) -> set[str]:
    return {a for a in (parse_money(m.group(0)) for m in re.finditer(r"\d[\d.,]*\d|\d", text)) if a}


def quote_problem(target: Target, value: object, quote: str | None) -> str | None:
    """Why the quote does not back the value, or None.

    Dates and amounts must appear in the quote itself; otherwise the model has
    computed or borrowed them ("Laufzeit 48 Monate" → a date). Type-specific
    amounts also need their name in the quote, so "Gesamtbetrag" is not taken
    for "Restwert".
    """
    if not quote:
        return None
    if target.key == DUE_KEY:
        due = date.fromisoformat(str(value))
        if str(value) in _dates_in(quote) or _day_month(quote) == (due.day, due.month):
            return None
        if _monthly_day(quote) == due.day:
            return None
        return VALUE_NOT_IN_QUOTE
    if target.type == FieldType.DATE and str(value) not in _dates_in(quote):
        return VALUE_NOT_IN_QUOTE
    if target.type == FieldType.MONEY:
        if str(value) not in _amounts_in(quote):
            return VALUE_NOT_IN_QUOTE
        if target.key.startswith(CUSTOM_PREFIX):
            words = [w for w in re.findall(r"[a-zäöüß]{4,}", target.label.lower())]
            low = quote.lower()
            if words and not any(w[:5] in low for w in words):
                return NAME_NOT_IN_QUOTE
    return None


IMPLAUSIBLE_DATE = "Datum liegt nicht nach Vertragsdatum oder -beginn"


def check_dates(targets: list[Target], suggestions: list[Suggestion]) -> list[Suggestion]:
    """Type-specific dates (term end, return, expiry, "… bis") come after the contract.

    Small models like to repeat the contract date for every date field; the date
    is in the text, so the source check alone does not catch it.
    """
    by_key = {s.key: s for s in suggestions}
    references = [
        date.fromisoformat(str(by_key[k].value))
        for k in ("contract_date", "start_date")
        if k in by_key and by_key[k].value is not None
    ]
    if not references:
        return suggestions
    latest = max(references)
    custom_dates = {
        t.key for t in targets if t.key.startswith(CUSTOM_PREFIX) and t.type == FieldType.DATE
    }
    checked = []
    for s in suggestions:
        if s.key in custom_dates and s.value is not None:
            if date.fromisoformat(str(s.value)) <= latest:
                s = replace(
                    s, confidence=min(s.confidence, UNVERIFIED_CONFIDENCE), note=IMPLAUSIBLE_DATE
                )
        checked.append(s)
    return checked


def overall_confidence(suggestions: list[Suggestion]) -> float | None:
    found = [s.confidence for s in suggestions if s.value is not None]
    return sum(found) / len(found) if found else None


def needs_fallback(suggestions: list[Suggestion], threshold: float, min_fields: int = 3) -> bool:
    """True if the result is too thin or too unsure to show without a second opinion."""
    found = [s for s in suggestions if s.value is not None]
    if len(found) < min_fields:
        return True
    confidence = overall_confidence(suggestions)
    return confidence is None or confidence < threshold


# --- comparison ---------------------------------------------------------------------


class DiffStatus(StrEnum):
    SAME = "same"  # document and Kontor agree
    DIFFERS = "differs"  # both have a value, they disagree
    NEW = "new"  # only the document has a value
    ONLY_KONTOR = "only_kontor"  # only Kontor has a value
    EMPTY = "empty"  # neither has a value


@dataclass(frozen=True)
class FieldDiff:
    key: str
    label: str
    current: object
    suggestion: Suggestion
    status: DiffStatus


def _same(target: Target, a: object, b: object) -> bool:
    if target.type == FieldType.MONEY:
        return parse_money(str(a)) == parse_money(str(b))
    if target.type == FieldType.NUMBER:
        try:
            return float(str(a).replace(",", ".")) == float(str(b).replace(",", "."))
        except ValueError:
            return False
    if target.type == FieldType.DATE:
        return parse_date(str(a)) == parse_date(str(b))
    left, right = _squash(str(a)), _squash(str(b))
    if left == right:
        return True
    # Numbers: ignore spaces and separators ("5000 236 422" vs "5000236422").
    alnum = lambda s: re.sub(r"[^0-9a-zäöüß]", "", s)  # noqa: E731
    return alnum(left) == alnum(right) and bool(alnum(left))


def _same_due(a: object, b: object, every_months: int) -> bool:
    """Two due dates of the same payment cycle (01.03.2023 and 01.03.2026, yearly)."""
    left, right = parse_date(str(a)), parse_date(str(b))
    if left is None or right is None:
        return False
    x, y = date.fromisoformat(left), date.fromisoformat(right)
    months = (x.year - y.year) * 12 + x.month - y.month
    return x.day == y.day and months % max(every_months, 1) == 0


def compare(
    targets: list[Target], suggestions: list[Suggestion], current: dict[str, object]
) -> list[FieldDiff]:
    by_key = {s.key: s for s in suggestions}
    try:
        every = int(current.get("payment_frequency_months") or 12)
    except (TypeError, ValueError):
        every = 12
    diffs = []
    for target in targets:
        suggestion = by_key[target.key]
        stored = current.get(target.key)
        if isinstance(stored, str) and not stored.strip():
            stored = None
        if suggestion.value is None:
            status = DiffStatus.EMPTY if stored is None else DiffStatus.ONLY_KONTOR
        elif stored is None:
            status = DiffStatus.NEW
        elif (
            _same_due(stored, suggestion.value, every)
            if target.key == DUE_KEY
            else _same(target, stored, suggestion.value)
        ):
            status = DiffStatus.SAME
        else:
            status = DiffStatus.DIFFERS
        diffs.append(FieldDiff(target.key, target.label, stored, suggestion, status))
    return diffs


# --- new contracts from a document ------------------------------------------------

TYPE_KEY = "contract_type"


def classification_target(type_names: list[str]) -> Target:
    """Lets the model pick one of the household's contract types."""
    return Target(
        TYPE_KEY,
        "Vertragsart",
        FieldType.SELECT,
        "Art des Vertrags; genau einer der erlaubten Werte",
        tuple(type_names),
    )


def type_from(suggestions: list[Suggestion], types: dict[str, object]) -> object | None:
    """The chosen contract type (value of `types`) or None."""
    for s in suggestions:
        if s.key == TYPE_KEY and s.value is not None:
            return types.get(str(s.value))
    return None


def _name_parts(name: str) -> list[str]:
    return [p for p in re.split(r"[\s,]+", name.lower()) if len(p) > 1]


def match_person(text: str, names: list[str]) -> str | None:
    """Household member named in the document; first and last name must both appear.

    Requiring every part of the name keeps "Familie Weissenfeldt" from deciding
    between two people with the same last name. With several matches, the name
    found most often wins; a tie decides nothing.
    """
    low = text.lower()
    hits: dict[str, int] = {}
    for name in names:
        parts = _name_parts(name)
        if len(parts) < 2:
            continue
        if all(re.search(rf"\b{re.escape(p)}\b", low) for p in parts):
            hits[name] = min(len(re.findall(rf"\b{re.escape(p)}\b", low)) for p in parts)
    if not hits:
        return None
    ranked = sorted(hits.items(), key=lambda kv: kv[1], reverse=True)
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None
    return ranked[0][0]


def suggest_title(provider: str | None, type_name: str | None) -> str:
    parts = [p for p in (provider, type_name) if p]
    return " – ".join(parts) if parts else "Neuer Vertrag"
