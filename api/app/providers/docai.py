"""Sarvam Document AI digitise jobs.

The overview says JSON blocks include a bounding box. The results example only
shows page text. This module keeps boxes when a response has them, and page
text when it does not.
"""

import gzip
import io
import json
import time
import urllib.error
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from pypdf import PdfReader, PdfWriter

from app.officer_messages import (
    OCR_BUSY,
    OCR_KEY_MISSING,
    OCR_KEY_REJECTED,
    OCR_NO_CREDITS,
    OCR_TIMEOUT,
    OCR_TOO_LARGE,
    OCR_TOO_MANY_PAGES,
    OCR_UNSUPPORTED,
    SCAN_UNREADABLE,
)
from app.providers.base import ProviderResult
from app.providers.sarvam import SarvamCallError
from app.redact import redact

_PAGES_PER_JOB = 10
_BACKOFF_SECONDS = (6, 18)
_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


class SarvamOcrRateLimit(SarvamCallError):
    pass


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def digitise_file(ocr, file_path: str, language: str | None) -> ProviderResult:
    if not ocr.api_key.strip():
        raise SarvamCallError(OCR_KEY_MISSING, "key is not configured")
    path = Path(file_path)
    chosen = (language or ocr.language or "").strip()
    pieces = _chunks(path)
    pages: list[dict] = []
    job_ids: list[str] = []
    results: list[dict] = []
    usage = {"pages_total": 0, "pages_processed": 0, "pages_succeeded": 0, "pages_failed": 0}
    page_shift = 0
    auth_header = "api-subscription-key"
    for data, filename, content_type in pieces:
        job_pages, job_usage, job_id, auth_header, payload = _one_job(
            ocr, data, filename, content_type, chosen, auth_header
        )
        job_ids.append(job_id)
        results.append(_scrub(payload, ocr.api_key))
        _add_usage(usage, job_usage)
        highest = 0
        for page in job_pages:
            highest = max(highest, int(page["page"]))
            pages.append({**page, "page": int(page["page"]) + page_shift})
        page_shift += highest
    text, spans, positions = _assemble(pages)
    if not _has_text(text):
        raise SarvamCallError(
            SCAN_UNREADABLE,
            "digitise completed with no text",
            audit_extra={
                "page_count": usage["pages_processed"],
                "pages_failed": usage["pages_failed"],
            },
        )
    model = (ocr.model or "").strip() or "default"
    return ProviderResult(
        text=text,
        raw={
            "pages": [{"page": page["page"], "text": page["text"]} for page in pages],
            "usage": usage,
            "page_count": usage["pages_processed"],
            "job_ids": job_ids,
            "auth_header": auth_header,
            "positions": positions,
            "model": model,
            "results": results,
        },
        spans=spans,
    )


