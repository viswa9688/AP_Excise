import time
from datetime import UTC, datetime
from uuid import UUID

from app.audit.service import record
from app.config import get_settings
from app.database import SessionLocal
from app.extract.errors import ExtractError
from app.extract.service import extract_fields
from app.models import Document, DocumentStep
from app.officer_messages import EXTRACT_FAILED, FILE_MISSING, SCAN_UNREADABLE
from app.providers.registry import resolve_providers
from app.providers.sarvam import SarvamCallError
from app.redact import redact
from app.storage.local import build_storage

_AUDIT_KEYS = (
    "prompt_version",
    "prompt_tokens",
    "completion_tokens",
    "technical",
    "page_count",
    "pages_failed",
)


class ProcessingError(Exception):
    def __init__(
        self,
        message: str,
        technical: str | None = None,
        audit_extra: dict | None = None,
    ) -> None:
        self.message = message
        self.technical = technical
        self.audit_extra = audit_extra or {}
        self.stored = None
        super().__init__(message)


def process_document(document_id: UUID, actor_user_id: UUID) -> None:
    settings = get_settings()
    resolved = resolve_providers(settings)
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None or document.processing_status != "queued":
            return
        forced = document.simulate_failure
        now = datetime.now(UTC)
        document.simulate_failure = None
        document.processing_status = "running"
        document.attempt_count += 1
        document.started_at = now
        document.finished_at = None
        document.error_message = None
        db.commit()
        attempt = document.attempt_count
        try:
            ocr_result = _run_step(
                db,
                document,
                actor_user_id=actor_user_id,
                attempt=attempt,
                step="ocr",
                provider_name=resolved.ocr,
                model_name=_model_name(resolved.ocr, settings, "ocr"),
                forced=forced == "ocr",
                forced_message=SCAN_UNREADABLE,
            )
            _run_step(
                db,
                document,
                actor_user_id=actor_user_id,
                attempt=attempt,
                step="extract",
                provider_name=resolved.llm,
                model_name=_model_name(resolved.llm, settings, "llm"),
                forced=forced == "extract",
                forced_message=EXTRACT_FAILED,
                ocr_text=ocr_result.text,
                ocr_spans=ocr_result.spans,
            )
        except ProcessingError as exc:
            document.processing_status = "failed"
            document.error_message = exc.message
            document.finished_at = datetime.now(UTC)
            db.commit()
            return
        document.processing_status = "done"
        document.error_message = None
        document.finished_at = datetime.now(UTC)
        db.commit()
    finally:
        db.close()


def _model_name(provider_name: str, settings, kind: str) -> str:
    if kind == "ocr":
        if provider_name == "mock":
            return settings.mock_ocr_model
        return settings.sarvam_ocr_model or "unset"
    if provider_name == "mock":
        return settings.mock_llm_model
    return settings.sarvam_llm_model or "unset"


def _run_step(
    db,
    document: Document,
    *,
    actor_user_id: UUID,
    attempt: int,
    step: str,
    provider_name: str,
    model_name: str,
    forced: bool,
    forced_message: str,
    ocr_text: str | None = None,
    ocr_spans: list[dict] | None = None,
):
    settings = get_settings()
    started = datetime.now(UTC)
    clock = time.perf_counter()
    row = DocumentStep(
        document_id=document.id,
        attempt_number=attempt,
        step=step,
        status="running",
        provider=provider_name,
        model_name=model_name,
        started_at=started,
        spans=[],
    )
    db.add(row)
    db.commit()
    _audit(
        db,
        document,
        actor_user_id,
        "document.step_started",
        provider_name,
        model_name,
        step,
        attempt,
    )
    try:
        if provider_name == "mock" and settings.mock_step_delay_seconds > 0:
            time.sleep(settings.mock_step_delay_seconds)
        if forced:
            raise ProcessingError(forced_message)
        text = _call_provider(settings, document, step, model_name, ocr_text, ocr_spans)
    except ProcessingError as exc:
        _finish_failed(
            db,
            document,
            row,
            actor_user_id,
            clock,
            exc.message,
            step,
            attempt,
            technical=exc.technical,
            audit_extra=exc.audit_extra,
        )
        raise
    except ExtractError as exc:
        _finish_failed(
            db,
            document,
            row,
            actor_user_id,
            clock,
            exc.message,
            step,
            attempt,
            technical=exc.technical,
            audit_extra=exc.audit_extra,
            stored=exc.stored,
        )
        raise ProcessingError(exc.message, technical=exc.technical) from exc
    except SarvamCallError as exc:
        _finish_failed(
            db,
            document,
            row,
            actor_user_id,
            clock,
            exc.officer_message,
            step,
            attempt,
            technical=exc.technical,
            audit_extra=exc.audit_extra,
        )
        raise ProcessingError(exc.officer_message, technical=exc.technical) from exc
    except Exception as exc:
        message = FILE_MISSING if step == "ocr" else EXTRACT_FAILED
        if str(exc):
            message = str(exc)
        _finish_failed(db, document, row, actor_user_id, clock, message, step, attempt)
        raise ProcessingError(message) from exc

    reported = text.raw.get("model") if isinstance(text.raw, dict) else None
    if isinstance(reported, str) and reported.strip():
        row.model_name = reported.strip()
    row.status = "done"
    row.plain_text = text.text
    row.raw_output = text.raw
    row.spans = text.spans
    row.finished_at = datetime.now(UTC)
    row.duration_ms = _elapsed(clock)
    db.commit()
    _audit(
        db,
        document,
        actor_user_id,
        "document.step_finished",
        row.provider,
        row.model_name,
        step,
        attempt,
        duration_ms=row.duration_ms,
        extra=_audit_extra_from_raw(text.raw),
    )
    return text


