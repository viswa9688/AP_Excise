from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.jwt import create_access_token
from app.auth.passwords import verify_password
from app.auth.permissions import get_current_user
from app.auth.rate_limit import login_rate_limiter
from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import District, User, UserDistrict
from app.schemas import DistrictOut, LoginRequest, PreferencesUpdate, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def user_out(db: Session, user: User) -> UserOut:
    district = None
    districts: list[DistrictOut] = []
    if user.role == "officer" and user.district is not None:
        district = DistrictOut.model_validate(user.district)
    elif user.role == "supervisor":
        rows = (
            db.query(District)
            .join(UserDistrict, UserDistrict.district_id == District.id)
            .filter(UserDistrict.user_id == user.id)
            .order_by(District.code)
            .all()
        )
        districts = [DistrictOut.model_validate(row) for row in rows]
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        is_active=user.is_active,
        district=district,
        districts=districts,
        locale=user.locale,  # type: ignore[arg-type]
        font_scale=user.font_scale,  # type: ignore[arg-type]
        high_contrast=user.high_contrast,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    email = body.email.strip().lower()
    ip = request.client.host if request.client is not None else "unknown"
    login_rate_limiter.check(
        ip=ip,
        email=email,
        window_seconds=settings.login_rate_limit_window_seconds,
        per_ip=settings.login_rate_limit_per_ip,
        per_email=settings.login_rate_limit_per_email,
    )
    user = db.query(User).filter(User.email == email).one_or_none()
    password_ok = user is not None and verify_password(body.password, user.password_hash)
    if user is None or not user.is_active or not password_ok:
        record(
            db,
            actor_user_id=user.id if user is not None else None,
            action="auth.login_failed",
            entity_type="user" if user is not None else None,
            entity_id=user.id if user is not None else None,
            detail={"email": email},
        )
        db.commit()
        raise APIError(401, "invalid_credentials", "Invalid email or password.")
    record(
        db,
        actor_user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        district_id=user.district_id,
        detail={"email": email},
    )
    db.commit()
    token = create_access_token(user_id=user.id, role=user.role, settings=settings)
    return TokenResponse(access_token=token, user=user_out(db, user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return user_out(db, user)


@router.patch("/me/preferences", response_model=UserOut)
def update_preferences(
    body: PreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    user.locale = body.locale
    user.font_scale = body.font_scale
    user.high_contrast = body.high_contrast
    record(
        db,
        actor_user_id=user.id,
        action="user.preferences_updated",
        entity_type="user",
        entity_id=user.id,
        district_id=user.district_id,
        detail={
            "locale": body.locale,
            "font_scale": body.font_scale,
            "high_contrast": body.high_contrast,
        },
    )
    db.commit()
    return user_out(db, user)
