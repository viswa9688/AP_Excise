"""Split an Act or Government Order into section-sized passages for search.

Each passage keeps its section or rule number, heading, and page, so an answer
can cite "Section 8-B, page 6". Long sections are cut into parts at paragraph
breaks. A document with no recognisable sections is cut into page windows.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

TARGET = 1400
LIMIT = 2200
_SECTION = re.compile(
    r"^\s*(?:\d{1,2}\[\s?)?[“\"']?(?P<num>\d{1,3}(?:\s?-?\s?[A-Z]{1,2})?)\.\s*"
    r"(?P<head>[A-Za-z(\"'‘“][^\n]{2,200}?)\s*"
    r"(?:\.?\s?[-–—_]{1,2}(?=\s|$|\()|:\s?-?|\.\s*-)\s*(?P<rest>.*)$"
)
_OPENING = re.compile(r"^\s*(?:\d{1,2}\[\s?)?[“\"']?\d{1,3}(?:\s?-?\s?[A-Z]{1,2})?\.\s*[A-Z]")
_FOOTNOTE = re.compile(
    r"^(subs|ins|lns|omitted|omit|added|rep|renumbered|substituted|inserted|the words|"
    r"the sub|the clause|the section|clause|section\s+\d|g\.o|from the|i\.-)",
    re.IGNORECASE,
)
_BY_ACT = re.compile(r"\bby (the )?act\b", re.IGNORECASE)
_SPACES = re.compile(r"[ \t ]+")


@dataclass
class Passage:
    ordinal: int
    section: str
    heading: str
    page: int
    text: str
    label: str = ""


def read_pages(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    return [_tidy(page.extract_text() or "") for page in reader.pages]


def split_document(pages: list[str], kind: str = "act") -> list[Passage]:
    """kind is 'act' or 'go'. It only changes the citation word: Section, Rule, or Para."""
    starts = _section_starts(pages)
    body = _body_start(starts)
    starts = starts[body:]
    if len(starts) < 3:
        return _windows(pages)
    word = "Section" if kind == "act" else ("Rule" if body or _short_title(starts[0]) else "Para")
    passages: list[Passage] = []
    first_page, first_line = starts[0][0], starts[0][1]
    preamble = _drop_contents(_join(pages, (0, 0), (first_page, first_line)))
    if len(preamble) > 200:
        passages.extend(_parts("", "Preamble", 1, preamble, len(passages)))
    for index, (page, line, number, heading) in enumerate(starts):
        end = (starts[index + 1][0], starts[index + 1][1]) if index + 1 < len(starts) else None
        text = _drop_footnotes(_join(pages, (page, line), end))
        passages.extend(_parts(number, heading, page + 1, text, len(passages)))
    for passage in passages:
        if passage.section:
            passage.label = f"{word} {passage.section}"
        else:
            passage.label = passage.heading
    return passages


_CONTENTS_LINE = re.compile(
    r"^\s*(\d{1,3}(\s?-?\s?[A-Z]{1,2})?\.\s*\S.{0,120}|CHAPTER\b.*|SECTIONS?|"
    r"ARRANGEMENT OF SECTIONS|[A-Z ,&]{4,90}|\d{1,3})\s*$"
)
_FOOTNOTE_LINE = re.compile(
    r"^\s*\d{1,2}\.?\s+(the (words?|sub|clause|section|proviso|figures?|explanation)|"
    r"subs\b|ins\b|inserted|substituted|omitted|added|renumbered|rep\b|sections? \d+.{0,40}"
    r"(was |is )?(inserted|substituted|omitted|added))",
    re.IGNORECASE,
)


def _drop_contents(text: str) -> str:
    """The Act's list of sections repeats every heading. Keep only the prose around it."""
    lines = [line for line in text.split("\n") if line.strip()]
    kept = [line for line in lines if not _CONTENTS_LINE.match(line)]
    if len(kept) < len(lines) * 0.6:
        # Mostly a contents list; the leftovers are its wrapped lines.
        return ""
    return "\n".join(kept).strip()


