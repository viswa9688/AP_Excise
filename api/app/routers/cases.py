import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.cases.service import (
    attach_document,
    case_filters,
    create_case,
    detach_document,
    list_cases,
    overview,
    update_case,
)
from app.dashboard import get_dashboard
from app.database import get_db
from app.drafts.service import (
    add_diary_entry,
    approve_draft,
    create_draft,
    edit_block,
    export_draft,
    list_drafts,
    reopen_draft,
)
from app.errors import APIError
from app.fir.service import download_fir, get_fir
from app.models import User
from app.schemas import (
    CaseAttach,
    CaseCreate,
    CaseOut,
    CaseWrite,
    SectionDecisionIn,
    SummaryFlag,
)
from app.statutes.service import decide_section, generate_sections, get_sections
from app.summaries.service import decide_summary, flag_summary, generate_summary, get_summary

router = APIRouter(tags=["cases"])


class DraftCreate(BaseModel):
    kind: str


class DraftEdit(BaseModel):
    block_id: str
    text: str = ""


class DiaryEntryIn(BaseModel):
    entry_date: str = Field(min_length=1)
    text: str = Field(min_length=1)


@router.get("/dashboard")
def get_home(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_dashboard(db, user)


@router.get("/cases", response_model=list[CaseOut])
def get_cases(
    response: Response,
    district_id: uuid.UUID | None = None,
    station_id: uuid.UUID | None = None,
    status: str | None = None,
    nature: str | None = None,
    q: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows, total = list_cases(
        db,
        user,
        district_id=district_id,
        station_id=station_id,
        status=status,
        nature=nature,
        query=q,
        limit=limit,
        offset=offset,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/cases/filters")
def get_case_filters(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return case_filters(db, user)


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
        offence_on=body.offence_on,
        nature_of_crime=body.nature_of_crime,
        latitude=body.latitude,
        longitude=body.longitude,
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
        offence_on=body.offence_on,
        nature_of_crime=body.nature_of_crime,
        latitude=body.latitude,
        longitude=body.longitude,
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


@router.get("/cases/{case_id}/summary")
def get_case_summary(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_summary(db, user, case_id)


@router.post("/cases/{case_id}/summary")
def post_case_summary(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return generate_summary(db, user, case_id)


@router.post("/cases/{case_id}/summary/{summary_id}/approve")
def post_case_summary_approve(
    case_id: uuid.UUID,
    summary_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return decide_summary(db, user, case_id, summary_id, "approved")


@router.post("/cases/{case_id}/summary/{summary_id}/reject")
def post_case_summary_reject(
    case_id: uuid.UUID,
    summary_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return decide_summary(db, user, case_id, summary_id, "rejected")


@router.get("/cases/{case_id}/sections")
def get_case_sections(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_sections(db, user, case_id)


@router.post("/cases/{case_id}/sections")
def post_case_sections(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return generate_sections(db, user, case_id)


@router.post("/cases/{case_id}/sections/{set_id}/suggestions/{suggestion_id}")
def post_case_section_decision(
    case_id: uuid.UUID,
    set_id: uuid.UUID,
    suggestion_id: str,
    body: SectionDecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return decide_section(db, user, case_id, set_id, suggestion_id, body.decision, body.reason)


@router.post("/cases/{case_id}/summary/{summary_id}/flags")
def post_case_summary_flag(
    case_id: uuid.UUID,
    summary_id: uuid.UUID,
    body: SummaryFlag,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return flag_summary(db, user, case_id, summary_id, body.claim_id, body.comment)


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


@router.get("/cases/{case_id}/drafts")
def get_drafts(
    case_id: uuid.UUID,
    kind: str = "chargesheet",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_drafts(db, user, case_id, kind)


@router.post("/cases/{case_id}/drafts", status_code=201)
def post_draft(
    case_id: uuid.UUID,
    body: DraftCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return create_draft(db, user, case_id, body.kind)


@router.patch("/cases/{case_id}/drafts/{draft_id}")
def patch_draft(
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    body: DraftEdit,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return edit_block(db, user, case_id, draft_id, body.block_id, body.text)


@router.post("/cases/{case_id}/drafts/{draft_id}/entries", status_code=201)
def post_diary_entry(
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    body: DiaryEntryIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_diary_entry(db, user, case_id, draft_id, body.entry_date, body.text)


@router.post("/cases/{case_id}/drafts/{draft_id}/approve")
def post_draft_approve(
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return approve_draft(db, user, case_id, draft_id)


@router.post("/cases/{case_id}/drafts/{draft_id}/reopen", status_code=201)
def post_draft_reopen(
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return reopen_draft(db, user, case_id, draft_id)


@router.get("/cases/{case_id}/drafts/{draft_id}/export")
def get_draft_export(
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    file_format: str = "pdf",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    payload, media, filename = export_draft(db, user, case_id, draft_id, file_format)
    return Response(
        content=payload,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cases/{case_id}/fir")
def get_case_fir(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_fir(db, user, case_id)


@router.get("/cases/{case_id}/fir/export")
def get_case_fir_export(
    case_id: uuid.UUID,
    file_format: str = "pdf",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    payload, media, filename = download_fir(db, user, case_id, file_format)
    return Response(
        content=payload,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/documents/{document_id}/case")
def delete_document_case(
    document_id: uuid.UUID,
    confirm: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return detach_document(db, user, case_id=None, document_id=document_id, confirm=confirm)
