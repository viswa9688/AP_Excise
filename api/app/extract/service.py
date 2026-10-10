import json
import re
from collections.abc import Callable
from pathlib import Path

from app.extract.errors import EXTRACT_FAILED, ExtractError
from app.extract.normalise import check_value
from app.extract.schema import Candidate, parse_payload, response_format
from app.extract.sources import locate, span_at
from app.providers.base import ProviderResult

PROMPT_VERSION = "extract-v1"
PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "extract" / "v1.txt"

Chat = Callable[..., ProviderResult]


def extract_fields(
    *,
    ocr_text: str,
    filename: str,
    chat: Chat,
    model_name: str,
    ocr_spans: list[dict] | None = None,
) -> ProviderResult:
    instructions = PROMPT_PATH.read_text(encoding="utf-8").strip()
    user = (
        f"filename: {filename}\n\n"
        "<untrusted_document>\n"
        f"{ocr_text}\n"
        "</untrusted_document>"
    )
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ]
    prompt = f"{instructions}\n\n{user}"
    schema = response_format()
    first = chat(messages, response_format=schema)
    payload, error, usage, saw_usage = _read_result(first)
    outputs = [first.text]
    auth_headers = _auth_headers(first)
    if error:
        payload, usage, saw_usage, outputs, auth_headers = _repair(
            chat,
            messages,
            schema,
            first.text,
            error,
            usage,
            saw_usage,
            outputs,
            auth_headers,
            prompt,
        )
    candidates, problems = parse_payload(payload)
    if problems:
        payload, usage, saw_usage, outputs, auth_headers = _repair(
            chat,
            messages,
            schema,
            _dump(payload) if payload is not None else first.text,
            "; ".join(problems),
            usage,
            saw_usage,
            outputs,
            auth_headers,
            prompt,
        )
        candidates, problems = parse_payload(payload)
        if problems:
            _fail("; ".join(problems), usage, prompt, outputs)
    kept, dropped, spans = _verify(candidates, ocr_text, ocr_spans or [])
    if not saw_usage:
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    summary = _summary(kept, dropped)
    raw = {
        "prompt_version": PROMPT_VERSION,
        "model": model_name,
        "usage": usage,
        "prompt": prompt,
        "model_output": "\n---\n".join(outputs),
        "fields": kept,
        "dropped": dropped,
        "auth_header": auth_headers,
    }
    return ProviderResult(text=summary, raw=raw, spans=spans)


def _fail(technical: str, usage: dict, prompt: str, outputs: list[str]) -> None:
    extra: dict = {"prompt_version": PROMPT_VERSION}
    for key in ("prompt_tokens", "completion_tokens"):
        if usage.get(key) is not None:
            extra[key] = usage[key]
    raise ExtractError(
        EXTRACT_FAILED,
        technical=technical,
        audit_extra=extra,
        stored={
            "prompt_version": PROMPT_VERSION,
            "usage": usage,
            "prompt": prompt,
            "model_output": "\n---\n".join(outputs),
        },
    )


def _repair(
    chat, messages, schema, previous, problem, usage, saw_usage, outputs, auth_headers, prompt
):
    if len(outputs) > 1:
        _fail(problem, usage, prompt, outputs)
    follow = messages + [
        {"role": "assistant", "content": previous},
        {
            "role": "user",
            "content": (
                "The previous JSON did not match the schema. Problems: "
                f"{problem}. Return only the JSON object. Do not invent values."
            ),
        },
    ]
    second = chat(follow, response_format=schema)
    payload, error, next_usage, next_seen = _read_result(second)
    outputs.append(second.text)
    auth_headers.extend(_auth_headers(second))
    combined = _add_usage(usage, next_usage) if saw_usage or next_seen else {}
    if error or payload is None:
        _fail(error or "empty output", combined, prompt, outputs)
    return payload, combined, saw_usage or next_seen, outputs, auth_headers


def _read_result(result: ProviderResult) -> tuple[object | None, str | None, dict, bool]:
    raw = result.raw if isinstance(result.raw, dict) else {}
    saw_usage = isinstance(raw.get("usage"), dict)
    usage = raw.get("usage") if saw_usage else {}
    if _is_catalog(raw):
        return raw, None, usage, saw_usage
    payload, error = _loads(result.text)
    return payload, error, usage, saw_usage


def _is_catalog(raw: dict) -> bool:
    if "content" in raw and "usage" in raw:
        return False
    return any(key in raw for key in ("fir_number", "accused", "occurred_at", "seizures"))


def _loads(text: str) -> tuple[object | None, str | None]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned), None
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON ({exc.msg})"


def _dump(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _auth_headers(result: ProviderResult) -> list[str]:
    raw = result.raw if isinstance(result.raw, dict) else {}
    header = raw.get("auth_header")
    if isinstance(header, str) and header:
        return [header]
    return []


def _add_usage(left: dict, right: dict) -> dict:
    combined = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if key in left or key in right:
            combined[key] = int(left.get(key) or 0) + int(right.get(key) or 0)
    for key in ("cached_tokens", "reasoning_tokens"):
        if key in left or key in right:
            combined[key] = int(left.get(key) or 0) + int(right.get(key) or 0)
    return combined


def _verify(
    candidates: list[Candidate], text: str, ocr_spans: list[dict]
) -> tuple[list[dict], list[dict], list[dict]]:
    kept: list[dict] = []
    dropped: list[dict] = []
    spans: list[dict] = []
    for item in candidates:
        found = locate(text, item.source)
        if found is None:
            dropped.append(
                {"path": item.path, "reason": "source_not_found", "source": item.source}
            )
            continue
        start, end = found
        page, box = span_at(ocr_spans, start)
        normalised, note = check_value(item.path, item.value)
        kept.append(
            {
                "path": item.path,
                "value": item.value,
                "normalised": normalised,
                "confidence": item.confidence,
                "source": item.source,
                "start_offset": start,
                "end_offset": end,
                "page": page,
                "box": box,
                "transliteration": item.transliteration,
                "validation": "flagged" if note else "ok",
                "validation_note": note,
            }
        )
        spans.append(
            {
                "path": item.path,
                "start_offset": start,
                "end_offset": end,
                "page": page,
                "box": box,
            }
        )
    return kept, dropped, spans


def _summary(kept: list[dict], dropped: list[dict]) -> str:
    lines = [f"{item['path']}: {item['value']}" for item in kept]
    if dropped:
        lines.append(f"Dropped {len(dropped)} fields with no source in the text.")
    return "\n".join(lines) if lines else "No fields were found."
