"""Score Sarvam Document AI OCR against fictional samples.

Reads only sample_data/firs/. Calls Sarvam only when OCR_PROVIDER=sarvam and
SARVAM_API_KEY is set. Waits at least six seconds between HTTP calls so twelve
samples stay under ten requests a minute. A sample that is still rate limited
after the provider retries is labeled rate limited and is not scored as a miss.

English samples send en-IN. Telugu samples send te-IN. Mixed samples omit language.
Telugu is not transliterated. A Telugu value that comes back only in Latin is a miss.
"""

from __future__ import annotations

import json
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIRS = (ROOT / "firs").resolve()
API_ROOT = ROOT.parent / "api"
sys.path.insert(0, str(API_ROOT))

from app.config import get_settings  # noqa: E402
from app.extract.normalise import check_value  # noqa: E402
from app.providers.docai import SarvamOcrRateLimit  # noqa: E402
from app.providers.sarvam import SarvamCallError, SarvamOcr  # noqa: E402

PAGE_RUPEES = 0.50
_DATE_LEAF = "offence_at"
_CHECK_LEAVES = {
    "occurred_at": _DATE_LEAF,
    "phone": "phone",
    "unit": "unit",
    "number": "registration_number",
    "quantity": "quantity",
    "age": "age",
    "section": "section",
}


def main() -> None:
    if len(sys.argv) > 1:
        raise SystemExit("This script only reads sample_data/firs and takes no file arguments.")
    settings = get_settings()
    if settings.ocr_provider.strip().lower() != "sarvam" or not settings.sarvam_api_key.strip():
        print(
            "OCR evaluation skipped. Set OCR_PROVIDER=sarvam and "
            "SARVAM_API_KEY to call the service. "
            "No report was written."
        )
        return
    ocr = SarvamOcr(settings)
    ocr.min_interval = 6
    rows = []
    for path in _sources():
        _assert_inside(path)
        truth_path = path.with_suffix(".json")
        _assert_inside(truth_path)
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        rows.append(_run(ocr, path, truth))
    report = _report(rows)
    out = ROOT / "reports" / "ocr.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"Wrote {out}")


def _sources() -> list[Path]:
    found = []
    for pattern in ("*.pdf", "*.jpg", "*.jpeg", "*.png"):
        found.extend(FIRS.glob(pattern))
    return sorted(found)


def _assert_inside(path: Path) -> None:
    resolved = path.resolve()
    if resolved != FIRS and FIRS not in resolved.parents:
        raise SystemExit(f"Refusing to read {resolved}")


def _language(stem: str) -> str | None:
    if "telugu" in stem:
        return "te-IN"
    if "english" in stem:
        return "en-IN"
    return None


def _run(ocr: SarvamOcr, path: Path, truth: dict) -> dict:
    language = _language(path.stem)
    started = time.perf_counter()
    try:
        result = ocr.extract_text(file_path=str(path), language=language)
    except SarvamOcrRateLimit as exc:
        return {
            "sample": path.stem,
            "suffix": path.suffix.lower(),
            "language": language or "omitted",
            "status": "rate_limited",
            "note": exc.officer_message,
            "seconds": round(time.perf_counter() - started, 1),
        }
    except SarvamCallError as exc:
        return {
            "sample": path.stem,
            "suffix": path.suffix.lower(),
            "language": language or "omitted",
            "status": "failed",
            "note": exc.officer_message,
            "seconds": round(time.perf_counter() - started, 1),
        }
    seconds = round(time.perf_counter() - started, 1)
    fields = []
    for field_path, expected in _expected(truth).items():
        fields.append(
            {
                "path": field_path,
                "kind": _kind(field_path),
                "verdict": _verdict(field_path, expected, result.text),
            }
        )
    pages = int(result.raw.get("page_count") or 0)
    return {
        "sample": path.stem,
        "suffix": path.suffix.lower(),
        "language": language or "omitted",
        "status": "scored",
        "seconds": seconds,
        "pages": pages,
        "cost": round(pages * PAGE_RUPEES, 2),
        "positions": result.raw.get("positions"),
        "fields": fields,
    }


def _expected(truth: dict) -> dict[str, str]:
    values: dict[str, str] = {}

    def put(path: str, value) -> None:
        if value is None:
            return
        text = str(value).strip()
        if text:
            values[path] = text

    put("fir_number", truth.get("fir_number"))
    put("occurred_at", truth.get("occurred_at"))
    put("station", truth.get("station"))
    put("district", truth.get("district"))
    put("place_of_offence", truth.get("place_of_offence"))
    put("complainant", truth.get("complainant_or_officer"))
    for index, person in enumerate(truth.get("accused") or []):
        prefix = f"accused.{index}"
        put(f"{prefix}.name", person.get("name"))
        put(f"{prefix}.father_name", person.get("father_name"))
        put(f"{prefix}.age", person.get("age"))
        put(f"{prefix}.address", person.get("address"))
        put(f"{prefix}.phone", person.get("phone"))
        for alias_index, alias in enumerate(person.get("aliases") or []):
            put(f"{prefix}.aliases.{alias_index}", alias)
    for index, vehicle in enumerate(truth.get("vehicles") or []):
        put(f"vehicles.{index}.number", vehicle.get("number"))
        put(f"vehicles.{index}.description", vehicle.get("description"))
    for index, seizure in enumerate(truth.get("seizures") or []):
        put(f"seizures.{index}.item", seizure.get("item"))
        put(f"seizures.{index}.quantity", seizure.get("quantity"))
        put(f"seizures.{index}.unit", seizure.get("unit"))
    for index, section in enumerate(truth.get("sections") or []):
        put(f"sections.{index}", section)
    return values


