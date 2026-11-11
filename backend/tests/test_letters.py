from datetime import date

from app.domain.cancellation import build_letter
from app.services.letters import render_letter


def test_renders_pdf_with_letter_text():
    letter = build_letter(
        sender_name="Marco Weissenfeldt",
        sender_address="Bocksberg 20b\n22395 Hamburg",
        recipient_name="Stadtwerke Süd",
        recipient_address="Postfach 1\n80331 München",
        contract_title="Strom",
        contract_number="4711",
        customer_number=None,
        cancel_to=date(2027, 1, 31),
        today=date(2026, 11, 11),
    )
    pdf = render_letter(letter, compress=False)
    assert pdf.startswith(b"%PDF")
    assert b"Vertragsnummer: 4711" in pdf
    assert b"Hamburg, 11.11.2026" in pdf
    # Umlauts are written as WinAnsi octal escapes (ü = \\374).
    assert b"K\\374ndigung: Strom" in pdf
