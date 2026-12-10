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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return crime_map(db, user, kind=kind, year=year, repeat_only=repeat_only, person_id=person_id)
