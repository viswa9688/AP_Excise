from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.permissions import get_current_user
from app.database import get_db
from app.models import User
from app.statutes.load import list_corpora

router = APIRouter(tags=["statutes"])


@router.get("/statutes")
def get_statutes(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_corpora(db, user)
