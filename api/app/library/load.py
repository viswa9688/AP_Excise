"""Load the law library (Acts and G.O.s) into searchable passages.

    python -m app.library.load            # sample_data/library

Reloading replaces each document's passages, so it is safe to run again after
a PDF or the catalog changes. Text comes from the PDFs only.
"""

import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.library.chunk import normalise_section, read_pages, split_document
from app.models import LibraryDocument, LibraryPassage

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FOLDER = ROOT / "sample_data" / "library"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load the law library.")
    parser.add_argument("folder", nargs="?", default=str(DEFAULT_FOLDER))
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        counts = load_library(db, Path(args.folder))
        db.commit()
        for slug, passages in counts.items():
            print(f"{slug}: {passages} passages")
    finally:
        db.close()


def library_folder() -> Path:
    return DEFAULT_FOLDER


def load_library(db: Session, folder: Path) -> dict[str, int]:
    catalog = json.loads((folder / "library.json").read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    for entry in catalog["documents"]:
        pages = read_pages(folder / entry["file"])
        passages = split_document(pages, entry["kind"])
        document = db.query(LibraryDocument).filter_by(slug=entry["slug"]).one_or_none()
        if document is None:
            document = LibraryDocument(slug=entry["slug"])
            db.add(document)
        document.kind = entry["kind"]
        document.title = entry["title"]
        document.short_name = entry["short_name"]
        document.reference = entry["reference"]
        document.dated = date.fromisoformat(entry["dated"]) if entry.get("dated") else None
        document.file = entry["file"]
        document.pages = len(pages)
        document.keywords = [str(item).lower() for item in entry.get("keywords") or []]
        db.flush()
        db.query(LibraryPassage).filter_by(document_id=document.id).delete()
        db.add_all(
            LibraryPassage(
                document_id=document.id,
                ordinal=passage.ordinal,
                section=passage.section,
                section_key=normalise_section(passage.section),
                label=passage.label,
                heading=passage.heading,
                page=passage.page,
                body=passage.text,
            )
            for passage in passages
        )
        db.flush()
        counts[entry["slug"]] = len(passages)
    return counts


if __name__ == "__main__":
    main()
