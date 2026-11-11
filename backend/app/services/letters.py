"""Render letters as PDF (DIN 5008, form B: address window for a DL window envelope)."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Frame, Paragraph, Spacer

from app.domain.cancellation import Letter

LEFT = 25 * mm
RIGHT = 20 * mm
WIDTH, HEIGHT = A4

_BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=15, spaceAfter=8)


def render_letter(letter: Letter, compress: bool = True) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=1 if compress else 0)
    pdf.setTitle(letter.subject)
    pdf.setAuthor(letter.signature)

    # Sender block top right.
    pdf.setFont("Helvetica", 10)
    y = HEIGHT - 20 * mm
    for line in letter.sender_lines:
        pdf.drawRightString(WIDTH - RIGHT, y, line)
        y -= 4.5 * mm

    # Address window (form B: 45 mm from the top, 20 mm from the left, 85 x 45 mm).
    window_top = HEIGHT - 45 * mm
    pdf.setFont("Helvetica", 7)
    pdf.drawString(20 * mm + 5 * mm, window_top - 4 * mm, letter.sender_compact[:95])
    pdf.setFont("Helvetica", 11)
    y = window_top - 12 * mm
    for line in letter.recipient_lines[:6]:
        pdf.drawString(20 * mm + 5 * mm, y, line)
        y -= 5 * mm

    # Place and date, subject, references.
    pdf.setFont("Helvetica", 11)
    pdf.drawRightString(WIDTH - RIGHT, HEIGHT - 98 * mm, letter.place_date)
    pdf.setFont("Helvetica-Bold", 11)
    y = HEIGHT - 108 * mm
    pdf.drawString(LEFT, y, letter.subject)
    pdf.setFont("Helvetica", 11)
    for line in letter.reference_lines:
        y -= 5.5 * mm
        pdf.drawString(LEFT, y, line)

    # Text with automatic line breaks.
    story = [Paragraph(escape(letter.salutation), _BODY), Spacer(0, 2 * mm)]
    story += [Paragraph(escape(p), _BODY) for p in letter.paragraphs]
    story += [
        Spacer(0, 4 * mm),
        Paragraph(escape(letter.closing), _BODY),
        Spacer(0, 14 * mm),
        Paragraph(escape(letter.signature), _BODY),
    ]
    top = y - 10 * mm
    pad = dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    frame = Frame(LEFT, 25 * mm, WIDTH - LEFT - RIGHT, top - 25 * mm, **pad)
    frame.addFromList(story, pdf)
    if story:  # text longer than one page: continue on the next
        pdf.showPage()
        Frame(LEFT, 25 * mm, WIDTH - LEFT - RIGHT, HEIGHT - 45 * mm, **pad).addFromList(story, pdf)

    # Folding marks (DIN 5008) help folding the letter for the window envelope.
    pdf.setLineWidth(0.3)
    for mark in (105 * mm, 210 * mm):
        pdf.line(4 * mm, HEIGHT - mark, 8 * mm, HEIGHT - mark)
    pdf.save()
    return buffer.getvalue()
