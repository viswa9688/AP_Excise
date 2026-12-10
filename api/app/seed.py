"""Create demo districts and users. Runs only when APP_ENV=dev."""

from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.config import Settings, get_settings
from app.database import SessionLocal
from app.models import District, User, UserDistrict
from app.register.stations import DISTRICTS as REGISTER_DISTRICTS

DEMO_PASSWORD = "Demo@12345"

DISTRICTS = (
    ("VSP", "Visakhapatnam", "విశాఖపట్నం"),
    ("GNT", "Guntur", "గుంటూరు"),
    *REGISTER_DISTRICTS,
)


def require_dev(settings: Settings) -> None:
    if settings.app_env != "dev":
        raise SystemExit("Seed runs only when APP_ENV=dev")


def main() -> None:
    settings = get_settings()
    require_dev(settings)
    db = SessionLocal()
    try:
        districts = {
            code: _upsert_district(db, code, name_en, name_te)
            for code, name_en, name_te in DISTRICTS
        }
        db.flush()
        officer = _upsert_user(
            db,
            email="officer@example.com",
            legacy_email="officer@apexcise.local",
            full_name="Demo Officer",
            role="officer",
            # The crime register is East Godavari and Eluru, so the main demo
            # officer works where the data is.
            district_id=districts["EGD"].id,
        )
        supervisor = _upsert_user(
            db,
            email="supervisor@example.com",
            legacy_email="supervisor@apexcise.local",
            full_name="Demo Supervisor",
            role="supervisor",
            district_id=None,
        )
        for email, name, code in (
            ("officer.eg@example.com", "East Godavari Officer", "EGD"),
            ("officer.eluru@example.com", "Eluru Officer", "ELR"),
            ("officer.vsp@example.com", "Visakhapatnam Officer", "VSP"),
        ):
            _upsert_user(
                db,
                email=email,
                full_name=name,
                role="officer",
                district_id=districts[code].id,
            )
        _upsert_user(
            db,
            email="admin@example.com",
            legacy_email="admin@apexcise.local",
            full_name="Demo Admin",
            role="admin",
            district_id=None,
        )
        db.flush()
        _replace_supervisor_districts(
            db,
            supervisor,
            [district.id for district in districts.values()],
        )
        db.commit()
        print("Seeded demo users. Officer district:", officer.district_id)
        print("Dev password is documented in the README.")
    finally:
        db.close()


def _upsert_district(db: Session, code: str, name_en: str, name_te: str) -> District:
    district = db.query(District).filter(District.code == code).one_or_none()
    if district is None:
        district = District(code=code, name_en=name_en, name_te=name_te)
        db.add(district)
    else:
        district.name_en = name_en
        district.name_te = name_te
    return district


def _upsert_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: str,
    district_id,
    legacy_email: str | None = None,
) -> User:
    user = db.query(User).filter(User.email == email).one_or_none()
    if user is None and legacy_email is not None:
        user = db.query(User).filter(User.email == legacy_email).one_or_none()
        if user is not None:
            user.email = email
    password_hash = hash_password(DEMO_PASSWORD)
    if user is None:
        user = User(
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            role=role,
            district_id=district_id,
            is_active=True,
        )
        db.add(user)
    else:
        user.password_hash = password_hash
        user.full_name = full_name
        user.role = role
        user.district_id = district_id
        user.is_active = True
    return user


def _replace_supervisor_districts(db: Session, user: User, district_ids: list) -> None:
    db.query(UserDistrict).filter(UserDistrict.user_id == user.id).delete(synchronize_session=False)
    for district_id in district_ids:
        db.add(UserDistrict(user_id=user.id, district_id=district_id))


if __name__ == "__main__":
    main()
