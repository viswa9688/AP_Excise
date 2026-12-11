import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.database import get_db
from app.library.service import ask, library_file, list_library
from app.models import User

router = APIRouter(prefix="/library", tags=["library"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = Field(default_factory=list, max_length=12)
    language: Literal["en", "te"] = "en"
    # The person or case the conversation is about, so a follow-up such as "where do his
    # associates sell?" or "what is still pending?" needs no name or FIR number.
    person_id: uuid.UUID | None = None
    case_id: uuid.UUID | None = None
    focus: (
        Literal[
            "summary",
            "network",
            "geography",
            "cross_border",
            "role",
            "timeline",
            "wanted",
            "actions",
            "accused",
            "links",
            "location",
            "seizure",
            "similar",
            "todo",
            "inquiry",
        ]
        | None
    ) = None


@router.get("")
def get_library(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_library(db)


@router.post("/ask")
def post_ask(
    body: AskIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return ask(
        db,
        user,
        body.question,
        history=[turn.model_dump() for turn in body.history],
        language=body.language,
        person_id=body.person_id,
        case_id=body.case_id,
        focus=body.focus,
    )


@router.get("/{slug}/file")
def get_library_file(
    slug: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    path = library_file(db, slug)
    return FileResponse(path, media_type="application/pdf", filename=path.name)
