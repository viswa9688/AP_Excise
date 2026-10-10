import uuid

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.config import get_settings
from app.database import get_db
from app.errors import APIError
from app.models import User
from app.review.service import (
    add_row,
    complete_review,
    confirm_field,
    correct_field,
    remove_row,
    reopen_review,
    revert_field,
    review_view,
    reviewed_record,
)
from app.routers.documents import _visible_document
from app.schemas import AddRowIn, CorrectionIn, PathIn, RemoveIn, RevisionIn
from app.storage.local import build_storage

router = APIRouter(tags=["review"])


@router.get("/documents/{document_id}/file")
def read_document_file(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    document = _visible_document(db, user, document_id)
    store = build_storage(get_settings())
    try:
        handle = store.open(document.storage_key)
        try:
            data = handle.read()
        finally:
            handle.close()
    except OSError as exc:
        raise APIError(404, "not_found", "The stored file could not be opened.") from exc
    filename = _inline_name(document.filename)
    return Response(
        content=data,
        media_type=document.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{document_id}/review")
def read_review(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return review_view(db, document)


@router.get("/documents/{document_id}/reviewed-record")
def read_reviewed_record(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return reviewed_record(db, document)


@router.post("/documents/{document_id}/review/corrections")
def post_correction(
    document_id: uuid.UUID,
    body: CorrectionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return correct_field(
        db,
        user,
        document,
        path=body.path,
        value=body.value,
        reason=body.reason,
        expected_revision=body.expected_revision,
    )


@router.post("/documents/{document_id}/review/confirmations")
def post_confirmation(
    document_id: uuid.UUID,
    body: PathIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return confirm_field(
        db,
        user,
        document,
        path=body.path,
        expected_revision=body.expected_revision,
    )


@router.post("/documents/{document_id}/review/reverts")
def post_revert(
    document_id: uuid.UUID,
    body: PathIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return revert_field(
        db,
        user,
        document,
        path=body.path,
        expected_revision=body.expected_revision,
    )


@router.post("/documents/{document_id}/review/rows")
def post_row(
    document_id: uuid.UUID,
    body: AddRowIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return add_row(
        db,
        user,
        document,
        group=body.group,
        values=body.values,
        aliases=body.aliases,
        sources=body.sources,
        reason=body.reason,
        expected_revision=body.expected_revision,
    )


@router.post("/documents/{document_id}/review/rows/remove")
def post_remove_row(
    document_id: uuid.UUID,
    body: RemoveIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return remove_row(
        db,
        user,
        document,
        path=body.path,
        reason=body.reason,
        expected_revision=body.expected_revision,
    )


@router.post("/documents/{document_id}/review/complete")
def post_complete(
    document_id: uuid.UUID,
    body: RevisionIn,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    result = complete_review(db, user, document, expected_revision=body.expected_revision)
    from app.resolve.service import resolve_document_job

    background_tasks.add_task(resolve_document_job, str(document_id), str(user.id))
    return result


@router.post("/documents/{document_id}/review/reopen")
def post_reopen(
    document_id: uuid.UUID,
    body: RevisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = _visible_document(db, user, document_id)
    return reopen_review(db, user, document, expected_revision=body.expected_revision)


def _inline_name(filename: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in "._-" else "_" for char in filename)
    return cleaned or "document"
