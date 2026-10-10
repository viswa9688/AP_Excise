import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.jwt import decode_access_token
from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import User, UserDistrict

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise APIError(401, "unauthorized", "Sign in is required.")
    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise APIError(401, "unauthorized", "Sign in is required.") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise APIError(401, "unauthorized", "Sign in is required.")
    return user


def ensure_role(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise APIError(403, "forbidden", "You do not have permission for this action.")


def require_roles(*roles: str) -> Callable[..., User]:
    def checker(user: User = Depends(get_current_user)) -> User:
        ensure_role(user, *roles)
        return user

    return checker


def assigned_district_ids(db: Session, user: User) -> set[uuid.UUID]:
    rows = db.query(UserDistrict.district_id).filter(UserDistrict.user_id == user.id).all()
    return {row[0] for row in rows}


def assert_district_access(db: Session, user: User, district_id: uuid.UUID) -> None:
    if user.role == "admin":
        return
    if user.role == "officer":
        if user.district_id == district_id:
            return
        raise APIError(403, "forbidden", "You do not have access to this district.")
    if user.role == "supervisor" and district_id in assigned_district_ids(db, user):
        return
    raise APIError(403, "forbidden", "You do not have access to this district.")