def _call_provider(settings, document: Document, step: str, model_name: str, ocr_text, ocr_spans):
    resolved = resolve_providers(settings)
    if step == "ocr":
        path = build_storage(settings).path(document.storage_key)
        if not path.exists():
            raise ProcessingError(FILE_MISSING)
        return resolved.providers.ocr.extract_text(file_path=str(path), language=None)

    def chat(messages, response_format=None):
        return resolved.providers.llm.complete(messages=messages, response_format=response_format)

    return extract_fields(
        ocr_text=ocr_text or "",
        filename=document.filename,
        chat=chat,
        model_name=model_name,
        ocr_spans=ocr_spans,
    )


def _finish_failed(
    db,
    document,
    row,
    actor_user_id,
    clock,
    message,
    step,
    attempt,
    technical: str | None = None,
    audit_extra: dict | None = None,
    stored: dict | None = None,
) -> None:
    secret = get_settings().sarvam_api_key
    cleaned = redact(technical, secret)[:2000] if technical else None
    row.status = "failed"
    row.error_message = message
    row.finished_at = datetime.now(UTC)
    row.duration_ms = _elapsed(clock)
    if stored or cleaned:
        row.raw_output = dict(stored or {})
        if cleaned:
            row.raw_output["technical"] = cleaned
    db.commit()
    extra = dict(audit_extra or {})
    if cleaned:
        extra["technical"] = cleaned
    _audit(
        db,
        document,
        actor_user_id,
        "document.step_failed",
        row.provider,
        row.model_name,
        step,
        attempt,
        duration_ms=row.duration_ms,
        error=message,
        extra=extra,
    )


def _elapsed(clock: float) -> int:
    return int((time.perf_counter() - clock) * 1000)


def _audit_extra_from_raw(raw: dict) -> dict:
    extra: dict = {}
    if raw.get("prompt_version"):
        extra["prompt_version"] = raw["prompt_version"]
    if raw.get("page_count") is not None:
        extra["page_count"] = raw["page_count"]
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}
    for key in ("prompt_tokens", "completion_tokens", "pages_failed"):
        if usage.get(key) is not None:
            extra[key] = usage[key]
    return extra


def _audit(
    db,
    document: Document,
    actor_user_id: UUID,
    action: str,
    provider: str,
    model: str,
    step: str,
    attempt: int,
    duration_ms: int | None = None,
    error: str | None = None,
    extra: dict | None = None,
) -> None:
    detail: dict = {
        "provider": provider,
        "model": model,
        "step": step,
        "attempt": attempt,
    }
    if duration_ms is not None:
        detail["duration_ms"] = duration_ms
    if error is not None:
        detail["error"] = error
    for key in _AUDIT_KEYS:
        if extra and extra.get(key) is not None:
            detail[key] = extra[key]
    record(
        db,
        actor_user_id=actor_user_id,
        action=action,
        entity_type="document",
        entity_id=document.id,
        district_id=document.district_id,
        detail=detail,
    )
    db.commit()
