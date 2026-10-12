"""Read checked statute text. This module does not invent section wording."""

import json
import re
from datetime import date
from pathlib import Path

_SECTION = re.compile(r"^Section\s+(\S+)\s+[—–-]\s+(.*)$")
_PAGE = re.compile(r"^Page\s+(\d+)\s*$")
_SUB = re.compile(r"^\(([0-9]+|[a-z])\)\s*(.*)$")
_REQUIRED = (
    "name",
    "short_name",
    "source",
    "as_of",
    "commencement",
    "notes",
    "language",
    "file",
)


def read_folder(folder: Path) -> tuple[list[dict], list[str]]:
    warnings: list[str] = []
    acts: list[dict] = []
    if not folder.is_dir():
        return [], [f"{folder} is not a folder"]
    children = sorted(path for path in folder.iterdir() if path.is_dir())
    if not children:
        warnings.append(f"{folder.name}: no Act folders")
    for child in children:
        act, problems = read_act(child)
        warnings.extend(problems)
        if act is not None:
            acts.append(act)
    return acts, warnings


def read_act(folder: Path) -> tuple[dict | None, list[str]]:
    meta_path = folder / "act.json"
    if not meta_path.is_file():
        return None, [f"{folder.name}: act.json is missing"]
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None, [f"{folder.name}: act.json is not JSON"]
    if not isinstance(meta, dict):
        return None, [f"{folder.name}: act.json is not an object"]
    missing = [key for key in _REQUIRED if not str(meta.get(key) or "").strip()]
    if missing:
        return None, [f"{folder.name}: missing {', '.join(missing)}"]
    filename = str(meta["file"])
    if filename.endswith(".draft.txt"):
        return None, [f"{folder.name}: {filename} is a draft and was not loaded"]
    suffix = Path(filename).suffix.lower()
    if suffix in {".pdf", ".html", ".htm"}:
        return None, [f"{folder.name}: {filename} is not checked text"]
    body_path = folder / filename
    if not body_path.is_file():
        return None, [f"{folder.name}: {filename} is missing"]
    try:
        as_of = date.fromisoformat(str(meta["as_of"]))
        commencement = date.fromisoformat(str(meta["commencement"]))
        repeal = date.fromisoformat(str(meta["repeal"])) if meta.get("repeal") else None
    except ValueError:
        return None, [f"{folder.name}: a date is not YYYY-MM-DD"]
    provisions, problems = parse_body(body_path.read_text(encoding="utf-8"), filename)
    synonyms, synonym_problems = parse_synonyms(folder / "synonyms.txt")
    return {
        "slug": folder.name,
        "name": str(meta["name"]).strip(),
        "short_name": str(meta["short_name"]).strip(),
        "source": str(meta["source"]).strip(),
        "as_of": as_of,
        "commencement": commencement,
        "repeal": repeal,
        "notes": str(meta.get("notes") or "").strip(),
        "language": str(meta["language"]).strip(),
        "synonyms": synonyms,
        "provisions": provisions,
    }, [*problems, *synonym_problems]


def parse_body(text: str, filename: str) -> tuple[list[dict], list[str]]:
    warnings: list[str] = []
    sections: list[dict] = []
    current: dict | None = None
    page: int | None = None
    preamble: list[str] = []

    def close() -> None:
        nonlocal current
        if current is None:
            return
        body = "\n".join(current["lines"]).strip()
        if body:
            current["body"] = body
            sections.append(current)
        else:
            warnings.append(f"{filename}: section {current['section']} has no text")
        current = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if current is not None:
                current["lines"].append("")
            continue
        page_match = _PAGE.match(line)
        if page_match:
            page = int(page_match.group(1))
            continue
        section_match = _SECTION.match(line)
        if section_match:
            close()
            current = {
                "section": section_match.group(1),
                "heading": section_match.group(2).strip(),
                "lines": [],
                "subs": [],
                "page": page,
                "source_file": filename,
            }
            continue
        sub_match = _SUB.match(line)
        if current is not None and sub_match:
            current["subs"].append(
                {
                    "subsection": f"({sub_match.group(1)})",
                    "body": sub_match.group(2).strip(),
                    "page": page,
                }
            )
            current["lines"].append(line)
            continue
        if current is None:
            preamble.append(line)
        else:
            current["lines"].append(line)
    close()
    if preamble:
        warnings.append(f"{filename}: text before the first section was not stored")
    if not sections:
        warnings.append(f"{filename}: no sections were found")
    rows: list[dict] = []
    for section in sections:
        rows.append(
            {
                "section": section["section"],
                "subsection": "",
                "heading": section["heading"],
                "body": section["body"],
                "source_file": filename,
                "page": section["page"],
            }
        )
        for sub in section["subs"]:
            if not sub["body"]:
                continue
            rows.append(
                {
                    "section": section["section"],
                    "subsection": sub["subsection"],
                    "heading": section["heading"],
                    "body": sub["body"],
                    "source_file": filename,
                    "page": sub["page"],
                }
            )
    return rows, warnings


def parse_synonyms(path: Path) -> tuple[list[dict], list[str]]:
    if not path.is_file():
        return [], []
    rows = []
    warnings = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            warnings.append(f"synonyms.txt:{number} has no colon")
            continue
        case_word, rest = line.split(":", 1)
        words = [part.strip() for part in rest.split(",") if part.strip()]
        if not case_word.strip() or not words:
            warnings.append(f"synonyms.txt:{number} is empty")
            continue
        rows.append({"case_word": case_word.strip(), "statute_words": words})
    return rows, warnings