def _chunks(path: Path) -> list[tuple[bytes, str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".webp":
        raise SarvamCallError(OCR_UNSUPPORTED, "webp is not an accepted Document AI input")
    if suffix in _IMAGE_TYPES:
        return [(path.read_bytes(), path.name, _IMAGE_TYPES[suffix])]
    if suffix != ".pdf":
        raise SarvamCallError(OCR_UNSUPPORTED, f"unsupported type {suffix or 'unknown'}")
    try:
        reader = PdfReader(str(path))
        total = len(reader.pages)
    except Exception as exc:
        raise SarvamCallError(SCAN_UNREADABLE, f"pdf could not be opened: {exc}") from exc
    if total <= 0:
        raise SarvamCallError(SCAN_UNREADABLE, "pdf has no pages")
    if total <= _PAGES_PER_JOB:
        return [(path.read_bytes(), path.name, "application/pdf")]
    pieces = []
    for start in range(0, total, _PAGES_PER_JOB):
        writer = PdfWriter()
        for page in reader.pages[start : start + _PAGES_PER_JOB]:
            writer.add_page(page)
        buffer = io.BytesIO()
        writer.write(buffer)
        pieces.append((buffer.getvalue(), f"{path.stem}-p{start + 1}.pdf", "application/pdf"))
    return pieces


def _one_job(ocr, data: bytes, filename: str, content_type: str, language: str, auth_header: str):
    fields = [("output_format", "json")]
    if language:
        fields.append(("language", language))
    # Digitise rejects a model field. sarvam-vision is the pipeline name, not a parameter.
    body, content = _multipart(fields, ("file", filename, content_type, data))
    _status, payload, auth_header = _json_call(
        ocr,
        "POST",
        f"{ocr.base_url}/doc-ai/v1/job/digitise",
        auth_header,
        data=body,
        content_type=content,
        ok={200, 201},
    )
    job_id = payload.get("job_id") if isinstance(payload, dict) else None
    if not isinstance(job_id, str) or not job_id:
        raise SarvamCallError(SCAN_UNREADABLE, "digitise response had no job_id")
    job_status, usage, auth_header = _poll(ocr, job_id, auth_header)
    if job_status in {"failed", "rejected"}:
        raise SarvamCallError(
            SCAN_UNREADABLE,
            f"digitise job {job_status}",
            audit_extra={
                "page_count": usage.get("pages_processed"),
                "pages_failed": usage.get("pages_failed"),
            },
        )
    result, auth_header = _results(ocr, job_id, auth_header)
    result_usage = result.get("usage") if isinstance(result.get("usage"), dict) else usage
    pages = _pages_from_result(result)
    if not _has_box(pages):
        zipped = _download_zip(ocr, job_id, auth_header)
        if zipped is not None:
            _apply_zip_boxes(pages, zipped)
    return pages, result_usage, job_id, auth_header, result


def _poll(ocr, job_id: str, auth_header: str) -> tuple[str, dict, str]:
    deadline = _now(ocr) + ocr.timeout_seconds
    url = f"{ocr.base_url}/doc-ai/v1/job/{job_id}/status"
    while True:
        if _now(ocr) >= deadline:
            raise SarvamCallError(OCR_TIMEOUT, f"job {job_id} was still running")
        _status, payload, auth_header = _json_call(ocr, "GET", url, auth_header, ok={200})
        job_status = str(payload.get("status") or "").lower()
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        if job_status in {"completed", "partially_completed", "failed", "rejected"}:
            return job_status, usage, auth_header
        _sleep(ocr, ocr.poll_seconds)


def _results(ocr, job_id: str, auth_header: str) -> tuple[dict, str]:
    deadline = _now(ocr) + ocr.timeout_seconds
    url = f"{ocr.base_url}/doc-ai/v1/job/{job_id}/results?format=json"
    while True:
        if _now(ocr) >= deadline:
            raise SarvamCallError(OCR_TIMEOUT, f"results for {job_id} were not ready")
        status, body, auth_header = _request(ocr, "GET", url, auth_header)
        if status == 409:
            _sleep(ocr, ocr.poll_seconds)
            continue
        if status == 200 and body[:2] == b"PK":
            return _result_from_zip(body), auth_header
        payload = _decode(status, body, ocr.api_key, ok={200})
        if not isinstance(payload, dict):
            raise SarvamCallError(SCAN_UNREADABLE, "results were not a JSON object")
        return payload, auth_header


def _download_zip(ocr, job_id: str, auth_header: str) -> bytes | None:
    url = f"{ocr.base_url}/doc-ai/v1/job/{job_id}/download-url"
    try:
        _status, payload, auth_header = _json_call(ocr, "GET", url, auth_header, ok={200})
    except SarvamCallError:
        return None
    download = payload.get("url") if isinstance(payload, dict) else None
    if not isinstance(download, str) or not download:
        return None
    send_key = urlparse(download).netloc == urlparse(ocr.base_url).netloc
    try:
        status, body, _header = _request(
            ocr, "GET", download, auth_header if send_key else "", authenticated=send_key
        )
    except SarvamCallError:
        return None
    if status != 200:
        return None
    return body


def _json_call(
    ocr,
    method: str,
    url: str,
    auth_header: str,
    data=None,
    content_type=None,
    ok=frozenset({200}),
):
    status, body, auth_header = _request(
        ocr, method, url, auth_header, data=data, content_type=content_type
    )
    payload = _decode(status, body, ocr.api_key, ok=ok)
    if not isinstance(payload, dict):
        raise SarvamCallError(SCAN_UNREADABLE, f"HTTP {status}: response was not a JSON object")
    return status, payload, auth_header


def _request(
    ocr,
    method: str,
    url: str,
    auth_header: str,
    data=None,
    content_type=None,
    authenticated: bool = True,
):
    if not authenticated:
        status, body = _with_backoff(ocr, method, url, "", data, content_type)
        return status, body, ""
    kinds = ["bearer"] if auth_header == "bearer" else ["api-subscription-key", "bearer"]
    last_status, last_body = 0, b""
    used = auth_header or "api-subscription-key"
    for kind in kinds:
        status, body = _with_backoff(ocr, method, url, kind, data, content_type)
        last_status, last_body = status, body
        used = kind
        if status in {401, 403} and kind == "api-subscription-key":
            continue
        return status, body, used
    return last_status, last_body, used


def _with_backoff(ocr, method: str, url: str, kind: str, data, content_type: str | None):
    delays = (0, *_BACKOFF_SECONDS)
    status, body = 0, b""
    for index, delay in enumerate(delays):
        if delay:
            _sleep(ocr, delay)
        status, body = _send(ocr, method, url, kind, data, content_type)
        if status in {429, 503} and index < len(delays) - 1:
            continue
        return status, body
    return status, body


def _send(ocr, method: str, url: str, kind: str, data, content_type: str | None):
    _pace(ocr)
    headers = {"Accept": "application/json"}
    if kind == "bearer":
        headers["Authorization"] = f"Bearer {ocr.api_key}"
    elif kind == "api-subscription-key":
        headers["api-subscription-key"] = ocr.api_key
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=60) as response:
            return response.status, _inflate(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _inflate(exc.read())
    except (urllib.error.URLError, TimeoutError) as exc:
        reason = redact(str(getattr(exc, "reason", exc)), ocr.api_key)
        raise SarvamOcrRateLimit(OCR_BUSY, f"network: {reason}") from exc


def _inflate(body: bytes) -> bytes:
    # The results body is gzip. Status and the create response are plain JSON.
    if body[:2] != b"\x1f\x8b":
        return body
    try:
        return gzip.decompress(body)
    except gzip.BadGzipFile:
        return body


def _decode(status: int, body: bytes, api_key: str, ok: set[int]) -> dict:
    text = body.decode("utf-8", errors="replace")
    technical = f"HTTP {status}: {redact(text, api_key)[:1500]}"
    if status in ok:
        try:
            parsed = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError as exc:
            raise SarvamCallError(
                SCAN_UNREADABLE,
                f"HTTP {status}: response was not JSON ({exc.msg})",
            ) from exc
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    if status in {429, 503}:
        raise SarvamOcrRateLimit(OCR_BUSY, technical, status)
    if status in {401, 403}:
        raise SarvamCallError(OCR_KEY_REJECTED, technical, status)
    if status == 402:
        raise SarvamCallError(OCR_NO_CREDITS, technical, status)
    if status == 413:
        raise SarvamCallError(OCR_TOO_LARGE, technical, status)
    if status == 422:
        raise SarvamCallError(OCR_UNSUPPORTED, technical, status)
    if status == 400:
        lowered = text.lower()
        too_many = "page" in lowered or "invalid_request" in lowered
        message = OCR_TOO_MANY_PAGES if too_many else SCAN_UNREADABLE
        raise SarvamCallError(message, technical, status)
    raise SarvamCallError(SCAN_UNREADABLE, technical, status)


def _pages_from_result(payload: dict) -> list[dict]:
    documents = payload.get("documents")
    if not isinstance(documents, list):
        documents = [payload]
    pages = []
    for document in documents:
        if not isinstance(document, dict):
            continue
        raw_pages = document.get("pages")
        if not isinstance(raw_pages, list):
            continue
        for index, page in enumerate(raw_pages, start=1):
            if isinstance(page, dict):
                pages.append(_normalise_page(page, index))
    return pages


def _normalise_page(page: dict, fallback_number: int) -> dict:
    number = page.get("page_number") or page.get("page") or fallback_number
    try:
        page_number = int(number)
    except (TypeError, ValueError):
        page_number = fallback_number
    blocks = _blocks(page)
    if blocks:
        text = "\n".join(block["text"] for block in blocks if block["text"])
    else:
        content = page.get("content") if isinstance(page.get("content"), str) else ""
        text = _plain(content)
    return {"page": page_number, "text": text, "blocks": blocks}


def _blocks(page: dict) -> list[dict]:
    raw = None
    for key in ("blocks", "layout", "elements"):
        value = page.get(key)
        if isinstance(value, list):
            raw = value
            break
    if not raw:
        return []
    blocks = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = ""
        for key in ("text", "content"):
            if isinstance(item.get(key), str):
                text = _plain(item[key])
                break
        box = None
        for key in ("bounding_box", "bbox", "box", "bounds"):
            if item.get(key) is not None:
                box = item[key]
                break
        blocks.append({"text": text, "box": box})
    return blocks


def _result_from_zip(payload: bytes) -> dict:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise SarvamCallError(
            SCAN_UNREADABLE,
            "results were a zip file that could not be opened",
        ) from exc
    pages: dict[int, dict] = {}
    loose: list[str] = []
    for name in archive.namelist():
        if name.endswith("/"):
            continue
        lower = name.lower()
        data = archive.read(name)
        if lower.endswith(".json") and "page_" in lower:
            digits = "".join(char for char in Path(name).stem if char.isdigit())
            number = int(digits) if digits else 1
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeError):
                continue
            page = parsed if isinstance(parsed, dict) else {"blocks": parsed}
            page.setdefault("page_number", number)
            pages[number] = page
            continue
        if lower.endswith((".md", ".html", ".htm", ".txt")):
            loose.append(data.decode("utf-8", errors="replace"))
    if not pages and loose:
        pages[1] = {"page_number": 1, "content": "\n\n".join(loose)}
    return {"documents": [{"pages": [pages[number] for number in sorted(pages)]}]}


def _apply_zip_boxes(pages: list[dict], payload: bytes) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile:
        return
    found: dict[int, list[dict]] = {}
    for name in archive.namelist():
        if not name.endswith(".json") or "page_" not in name.lower():
            continue
        digits = "".join(ch for ch in Path(name).stem if ch.isdigit())
        if not digits:
            continue
        try:
            parsed = json.loads(archive.read(name).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeError):
            continue
        blocks = _blocks(parsed if isinstance(parsed, dict) else {"blocks": parsed})
        if blocks:
            found[int(digits)] = blocks
    for page in pages:
        blocks = found.get(int(page["page"]))
        if blocks:
            page["blocks"] = blocks


def _assemble(pages: list[dict]) -> tuple[str, list[dict], str]:
    parts: list[str] = []
    spans: list[dict] = []
    cursor = 0
    saw_box = False
    for index, page in enumerate(pages):
        if index:
            cursor += 2
        text = page["text"]
        blocks = [block for block in page.get("blocks") or [] if block.get("box") is not None]
        if blocks:
            saw_box = True
            search_from = 0
            for block in blocks:
                block_text = block.get("text") or ""
                found = text.find(block_text, search_from) if block_text else -1
                if found < 0:
                    start, end = cursor, cursor + len(text)
                else:
                    start = cursor + found
                    end = start + len(block_text)
                    search_from = found + len(block_text)
                spans.append(
                    {
                        "page": page["page"],
                        "start_offset": start,
                        "end_offset": end,
                        "box": block.get("box"),
                    }
                )
        else:
            spans.append(
                {
                    "page": page["page"],
                    "start_offset": cursor,
                    "end_offset": cursor + len(text),
                    "box": None,
                }
            )
        parts.append(text)
        cursor += len(text)
    return "\n\n".join(parts), spans, "boxes" if saw_box else "page_only"


def _plain(value: str) -> str:
    if "<" not in value:
        return value.strip()
    parser = _TextExtractor()
    parser.feed(value)
    return "".join(parser.parts).strip()


def _has_box(pages: list[dict]) -> bool:
    return any(
        block.get("box") is not None for page in pages for block in page.get("blocks") or []
    )


def _has_text(value: str) -> bool:
    return any(char.isalnum() for char in value)


def _add_usage(total: dict, extra: dict) -> None:
    for key in ("pages_total", "pages_processed", "pages_succeeded", "pages_failed"):
        total[key] = int(total.get(key) or 0) + int(extra.get(key) or 0)


def _multipart(fields: list[tuple[str, str]], file_field: tuple[str, str, str, bytes]):
    boundary = "----ufirdocai"
    name, filename, content_type, data = file_field
    chunks: list[bytes] = []
    for key, value in fields:
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
            ).encode()
        )
    chunks.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
        ).encode()
    )
    chunks.append(data)
    chunks.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _scrub(value, secret: str):
    if isinstance(value, str):
        return redact(value, secret)
    if isinstance(value, list):
        return [_scrub(item, secret) for item in value]
    if isinstance(value, dict):
        return {key: _scrub(item, secret) for key, item in value.items()}
    return value


def _pace(ocr) -> None:
    interval = getattr(ocr, "min_interval", 0) or 0
    last = getattr(ocr, "_last_request", 0) or 0
    if interval and last:
        gap = interval - (_now(ocr) - last)
        if gap > 0:
            _sleep(ocr, gap)
    ocr._last_request = _now(ocr)


def _sleep(ocr, seconds: float) -> None:
    sleeper = getattr(ocr, "_sleep", None)
    if sleeper is None:
        time.sleep(seconds)
    else:
        sleeper(seconds)


def _now(ocr) -> float:
    clock = getattr(ocr, "_now", None)
    if clock is None:
        return time.monotonic()
    return clock()

