"""Build a Word or PDF file for one draft version. The file is not stored."""

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.drafts.fill import BLANK_INSTRUCTION, OFFICER_LINE

FONTS = Path(__file__).resolve().parent / "fonts"
TITLES = {
    "case": "Case and station",
    "dates": "Dates",
    "accused": "Accused particulars",
    "vehicles": "Vehicles",
    "seizures": "Seizures",
    "complainant": "Complainant and officer",
    "facts": "Facts of the case",
    "sections": "Accepted sections",
    "documents": "Documents relied on",
    "conclusion": "Investigation conclusion",
    "prayer": "Prayer",
    "charge": "Charge decision",
    "witnesses": "Witnesses",
    "timeline": "Case diary",
}
_registered = False


def export_bytes(draft: dict, file_format: str) -> tuple[bytes, str, str]:
    lines = document_lines(draft)
    stem = f"{draft['kind']}-v{draft['version']}"
    if file_format == "docx":
        return _docx(lines), (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ), f"{stem}.docx"
    return _pdf(lines), "application/pdf", f"{stem}.pdf"


def document_lines(draft: dict) -> list[tuple[str, str]]:
    """Heading and body lines. kind is 'h' or 'p'."""
    lines: list[tuple[str, str]] = []
    if draft.get("status") != "approved":
        lines.append(("p", "DRAFT"))
    if draft.get("stale"):
        lines.append(("p", "OUT OF DATE"))
    lines.append(("p", "Format to be confirmed"))
    lines.append(("p", f"Template {draft.get('template_id')} {draft.get('template_version')}"))
    if draft.get("status") == "approved" and draft.get("approved_by"):
        when = draft.get("approved_at")
        shown = when.isoformat() if hasattr(when, "isoformat") else str(when or "")
        lines.append(("p", f"Approved by {draft['approved_by']} on {shown}"))
    for block in draft.get("blocks") or []:
        title = TITLES.get(block["id"], block["id"])
        if str(block["id"]).startswith("timeline-"):
            title = "Diary entry"
        if str(block["id"]).startswith("officer-"):
            title = "Officer entry"
        lines.append(("h", title))
        body = (block.get("text") or "").strip() or (block.get("instruction") or BLANK_INSTRUCTION)
        lines.append(("p", body))
        if block.get("origin") == "officer-edited":
            lines.append(("p", OFFICER_LINE))
        if block.get("origin") == "officer":
            lines.append(("p", "Officer-written. Not checked against the facts."))
        if block.get("recheck"):
            lines.append(("p", "Re-check, facts changed."))
            fresh = (block.get("fresh_text") or "").strip()
            if fresh:
                lines.append(("p", f"Current facts read: {fresh}"))
    lines.append(("h", "Sources"))
    relied = []
    documents = next(
        (block for block in draft.get("blocks") or [] if block["id"] == "documents"),
        None,
    )
    for item in (documents or {}).get("values") or []:
        if str(item.get("value") or "").endswith("|True"):
            relied.append(str(item["value"]).split("|", 1)[0])
    listed = ", ".join(relied) if relied else "none recorded"
    lines.append(("p", f"Documents relied on: {listed}"))
    lines.append(("p", "This draft is machine-assisted and must be checked."))
    return lines


def extract_text(payload: bytes, file_format: str) -> str:
    if file_format == "pdf":
        reader = PdfReader(BytesIO(payload))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    document = Document(BytesIO(payload))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _docx(lines: list[tuple[str, str]]) -> bytes:
    document = Document()
    document.styles["Normal"].font.name = "Noto Sans Telugu"
    for kind, text in lines:
        if kind == "h":
            paragraph = document.add_heading("", level=1)
        else:
            paragraph = document.add_paragraph()
        for telugu, chunk in _scripts(text):
            run = paragraph.add_run(chunk)
            name = "Noto Sans Telugu" if telugu else "Noto Sans"
            run.font.name = name
            _font_name(run._element, name)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _font_name(element, name: str) -> None:
    r_pr = element.get_or_add_rPr()
    fonts = r_pr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = r_pr.makeelement(qn("w:rFonts"), {})
        r_pr.append(fonts)
    fonts.set(qn("w:ascii"), name)
    fonts.set(qn("w:hAnsi"), name)
    fonts.set(qn("w:cs"), name)
    fonts.set(qn("w:eastAsia"), name)


def _pdf(lines: list[tuple[str, str]]) -> bytes:
    _register()
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm)
    body = ParagraphStyle("body", fontName="NotoSansTelugu", fontSize=11, leading=15)
    heading = ParagraphStyle("heading", fontName="NotoSans", fontSize=14, leading=18, spaceBefore=8)
    story = []
    for kind, text in lines:
        style = heading if kind == "h" else body
        story.append(Paragraph(_markup(text), style))
        story.append(Spacer(1, 2 * mm))
    document.build(story)
    return buffer.getvalue()


def _scripts(text: str):
    parts: list[tuple[bool, str]] = []
    buffer = ""
    telugu = False
    for char in text:
        is_telugu = "\u0c00" <= char <= "\u0c7f"
        if buffer and is_telugu != telugu:
            parts.append((telugu, buffer))
            buffer = ""
        if not buffer:
            telugu = is_telugu
        buffer += char
    if buffer:
        parts.append((telugu, buffer))
    return parts


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _markup(text: str) -> str:
    chunks = []
    for telugu, chunk in _scripts(text):
        font = "NotoSansTelugu" if telugu else "NotoSans"
        chunks.append(f'<font name="{font}">{_escape(chunk)}</font>')
    return "".join(chunks) or " "


def _register() -> None:
    global _registered
    if _registered:
        return
    pdfmetrics.registerFont(TTFont("NotoSans", str(FONTS / "NotoSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("NotoSansTelugu", str(FONTS / "NotoSansTelugu-Regular.ttf")))
    _registered = True
