import time
from datetime import UTC, datetime
from uuid import UUID

from app.audit.service import record
from app.config import get_settings
from app.database import SessionLocal
from app.models import Document, DocumentStep
from app.providers.registry import build_providers
from app.storage.local import build_storage

SCAN_UNREADABLE = "This scan could not be read. Try a clearer image."
EXTRACT_FAILED = "The text could not be turned into fields."
FILE_MISSING = "The stored file could not be opened."


class ProcessingError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def process_document(document_id: UUID, actor_user_id: UUID) -> None:
    settings = get_settings()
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
            ocr_text = _run_step(
                db,
                document,
                actor_user_id=actor_user_id,
                attempt=attempt,
                step="ocr",
                provider_name=settings.ocr_provider,
                model_name=_model_name(settings, "ocr"),
                forced=forced == "ocr",
                forced_message=SCAN_UNREADABLE,
            )
            _run_step(
                db,
                document,
                actor_user_id=actor_user_id,
                attempt=attempt,
                step="extract",
                provider_name=settings.llm_provider,
                model_name=_model_name(settings, "llm"),
                forced=forced == "extract",
                forced_message=EXTRACT_FAILED,
                ocr_text=ocr_text,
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


def _model_name(settings, kind: str) -> str:
    if kind == "ocr":
        if settings.ocr_provider == "mock":
            return settings.mock_ocr_model
        return settings.sarvam_ocr_model or "unset"
    if settings.llm_provider == "mock":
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
) -> str:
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
        text = _call_provider(settings, document, step, ocr_text)
    except ProcessingError as exc:
        _finish_failed(db, document, row, actor_user_id, clock, exc.message, step, attempt)
        raise
    except Exception as exc:
        message = FILE_MISSING if step == "ocr" else EXTRACT_FAILED
        if str(exc):
            message = str(exc)
        _finish_failed(db, document, row, actor_user_id, clock, message, step, attempt)
        raise ProcessingError(message) from exc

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
        provider_name,
        model_name,
        step,
        attempt,
        duration_ms=row.duration_ms,
    )
    return text.text


def _call_provider(settings, document: Document, step: str, ocr_text: str | None):
    providers = build_providers(settings)
    if step == "ocr":
        path = build_storage(settings).path(document.storage_key)
        if not path.exists():
            raise ProcessingError(FILE_MISSING)
        return providers.ocr.extract_text(file_path=str(path), language=None)
    messages = [
        {
            "role": "user",
            "content": f"filename: {document.filename}\n\n{ocr_text or ''}",
        }
    ]
    return providers.llm.complete(messages=messages)


def _finish_failed(db, document, row, actor_user_id, clock, message, step, attempt) -> None:
    row.status = "failed"
    row.error_message = message
    row.finished_at = datetime.now(UTC)
    row.duration_ms = _elapsed(clock)
    db.commit()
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
    )


def _elapsed(clock: float) -> int:
    return int((time.perf_counter() - clock) * 1000)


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
