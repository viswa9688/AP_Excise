"""Build the u-FIR as a PDF or Word file. The file is not stored."""

from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.drafts.export import _font_name, _markup, _register, _scripts

BLANK = "____________________"
WATERMARK = "Generated from reviewed case records. Check every entry before signing."


def export_fir(form: dict, file_format: str) -> tuple[bytes, str, str]:
    stem = f"FIR-{_safe(form.get('fir_number') or 'case')}"
    if file_format == "docx":
        return (
            _docx(form),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{stem}.docx",
        )
    return _pdf(form), "application/pdf", f"{stem}.pdf"


def _pdf(form: dict) -> bytes:
    _register()
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"FIR {form.get('fir_number') or ''}",
    )
    title = ParagraphStyle(
        "title", fontName="NotoSans", fontSize=15, leading=19, alignment=TA_CENTER
    )
    small = ParagraphStyle(
        "small", fontName="NotoSans", fontSize=9, leading=12, alignment=TA_CENTER
    )
    heading = ParagraphStyle("heading", fontName="NotoSans", fontSize=10.5, leading=14)
    cell = ParagraphStyle("cell", fontName="NotoSansTelugu", fontSize=9.5, leading=12.5)
    hint = ParagraphStyle("hint", parent=cell, textColor=colors.HexColor("#555555"), fontSize=8.5)
    story = [
        Paragraph(_markup(form["title"]), title),
        Paragraph(_markup(form["subtitle"]), small),
        Spacer(1, 2 * mm),
        Paragraph(_markup(WATERMARK), small),
        Spacer(1, 4 * mm),
    ]
    for item in form["items"]:
        story.append(Paragraph(_markup(f"{item['number']}. {item['heading']}"), heading))
        rows = []
        for line in item["lines"]:
            value = line["value"] or BLANK
            body = [Paragraph(_markup(value), cell)]
            if line.get("hint") and not line["value"]:
                body.append(Paragraph(_markup(line["hint"]), hint))
            rows.append([Paragraph(_markup(line["label"]), cell), body])
        table = Table(rows, colWidths=[58 * mm, None])
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa3b2")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f4f7")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.extend([Spacer(1, 1.5 * mm), table, Spacer(1, 3.5 * mm)])
    for text in form["closing"]:
        story.append(Paragraph(_markup(text), cell))
    story.append(Spacer(1, 10 * mm))
    for text in form["signatures"]:
        story.append(Paragraph(_markup(f"{text}: {BLANK}"), cell))
        story.append(Spacer(1, 6 * mm))
    document.build(story)
    return buffer.getvalue()


def _docx(form: dict) -> bytes:
    document = Document()
    document.styles["Normal"].font.size = Pt(10)
    for text, size in ((form["title"], 15), (form["subtitle"], 9), (WATERMARK, 9)):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _runs(paragraph, text, size=size, bold=size > 10)
    for item in form["items"]:
        heading = document.add_paragraph()
        _runs(heading, f"{item['number']}. {item['heading']}", bold=True)
        table = document.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        for line in item["lines"]:
            cells = table.add_row().cells
            _runs(cells[0].paragraphs[0], line["label"])
            _runs(cells[1].paragraphs[0], line["value"] or BLANK)
            if line.get("hint") and not line["value"]:
                _runs(cells[1].add_paragraph(), line["hint"], size=8)
    for text in form["closing"]:
        _runs(document.add_paragraph(), text)
    for text in form["signatures"]:
        _runs(document.add_paragraph(), f"{text}: {BLANK}")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _runs(paragraph, text: str, *, size: float | None = None, bold: bool = False) -> None:
    for telugu, chunk in _scripts(text):
        run = paragraph.add_run(chunk)
        name = "Noto Sans Telugu" if telugu else "Noto Sans"
        run.font.name = name
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        _font_name(run._element, name)


def _safe(value: str) -> str:
    return "".join(char if char.isalnum() or char in "-_" else "-" for char in value)
