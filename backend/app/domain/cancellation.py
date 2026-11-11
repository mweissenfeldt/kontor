"""Cancellation letter (SPEC.md, Stufe 2: "Kündigungsschreiben als PDF aus Vorlage").

Builds the content of a letter in the usual German form (DIN 5008 order:
sender, recipient, place and date, subject, references, salutation, text,
closing, name). Rendering to PDF lives in app/services/letters.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date


class LetterError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


@dataclass(frozen=True)
class Letter:
    sender_lines: list[str]
    recipient_lines: list[str]
    place_date: str
    subject: str
    reference_lines: list[str]
    salutation: str
    paragraphs: list[str]
    closing: str
    signature: str
    sender_compact: str = field(default="")  # one line above the address window


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def city_from(address: str) -> str | None:
    """Town from the last address line ("22395 Hamburg" → "Hamburg")."""
    lines = _lines(address.replace(",", "\n"))
    if not lines:
        return None
    match = re.match(r"^(?:[A-Z]{1,2}-)?\d{4,5}\s+(.+)$", lines[-1])
    return match.group(1).strip() if match else lines[-1]


def default_paragraphs(cancel_to: date | None, mandate_reference: str | None = None) -> list[str]:
    when = (
        f"fristgerecht zum {cancel_to:%d.%m.%Y}, hilfsweise zum nächstmöglichen Termin"
        if cancel_to
        else "fristgerecht zum nächstmöglichen Termin"
    )
    paragraphs = [
        f"hiermit kündige ich den oben genannten Vertrag {when}.",
        "Bitte bestätigen Sie mir den Eingang dieser Kündigung und das Vertragsende schriftlich.",
    ]
    if mandate_reference:
        paragraphs.append(
            f"Das SEPA-Lastschriftmandat (Mandatsreferenz {mandate_reference}) widerrufe ich "
            "zum Vertragsende."
        )
    return paragraphs


def build_letter(
    *,
    sender_name: str,
    sender_address: str,
    recipient_name: str,
    recipient_address: str,
    contract_title: str,
    contract_number: str | None,
    customer_number: str | None,
    cancel_to: date | None,
    today: date,
    mandate_reference: str | None = None,
    paragraphs: list[str] | None = None,
) -> Letter:
    errors = {}
    for key, value, label in (
        ("sender_name", sender_name, "Absender fehlt"),
        ("sender_address", sender_address, "Absenderanschrift fehlt"),
        ("recipient_name", recipient_name, "Empfänger fehlt"),
        ("recipient_address", recipient_address, "Anschrift des Anbieters fehlt"),
    ):
        if not (value or "").strip():
            errors[key] = label
    if errors:
        raise LetterError(errors)

    sender = [sender_name.strip(), *_lines(sender_address)]
    city = city_from(sender_address)
    references = []
    if contract_number:
        references.append(f"Vertragsnummer: {contract_number}")
    if customer_number:
        references.append(f"Kundennummer: {customer_number}")
    text = [p.strip() for p in paragraphs if p.strip()] if paragraphs else None
    return Letter(
        sender_lines=sender,
        recipient_lines=[recipient_name.strip(), *_lines(recipient_address)],
        place_date=f"{city}, {today:%d.%m.%Y}" if city else f"{today:%d.%m.%Y}",
        subject=f"Kündigung: {contract_title.strip()}",
        reference_lines=references,
        salutation="Sehr geehrte Damen und Herren,",
        paragraphs=text or default_paragraphs(cancel_to, mandate_reference),
        closing="Mit freundlichen Grüßen",
        signature=sender_name.strip(),
        sender_compact=" · ".join(sender),
    )
