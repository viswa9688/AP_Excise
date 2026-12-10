import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.database import get_db
from app.graph.service import person_history, person_network
from app.models import User
from app.resolve.insights import MAX_PAGE, PAGE, people_overview, person_connections
from app.resolve.service import (
    confirm_link,
    get_person,
    later_link,
    list_people,
    list_queue,
    merge_people,
    reject_link,
    resolution_status,
    split_appearance,
    undo_decision,
)

router = APIRouter(tags=["people"])


class MergeIn(BaseModel):
    other_person_id: uuid.UUID


@router.get("/people/status")
def get_status(_user: User = Depends(get_current_user)) -> dict:
    return resolution_status()


@router.get("/people")
def get_people(
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_people(db, user, q)


@router.get("/people/overview")
def get_people_overview(
    q: str | None = None,
    min_cases: int = Query(1, ge=1, le=50),
    sort: Literal["cases", "recent", "name"] = "cases",
    limit: int = Query(PAGE, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0, le=100_000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return people_overview(
        db, user, query=q, min_cases=min_cases, sort=sort, limit=limit, offset=offset
    )


@router.get("/people/{person_id}/connections")
def get_connections(
    person_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    get_person(db, user, person_id)  # 404 unless the person is visible
    return person_connections(db, user, person_id)


@router.get("/people/queue")
def get_queue(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return list_queue(db, user)


@router.get("/people/{person_id}/history")
def get_history(
    person_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return person_history(db, user, person_id)


@router.get("/people/{person_id}/network")
def get_network(
    person_id: uuid.UUID,
    limit: int | None = None,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return person_network(db, user, person_id, limit=limit, expand=expand)


@router.get("/people/{person_id}")
def get_one(
    person_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_person(db, user, person_id)


@router.post("/people/queue/{decision_id}/confirm")
def post_confirm(
    decision_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return confirm_link(db, user, decision_id)


@router.post("/people/queue/{decision_id}/reject")
def post_reject(
    decision_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return reject_link(db, user, decision_id)


@router.post("/people/queue/{decision_id}/later")
def post_later(
    decision_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return later_link(db, user, decision_id)


@router.post("/people/{person_id}/merge")
def post_merge(
    person_id: uuid.UUID,
    body: MergeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return merge_people(db, user, person_id, body.other_person_id)


@router.post("/people/appearances/{appearance_id}/split")
def post_split(
    appearance_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return split_appearance(db, user, appearance_id)


@router.post("/people/decisions/{decision_id}/undo")
def post_undo(
    decision_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return undo_decision(db, user, decision_id)
