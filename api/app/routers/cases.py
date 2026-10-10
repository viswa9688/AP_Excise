import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.cases.service import (
    attach_document,
    create_case,
    detach_document,
    list_cases,
    overview,
    update_case,
)
from app.database import get_db
from app.errors import APIError
from app.models import User
from app.schemas import CaseAttach, CaseCreate, CaseOut, CaseWrite

router = APIRouter(tags=["cases"])


@router.get("/cases", response_model=list[CaseOut])
def get_cases(
    district_id: uuid.UUID | None = None,
    status: str | None = None,
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_cases(db, user, district_id=district_id, status=status, query=q)


@router.post("/cases", status_code=201)
def post_case(
    body: CaseCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return create_case(
        db,
        user,
        district_id=body.district_id,
        fir_number=body.fir_number,
        title=body.title,
    )


@router.get("/cases/{case_id}")
def get_case(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return overview(db, user, case_id)


@router.patch("/cases/{case_id}")
def patch_case(
    case_id: uuid.UUID,
    body: CaseWrite,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return update_case(
        db,
        user,
        case_id,
        fir_number=body.fir_number,
        title=body.title,
        status=body.status,
        fields_set=set(body.model_fields_set),
    )


@router.post("/cases/{case_id}/documents")
def post_case_document(
    case_id: uuid.UUID,
    body: CaseAttach,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if body.document_id is None:
        raise APIError(400, "invalid_case", "Choose a document.")
    return attach_document(
        db,
        user,
        case_id=case_id,
        document_id=body.document_id,
        confirm=body.confirm,
    )


@router.delete("/cases/{case_id}/documents/{document_id}")
def delete_case_document(
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    confirm: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return detach_document(
        db,
        user,
        case_id=case_id,
        document_id=document_id,
        confirm=confirm,
    )


@router.post("/documents/{document_id}/case")
def post_document_case(
    document_id: uuid.UUID,
    body: CaseAttach,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if body.case_id is None:
        raise APIError(400, "invalid_case", "Choose a case.")
    return attach_document(
        db,
        user,
        case_id=body.case_id,
        document_id=document_id,
        confirm=body.confirm,
    )


@router.delete("/documents/{document_id}/case")
def delete_document_case(
    document_id: uuid.UUID,
    confirm: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return detach_document(
        db, user, case_id=None, document_id=document_id, confirm=confirm
    )
