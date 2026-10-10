"""Score FIR extraction against fictional samples.

Reads only sample_data/firs/. Calls Sarvam only when LLM_PROVIDER=sarvam and
SARVAM_API_KEY is set. Waits at least two seconds between chat requests. On
HTTP 429, waits 5 seconds, then 15, then 45. A sample that is still refused is
marked rate limited and is not scored as a miss, a wrong value, or an invented
value.

Mode A sends clean text built from the ground-truth JSON.
Mode B sends the OCR text already stored in catalog.json. Sarvam OCR is not called.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIRS = (ROOT / "firs").resolve()
API_ROOT = ROOT.parent / "api"
sys.path.insert(0, str(API_ROOT))

from difflib import SequenceMatcher  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.extract.normalise import check_value  # noqa: E402
from app.extract.service import extract_fields  # noqa: E402
from app.providers.sarvam import SarvamCallError, SarvamLlm, SarvamRateLimit  # noqa: E402

PAGE_INPUT = 15 / 1_000_000
PAGE_CACHED = 5 / 1_000_000
PAGE_OUTPUT = 60 / 1_000_000
LOG_INPUT = 29.28 / 1_000_000
LOG_CACHED = 10.98 / 1_000_000
LOG_OUTPUT = 73.20 / 1_000_000
GAP_SECONDS = 2
BACKOFF_SECONDS = (5, 15, 45)


class RateLimitedSample(Exception):
    pass


def main() -> None:
    if len(sys.argv) > 1:
        raise SystemExit("This script only reads sample_data/firs and takes no file arguments.")
    settings = get_settings()
    if settings.llm_provider.strip().lower() != "sarvam" or not settings.sarvam_api_key.strip():
        print(
            "Evaluation skipped. Set LLM_PROVIDER=sarvam and SARVAM_API_KEY to call the service. "
            "No report was written."
        )
        return
    if not settings.sarvam_llm_model.strip():
        print("Evaluation skipped. SARVAM_LLM_MODEL is empty. No report was written.")
        return
    catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    by_stem = {Path(item["filename"]).stem: item for item in catalog}
    llm = SarvamLlm(settings)
    pauses: list[tuple[str, float]] = []
    chat = _paced(llm, pauses)
    rows = []
    for path in sorted(FIRS.glob("*.json")):
        _assert_inside(path)
        truth = json.loads(path.read_text(encoding="utf-8"))
        story = by_stem.get(path.stem)
        rows.append(_run(chat, path.stem, "A", _clean_text(truth), truth, settings.sarvam_llm_model))
        if story is None:
            rows.append(
                {
                    "sample": path.stem,
                    "mode": "B",
                    "status": "missing_catalog",
                    "note": "catalog.json has no OCR text for this sample",
                }
            )
            continue
        rows.append(
            _run(chat, path.stem, "B", story.get("ocr_text") or "", truth, settings.sarvam_llm_model)
        )
    report = _report(rows, pauses, settings.sarvam_llm_model)
    destination = ROOT / "reports" / "extraction.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    print(f"Wrote {destination}")


def _paced(llm: SarvamLlm, pauses: list[tuple[str, float]]):
    last = {"at": 0.0}

    def chat(messages, response_format=None):
        if last["at"]:
            gap = GAP_SECONDS - (time.monotonic() - last["at"])
            if gap > 0:
                time.sleep(gap)
                pauses.append(("gap", gap))
        delays = (0, *BACKOFF_SECONDS)
        for index, delay in enumerate(delays):
            if delay:
                time.sleep(delay)
                pauses.append(("backoff", delay))
            try:
                result = llm.complete(messages=messages, response_format=response_format)
            except SarvamRateLimit:
                if index == len(delays) - 1:
                    last["at"] = time.monotonic()
                    raise RateLimitedSample() from None
                continue
            last["at"] = time.monotonic()
            return result
        raise RateLimitedSample()

    return chat


def _run(chat, sample: str, mode: str, text: str, truth: dict, model: str) -> dict:
    try:
        result = extract_fields(
            ocr_text=text,
            filename=f"{sample}.txt",
            chat=chat,
            model_name=model,
        )
    except RateLimitedSample:
        return {"sample": sample, "mode": mode, "status": "rate_limited"}
    except SarvamCallError as exc:
        return {
            "sample": sample,
            "mode": mode,
            "status": "call_failed",
            "note": exc.officer_message,
        }
    expected = _truth_values(truth)
    actual = _extracted_values(result.raw.get("fields") or [])
    counts = {"exact": 0, "approximate": 0, "miss": 0, "wrong": 0}
    details = []
    for path, value in expected.items():
        kind = _verdict(path, value, actual)
        counts[kind] += 1
        if kind in {"miss", "wrong"}:
            details.append({"kind": kind, "path": path, "expected": value, "actual": actual.get(path)})
    invented = []
    for path, value in actual.items():
        if path.endswith(".alt") or path in expected:
            continue
        invented.append({"path": path, "value": value})
    return {
        "sample": sample,
        "mode": mode,
        "status": "scored",
        "counts": counts,
        "invented": invented,
        "details": details,
        "dropped": len(result.raw.get("dropped") or []),
        "usage": result.raw.get("usage") or {},
    }


def _truth_values(truth: dict) -> dict[str, str]:
    values: dict[str, str] = {}

    def put(path: str, value: object) -> None:
        if value is None or value == "" or value == []:
            return
        values[path] = str(value)

    put("fir_number", truth.get("fir_number"))
    put("offence_at", truth.get("occurred_at"))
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
        put(f"vehicles.{index}.registration_number", vehicle.get("number"))
        put(f"vehicles.{index}.type", vehicle.get("description"))
    for index, seizure in enumerate(truth.get("seizures") or []):
        put(f"seizures.{index}.item", seizure.get("item"))
        put(f"seizures.{index}.quantity", seizure.get("quantity"))
        put(f"seizures.{index}.unit", seizure.get("unit"))
    for index, section in enumerate(truth.get("sections") or []):
        put(f"sections.{index}", section)
    return values


def _extracted_values(fields: list[dict]) -> dict[str, str]:
    values = {item["path"]: str(item["value"]) for item in fields if item.get("value")}
    indexes = {path.split(".")[1] for path in values if path.startswith("sections.") and "." in path}
    for index in indexes:
        act = values.pop(f"sections.{index}.act", "")
        section = values.pop(f"sections.{index}.section", "")
        combined = " ".join(part for part in (section, act) if part).strip()
        alternate = " ".join(part for part in (act, section) if part).strip()
        if combined:
            values[f"sections.{index}"] = combined
        if alternate and alternate != combined:
            values[f"sections.{index}.alt"] = alternate
    name = values.pop("complainant.name", "")
    designation = values.pop("complainant.designation", "")
    if name or designation:
        values["complainant"] = " ".join(part for part in (designation, name) if part).strip()
        alternate = " ".join(part for part in (name, designation) if part).strip()
        if alternate != values["complainant"]:
            values["complainant.alt"] = alternate
    return values


def _verdict(path: str, expected: str, actual: dict[str, str]) -> str:
    candidates = []
    if path in actual:
        candidates.append(actual[path])
    if f"{path}.alt" in actual:
        candidates.append(actual[f"{path}.alt"])
    if not candidates:
        return "miss"
    best = "wrong"
    for candidate in candidates:
        kind = _label(path, expected, candidate)
        if kind == "exact":
            return "exact"
        if kind == "approximate":
            best = "approximate"
    return best


def _label(path: str, expected: str, actual: str) -> str:
    if _fold(expected) == _fold(actual):
        return "exact"
    if _close(expected, actual):
        return "approximate"
    if path.startswith("sections.") and _contains(expected, actual):
        return "approximate"
    return "wrong"


def _close(expected: str, actual: str) -> bool:
    if SequenceMatcher(None, _fold(expected), _fold(actual)).ratio() >= 0.84:
        return True
    if _number(expected) is not None and _number(expected) == _number(actual):
        return True
    for leaf in ("offence_at", "unit", "phone", "registration_number"):
        left, left_note = check_value(leaf, expected)
        right, right_note = check_value(leaf, actual)
        if left_note is None and right_note is None and left == right:
            return True
    return False


def _contains(expected: str, actual: str) -> bool:
    left, right = _fold(expected), _fold(actual)
    return len(right) >= 2 and (right in left or left in right)


def _fold(value: str) -> str:
    return " ".join(str(value).split()).casefold()


def _number(value: str) -> float | None:
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def _clean_text(truth: dict) -> str:
    lines = [
        f"FIR number: {truth.get('fir_number')}",
        f"Date and time of offence: {truth.get('occurred_at')}",
        f"Station: {truth.get('station')}",
        f"District: {truth.get('district')}",
        f"Place of offence: {truth.get('place_of_offence')}",
    ]
    for person in truth.get("accused") or []:
        aliases = ", ".join(person.get("aliases") or [])
        lines.append(
            "Accused: {name}. Alias: {aliases}. Father: {father_name}. "
            "Age: {age}. Address: {address}. Phone: {phone}.".format(
                name=person.get("name"),
                aliases=aliases,
                father_name=person.get("father_name"),
                age=person.get("age"),
                address=person.get("address"),
                phone=person.get("phone"),
            )
        )
    for vehicle in truth.get("vehicles") or []:
        lines.append(f"Vehicle: {vehicle.get('number')} {vehicle.get('description')}")
    for seizure in truth.get("seizures") or []:
        lines.append(f"Seizure: {seizure.get('item')} {seizure.get('quantity')} {seizure.get('unit')}")
    for section in truth.get("sections") or []:
        lines.append(f"Section: {section}")
    lines.append(f"Officer: {truth.get('complainant_or_officer')}")
    return "\n".join(str(line) for line in lines)


def _report(rows: list[dict], pauses: list[tuple[str, float]], model: str) -> str:
    invented = []
    for row in rows:
        if row.get("status") != "scored":
            continue
        for item in row["invented"]:
            invented.append({"sample": row["sample"], "mode": row["mode"], **item})
    lines = [
        "# Extraction report",
        "",
        f"Model id from the environment: `{model}`.",
        "",
        "Sarvam's chat docs describe strict json_schema output and token counts on a non-streaming response.",
        "This run still validates the JSON locally and finds source quotes locally.",
        "The pricing page lists ₹15 / ₹5 / ₹60 per million tokens (input / cached input / output) for sarvam-105b.",
        "The 18 August 2026 changelog lists ₹29.28 / ₹10.98 / ₹73.20. The cost below uses the pricing-page rates and is approximate.",
        "",
        "Mode A sends clean text built from the ground-truth JSON.",
        "Mode B sends OCR text already stored in catalog.json. Sarvam OCR is not called; that vision call is still a stub.",
        "",
        "## Invented values",
        "",
    ]
    if not invented:
        lines.append("None.")
    for item in invented:
        lines.append(f"- {item['sample']} mode {item['mode']} `{item['path']}`: {item['value']}")
    lines.extend(["", "## Samples", ""])
    totals = {"exact": 0, "approximate": 0, "miss": 0, "wrong": 0, "invented": 0, "dropped": 0}
    prompt_tokens = 0
    completion_tokens = 0
    cached_tokens = 0
    for row in rows:
        status = row["status"]
        if status != "scored":
            lines.append(f"- {row['sample']} mode {row['mode']}: {status}. Not scored.")
            if row.get("note"):
                lines.append(f"  {row['note']}")
            continue
        counts = row["counts"]
        for key in ("exact", "approximate", "miss", "wrong"):
            totals[key] += counts[key]
        totals["invented"] += len(row["invented"])
        totals["dropped"] += row["dropped"]
        usage = row["usage"]
        prompt_tokens += int(usage.get("prompt_tokens") or 0)
        completion_tokens += int(usage.get("completion_tokens") or 0)
        cached_tokens += int(usage.get("cached_tokens") or 0)
        lines.append(
            "- {sample} mode {mode}: exact {exact}, approximate {approximate}, "
            "miss {miss}, wrong {wrong}, invented {invented}, dropped {dropped}.".format(
                sample=row["sample"],
                mode=row["mode"],
                exact=counts["exact"],
                approximate=counts["approximate"],
                miss=counts["miss"],
                wrong=counts["wrong"],
                invented=len(row["invented"]),
                dropped=row["dropped"],
            )
        )
        for item in row["invented"]:
            lines.append(f"  invented `{item['path']}`: {item['value']}")
        for item in row["details"]:
            lines.append(
                f"  {item['kind']} `{item['path']}`: expected {item['expected']}; got {item['actual']}"
            )
    billable_input = max(prompt_tokens - cached_tokens, 0)
    page_cost = billable_input * PAGE_INPUT + cached_tokens * PAGE_CACHED + completion_tokens * PAGE_OUTPUT
    log_cost = billable_input * LOG_INPUT + cached_tokens * LOG_CACHED + completion_tokens * LOG_OUTPUT
    backoff = [seconds for kind, seconds in pauses if kind == "backoff"]
    lines.extend(
        [
            "",
            "## Totals",
            "",
            (
                f"Exact {totals['exact']}, approximate {totals['approximate']}, "
                f"miss {totals['miss']}, wrong {totals['wrong']}, "
                f"invented {totals['invented']}, source drops {totals['dropped']}."
            ),
            f"Prompt tokens {prompt_tokens}, completion tokens {completion_tokens}, cached tokens {cached_tokens}.",
            f"Approximate cost at the pricing-page rates: ₹{page_cost:.4f}.",
            f"The same tokens at the changelog rates would be about ₹{log_cost:.4f}.",
            f"Pauses for the starter-tier limit: {len(backoff)} backoff waits, {sum(backoff):.0f} seconds.",
            "",
        ]
    )
    return "\n".join(lines)


def _assert_inside(path: Path) -> None:
    if not path.resolve().is_relative_to(FIRS):
        raise SystemExit("Refusing a file outside sample_data/firs")


if __name__ == "__main__":
    main()
