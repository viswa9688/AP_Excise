import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from sqlalchemy import false
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import assert_district_access, assigned_district_ids, get_current_user
from app.config import get_settings
from app.database import get_db
from app.errors import APIError
from app.files import validate_upload
from app.models import Case, District, Document, DocumentStep, User
from app.processing import process_document
from app.providers.registry import resolve_providers
from app.schemas import (
    CaseOut,
    DistrictOut,
    DocumentDetailOut,
    DocumentOut,
    DocumentStepOut,
    ProviderStatusOut,
)
from app.storage.local import build_storage

router = APIRouter(tags=["documents"])


@router.get("/districts", response_model=list[DistrictOut])
def list_districts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[District]:
    query = db.query(District)
    if user.role == "officer":
        query = query.filter(District.id == user.district_id)
    elif user.role == "supervisor":
        ids = assigned_district_ids(db, user)
        query = query.filter(District.id.in_(ids)) if ids else query.filter(false())
    return query.order_by(District.code).all()


@router.get("/cases", response_model=list[CaseOut])
def list_cases(
    district_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Case]:
    assert_district_access(db, user, district_id)
    return db.query(Case).filter(Case.district_id == district_id).order_by(Case.fir_number).all()


@router.get("/providers", response_model=ProviderStatusOut)
def read_provider_status(
    request: Request,
    _user: User = Depends(get_current_user),
) -> dict:
    status = getattr(request.app.state, "provider_status", None)
    if status is None:
        resolved = resolve_providers(get_settings())
        status = {
            "ocr": resolved.ocr,
            "llm": resolved.llm,
            "ocr_notice": resolved.ocr_notice,
            "llm_notice": resolved.llm_notice,
        }
    return status


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    rows = (
        _visible_documents(db, user).order_by(Document.created_at.desc(), Document.id.desc()).all()
    )
    return [_summary(db, row) for row in rows]


@router.post("/documents", response_model=DocumentDetailOut, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    district_id: str = Form(...),
    case_id: str = Form(""),
    simulate_failure: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    district_uuid = _parse_uuid(district_id, "invalid_district", "Choose a district.")
    case_uuid = (
        _parse_uuid(case_id, "invalid_case", "Choose a valid case.") if case_id.strip() else None
    )
    forced = _failure_mode(simulate_failure)
    settings = get_settings()
    data = await _read_limited(file, settings.max_upload_bytes)
    safe_name, content_type = validate_upload(
        file.filename or "upload", data, settings.max_upload_bytes
    )
    assert_district_access(db, user, district_uuid)
    if case_uuid is not None:
        case = db.get(Case, case_uuid)
        if case is None or case.district_id != district_uuid:
            raise APIError(400, "case_district_mismatch", "That case is not in this district.")
    document_id = uuid.uuid4()
    storage_key = f"documents/{document_id}/{safe_name}"
    store = build_storage(settings)
    store.save(storage_key, data, content_type)
    document = Document(
        id=document_id,
        case_id=case_uuid,
        district_id=district_uuid,
        storage_key=storage_key,
        filename=safe_name,
        content_type=content_type,
        byte_size=len(data),
        uploaded_by=user.id,
        processing_status="queued",
        simulate_failure=forced,
        attempt_count=0,
    )
    try:
        db.add(document)
        record(
            db,
            actor_user_id=user.id,
            action="document.uploaded",
            entity_type="document",
            entity_id=document.id,
            district_id=document.district_id,
            detail={"filename": safe_name, "byte_size": len(data), "content_type": content_type},
        )
        db.commit()
    except Exception:
        db.rollback()
        store.delete(storage_key)
        raise
    background_tasks.add_task(process_document, document.id, user.id)
    return _detail(db, document)


@router.get("/documents/{document_id}", response_model=DocumentDetailOut)
def get_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    document = _visible_document(db, user, document_id)
    return _detail(db, document)


@router.post("/documents/{document_id}/retry", response_model=DocumentDetailOut)
def retry_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    document = _visible_document(db, user, document_id)
    if document.review_status in {"in_review", "reviewed"}:
        raise APIError(
            409,
            "review_started",
            "Review has started, so this document cannot be read again.",
        )
    if document.processing_status != "failed":
        raise APIError(409, "not_failed", "Only a failed document can be retried.")
    document.processing_status = "queued"
    document.error_message = None
    document.finished_at = None
    document.started_at = None
    record(
        db,
        actor_user_id=user.id,
        action="document.retry",
        entity_type="document",
        entity_id=document.id,
        district_id=document.district_id,
        detail={"previous_attempt": document.attempt_count},
    )
    db.commit()
    background_tasks.add_task(process_document, document.id, user.id)
    return _detail(db, document)


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise APIError(413, "file_too_large", "The file is larger than 15 MB.")
        chunks.append(chunk)
    return b"".join(chunks)


def _failure_mode(value: str) -> str | None:
    cleaned = value.strip()
    if cleaned == "":
        return None
    if cleaned not in {"ocr", "extract"}:
        raise APIError(400, "invalid_failure_mode", "Choose a demo failure of OCR or extraction.")
    return cleaned


def _parse_uuid(value: str, code: str, message: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise APIError(400, code, message) from exc


def _visible_documents(db: Session, user: User):
    query = db.query(Document)
    if user.role == "admin":
        return query
    if user.role == "officer":
        return query.filter(Document.district_id == user.district_id)
    ids = assigned_district_ids(db, user)
    if not ids:
        return query.filter(false())
    return query.filter(Document.district_id.in_(ids))


def _visible_document(db: Session, user: User, document_id: uuid.UUID) -> Document:
    document = _visible_documents(db, user).filter(Document.id == document_id).one_or_none()
    if document is None:
        raise APIError(404, "not_found", "Document not found.")
    return document


def _summary(db: Session, document: Document) -> DocumentOut:
    district = db.get(District, document.district_id)
    if district is None:
        raise APIError(404, "not_found", "Document not found.")
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        byte_size=document.byte_size,
        district=DistrictOut.model_validate(district),
        case_id=document.case_id,
        processing_status=document.processing_status,  # type: ignore[arg-type]
        error_message=document.error_message,
        attempt_count=document.attempt_count,
        started_at=document.started_at,
        finished_at=document.finished_at,
        created_at=document.created_at,
        review_status=document.review_status,  # type: ignore[arg-type]
        review_revision=document.review_revision,
    )


def _detail(db: Session, document: Document) -> DocumentDetailOut:
    summary = _summary(db, document)
    steps = (
        db.query(DocumentStep)
        .filter(DocumentStep.document_id == document.id)
        .order_by(DocumentStep.attempt_number, DocumentStep.started_at)
        .all()
    )
    return DocumentDetailOut(
        **summary.model_dump(),
        steps=[DocumentStepOut.model_validate(step) for step in steps],
    )
