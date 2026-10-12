"""Turn a PDF into a draft text file. This never loads a corpus."""

import sys
from pathlib import Path

_BANNER = (
    "DRAFT. Check this by hand before loading.\n"
    "Footnotes and amendment notes may be mixed into the text.\n"
    "This file is not loaded. Copy the checked text to the file named in act.json.\n"
)


def write_draft(pdf_path: Path) -> Path:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    lines = [_BANNER]
    for number, page in enumerate(reader.pages, start=1):
        lines.append(f"Page {number}")
        lines.append(page.extract_text() or "")
    destination = pdf_path.with_name("body.draft.txt")
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m app.statutes.draft path/to/act.pdf")
        raise SystemExit(2)
    pdf_path = Path(sys.argv[1])
    if pdf_path.suffix.lower() != ".pdf" or not pdf_path.is_file():
        print("Give a PDF file. HTML is not parsed.")
        raise SystemExit(2)
    destination = write_draft(pdf_path)
    print("Footnotes and amendment notes may be mixed into this draft. It was not loaded.")
    print(destination)


if __name__ == "__main__":
    main()