def _drop_footnotes(text: str) -> str:
    """Amendment footnotes print mid-sentence at page breaks. They break quotes, so drop them."""
    lines = text.split("\n")
    kept = [
        line
        for line in lines
        if not _FOOTNOTE_LINE.match(line) and not re.fullmatch(r"\s*\d{1,3}\s*", line)
    ]
    return "\n".join(kept).strip()


def _short_title(start: tuple[int, int, str, str]) -> bool:
    return start[2] == "1" and start[3].lower().startswith("short tit")


def _body_start(starts: list[tuple[int, int, str, str]]) -> int:
    """The first 'Short title' heading opens the body. Contents lists and orders come before it."""
    for index, start in enumerate(starts):
        if _short_title(start):
            return index
    return 0


def normalise_section(value: str) -> str:
    return re.sub(r"[^0-9a-z]", "", value.lower())


def _section_starts(pages: list[str]) -> list[tuple[int, int, str, str]]:
    found = []
    for page_index, text in enumerate(pages):
        lines = text.split("\n")
        for line_index, line in enumerate(lines):
            if not _OPENING.match(line):
                continue
            match = _SECTION.match(line)
            if match is None and line_index + 1 < len(lines):
                # A long heading can wrap, with its dash on the next line.
                match = _SECTION.match(f"{line} {lines[line_index + 1]}")
            if match is None:
                continue
            heading = match.group("head").strip(" .,-–—:")
            if len(heading) < 3 or _FOOTNOTE.match(heading) or _BY_ACT.search(line[:90]):
                continue
            if not re.search(r"[a-z]{3}", heading.lower()):
                continue
            number = re.sub(r"\s+", "", match.group("num")).upper()
            lettered = re.match(r"^([A-Z])\s?[-–]?\s+(.+)$", heading)
            if lettered and number.isdigit():
                # "37.A- Penalty for ..." is section 37-A.
                number = f"{number}-{lettered.group(1)}"
                heading = lettered.group(2)
            found.append((page_index, line_index, number, heading[:120]))
    return found


def _join(pages: list[str], start: tuple[int, int], end: tuple[int, int] | None) -> str:
    chunks = []
    last_page = end[0] if end else len(pages) - 1
    for page_index in range(start[0], last_page + 1):
        lines = pages[page_index].split("\n")
        begin = start[1] if page_index == start[0] else 0
        stop = end[1] if end and page_index == end[0] else len(lines)
        chunks.append("\n".join(lines[begin:stop]))
    return "\n".join(chunks)


def _parts(section: str, heading: str, page: int, text: str, ordinal: int) -> list[Passage]:
    if len(text) <= LIMIT:
        return [Passage(ordinal, section, heading, page, text)]
    pieces: list[str] = []
    current = ""
    for paragraph in re.split(r"\n(?=\s*\(|\s*\d+\[)|\n\s*\n", text):
        if current and len(current) + len(paragraph) > TARGET:
            pieces.append(current)
            current = ""
        current = f"{current}\n{paragraph}" if current else paragraph
        while len(current) > LIMIT:
            cut = current.rfind(". ", 0, TARGET)
            cut = cut + 1 if cut > TARGET // 2 else TARGET
            pieces.append(current[:cut])
            current = current[cut:].lstrip()
    if current.strip():
        pieces.append(current)
    return [
        Passage(ordinal + index, section, heading, page, piece.strip())
        for index, piece in enumerate(pieces)
    ]


def _windows(pages: list[str]) -> list[Passage]:
    passages: list[Passage] = []
    for page_index, text in enumerate(pages):
        body = text.strip()
        if not body:
            continue
        for part in _parts("", f"Page {page_index + 1}", page_index + 1, body, len(passages)):
            part.label = part.heading
            passages.append(part)
    return passages


def _tidy(text: str) -> str:
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(lines)
