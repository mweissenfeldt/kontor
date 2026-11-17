"""Emergency overview as PDF (app/domain/emergency.py); A4, for the paper folder."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.domain.digest import money
from app.domain.emergency import Group, details

# Embedded font (ships with reportlab): the standard Helvetica is replaced by each
# viewer's own font, and some draw the euro sign wider than its metric.
pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
pdfmetrics.registerFont(TTFont("Vera-Bold", "VeraBd.ttf"))

_INK = colors.HexColor("#16232B")
_MUTED = colors.HexColor("#5D6B72")
_LINE = colors.HexColor("#E2E8E6")
_ACCENT = colors.HexColor("#0E6F7C")

TITLE = ParagraphStyle("title", fontName="Vera-Bold", fontSize=17, leading=22, textColor=_INK)
META = ParagraphStyle("meta", fontName="Vera", fontSize=9, leading=12, textColor=_MUTED)
H2 = ParagraphStyle(
    "h2", fontName="Vera-Bold", fontSize=13, leading=17, textColor=_ACCENT, spaceBefore=10
)
H3 = ParagraphStyle("h3", fontName="Vera-Bold", fontSize=10.5, leading=14, textColor=_INK)
BODY = ParagraphStyle("body", fontName="Vera", fontSize=9, leading=12.5, textColor=_INK)
LABEL = ParagraphStyle("label", parent=BODY, textColor=_MUTED)


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def render(
    household: str,
    author: str,
    today: date,
    notes: str | None,
    groups: list[Group],
    links: list[tuple[str, str]],
) -> bytes:
    buffer = io.BytesIO()
    stand = today.strftime("%d.%m.%Y")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Vera", 8)
        canvas.setFillColor(_MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"Notfall-Übersicht {household} · Stand {stand}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Seite {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"Notfall-Übersicht {household}",
        author=author,
    )
    story = [
        _p(f"Notfall-Übersicht – {household}", TITLE),
        Spacer(0, 2 * mm),
        _p(
            f"Stand {stand}, erstellt von {author} aus Kontor. Enthält keine Passwörter. "
            "Bitte nach größeren Änderungen neu ausdrucken.",
            META,
        ),
        _p("Hinweise für den Notfall", H2),
        _p(
            notes.strip()
            if notes and notes.strip()
            else "Noch keine Hinweise hinterlegt (in Kontor unter Stammdaten → Notfall).",
            BODY,
        ),
    ]
    if links:
        story.append(_p("Wo die Daten liegen", H2))
        story.append(_table([(label, value) for label, value in links]))

    total = sum((g.monthly for g in groups), Decimal(0))
    story.append(_p("Verträge", H2))
    story.append(
        _p(
            f"{sum(len(g.entries) for g in groups)} laufende oder gekündigte Verträge, "
            f"zusammen etwa {money(total)} im Monat.",
            META,
        )
    )
    for g in groups:
        story.append(_p(f"{g.name} – etwa {money(g.monthly)} im Monat", H2))
        for e in g.entries:
            story.append(KeepTogether([_p(e.title, H3), _table(details(e)), Spacer(0, 3 * mm)]))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _table(rows: list[tuple[str, str]]) -> Table:
    table = Table(
        [[_p(label, LABEL), _p(value, BODY)] for label, value in rows],
        colWidths=[34 * mm, None],
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ("LINEBELOW", (0, -1), (-1, -1), 0.5, _LINE),
            ]
        )
    )
    return table