def _kind(path: str) -> str:
    leaf = path.rsplit(".", 1)[-1]
    if leaf == "fir_number":
        return "fir_number"
    if leaf == "occurred_at":
        return "date"
    if leaf in {"name", "father_name", "complainant"}:
        return "name"
    if leaf.startswith("aliases") or path.split(".")[-2:-1] == ["aliases"] or "aliases" in path:
        return "alias"
    if leaf == "phone":
        return "phone"
    if path.startswith("vehicles."):
        return "vehicle"
    if path.startswith("seizures."):
        return "seizure"
    if path.startswith("sections."):
        return "section"
    return "place"


def _verdict(path: str, expected: str, text: str) -> str:
    folded_text = _fold(text)
    folded = _fold(expected)
    if folded and folded in folded_text:
        return "exact"
    digits = "".join(ch for ch in expected if ch.isdigit())
    text_digits = "".join(ch for ch in text if ch.isdigit())
    if len(digits) >= 2 and digits in text_digits:
        return "approximate"
    if _window_close(folded, folded_text):
        return "approximate"
    if _normalised_match(path, expected, text):
        return "approximate"
    return "missing"


def _window_close(expected: str, text: str) -> bool:
    if len(expected) < 3 or not text:
        return False
    width = len(expected)
    if len(text) <= width + 8:
        return SequenceMatcher(None, expected, text).ratio() >= 0.84
    step = max(1, width // 4)
    for start in range(0, len(text) - width + 1, step):
        window = text[start : start + width]
        if SequenceMatcher(None, expected, window).ratio() >= 0.84:
            return True
    return False


def _normalised_match(path: str, expected: str, text: str) -> bool:
    leaf = path.rsplit(".", 1)[-1]
    mapped = _CHECK_LEAVES.get(leaf)
    if mapped is None:
        return False
    canonical, note = check_value(mapped, expected)
    if note is not None:
        return False
    words = text.split()
    for size in range(1, 8):
        for index in range(0, max(0, len(words) - size + 1)):
            window = " ".join(words[index : index + size])
            other, other_note = check_value(mapped, window)
            if other_note is None and other == canonical:
                return True
    return False


def _fold(value: str) -> str:
    return " ".join(str(value).split()).casefold()


def _report(rows: list[dict]) -> str:
    lines = [
        "# OCR benchmark",
        "",
        "Digitise only. Document Extraction was not called. Cost uses ₹0.50 per processed page.",
        "English samples sent `en-IN`. Telugu samples sent `te-IN`.",
        "Mixed samples omitted language, the documented Indic default.",
        "Positions are `boxes` when a block box came back,",
        "and `page_only` when the service returned page text only.",
        "",
    ]
    kind_miss: dict[str, int] = {}
    type_miss: dict[str, int] = {}
    for row in rows:
        lines.append(f"## {row['sample']}")
        lines.append("")
        lines.append(
            f"Language sent: {row['language']}. File type: {row['suffix']}. "
            f"Status: {row['status']}. "
            f"Seconds: {row['seconds']}."
        )
        if row["status"] != "scored":
            lines.append("")
            lines.append(row.get("note") or "")
            lines.append("")
            continue
        sample_type = f"{_sample_language(row['sample'])} {row['suffix']}"
        lines.append(
            f"Pages processed: {row['pages']}. Approximate cost: ₹{row['cost']:.2f}. "
            f"Positions: {row['positions']}."
        )
        lines.append("")
        lines.append("| Field | Kind | Verdict |")
        lines.append("| --- | --- | --- |")
        for field in row["fields"]:
            lines.append(f"| {field['path']} | {field['kind']} | {field['verdict']} |")
            if field["verdict"] == "missing":
                kind_miss[field["kind"]] = kind_miss.get(field["kind"], 0) + 1
                type_miss[sample_type] = type_miss.get(sample_type, 0) + 1
        lines.append("")
    lines.append("## Where values were missing")
    lines.append("")
    lines.append("Sample types are the language token in the filename plus pdf or jpg.")
    if not type_miss and not kind_miss:
        lines.append("No scored sample had a missing value, or no sample was scored.")
    else:
        lines.append("")
        lines.append("| Sample type | Missing values |")
        lines.append("| --- | --- |")
        for key in sorted(type_miss):
            lines.append(f"| {key} | {type_miss[key]} |")
        lines.append("")
        lines.append("| Value kind | Missing values |")
        lines.append("| --- | --- |")
        for key in sorted(kind_miss):
            lines.append(f"| {key} | {kind_miss[key]} |")
    lines.append("")
    return "\n".join(lines)


def _sample_language(stem: str) -> str:
    if "telugu" in stem:
        return "telugu"
    if "mixed" in stem:
        return "mixed"
    return "english"


if __name__ == "__main__":
    main()
