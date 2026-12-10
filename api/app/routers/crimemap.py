import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.crimemap.service import crime_map
from app.database import get_db
from app.models import User

router = APIRouter(tags=["map"])

Kind = Literal["id_liquor", "duty_paid", "jaggery", "public", "toddy", "other"]


@router.get("/map/cases")
def get_crime_map(
    kind: Kind | None = None,
    year: int | None = Query(default=None, ge=2000, le=2100),
    repeat_only: bool = False,
    person_id: uuid.UUID | None = None,
    people: str | None = Query(default=None, max_length=1000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    group = _people(people)
    return crime_map(
        db,
        user,
        kind=kind,
        year=year,
        repeat_only=repeat_only,
        person_id=person_id,
        group=group,
    )


def _people(value: str | None) -> list[uuid.UUID] | None:
    """Comma-separated person ids, first the person the group is about. Bad ids are dropped."""
    found: list[uuid.UUID] = []
    for part in (value or "").split(",")[:25]:
        try:
            found.append(uuid.UUID(part.strip()))
        except ValueError:
            continue
    return found or None
