import uuid
from datetime import UTC, datetime

from app.auth.passwords import hash_password
from app.models import (
    Appearance,
    AuditLog,
    Case,
    District,
    Document,
    Person,
    ResolutionDecision,
    User,
)
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _district(db: Session, name: str) -> District:
    district = District(
        code=f"D{uuid.uuid4().hex[:8].upper()}",
        name_en=name,
        name_te=name,
    )
    db.add(district)
    db.flush()
    return district


def _user(db: Session, district: District) -> User:
    user = User(
        email=f"officer-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name="Officer",
        role="officer",
        district_id=district.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _document(
    db: Session,
    district: District,
    user: User,
    *,
    filename: str,
    review: str = "open",
    processing: str = "done",
    reviewed_at: datetime | None = None,
) -> Document:
    document = Document(
        district_id=district.id,
        storage_key=f"dash-{uuid.uuid4().hex}",
        filename=filename,
        content_type="application/pdf",
        byte_size=4,
        uploaded_by=user.id,
        processing_status=processing,
        review_status=review,
        reviewed_by=user.id if review == "reviewed" else None,
        reviewed_at=reviewed_at,
    )
    db.add(document)
    db.flush()
    return document


def _appearance(db: Session, document: Document, path: str) -> Appearance:
    person = Person()
    db.add(person)
    db.flush()
    row = Appearance(
        person_id=person.id,
        document_id=document.id,
        district_id=document.district_id,
        accused_path=path,
        facts={"name": "Sample"},
        status="active",
    )
    db.add(row)
    db.flush()
    return row


def _queue(db: Session, left: Appearance, right: Appearance, actor: User) -> None:
    db.add(
        ResolutionDecision(
            kind="queue",
            score=40,
            reason_codes=["name"],
            against_codes=[],
            pair=[
                {"document_id": str(left.document_id), "accused_path": left.accused_path},
                {"document_id": str(right.document_id), "accused_path": right.accused_path},
            ],
            moved=[],
            left_appearance_id=left.id,
            right_appearance_id=right.id,
            actor_user_id=actor.id,
        )
    )


def test_officer_dashboard_excludes_another_district(db: Session, client: TestClient) -> None:
    home = _district(db, "Visakhapatnam")
    away = _district(db, "Guntur")
    officer = _user(db, home)
    waiting = _document(db, home, officer, filename="home-open.pdf", review="open")
    reviewed = _document(
        db,
        home,
        officer,
        filename="home-reviewed.pdf",
        review="reviewed",
        reviewed_at=datetime(2026, 10, 1, tzinfo=UTC),
    )
    _document(db, home, officer, filename="home-queued.pdf", review="open", processing="queued")
    hidden = _document(db, away, officer, filename="away-open.pdf", review="open")
    db.add(Case(district_id=home.id, fir_number="HOME/1", status="open", created_by=officer.id))
    db.add(
        Case(
            district_id=away.id,
            fir_number="AWAY/1",
            status="under_investigation",
            created_by=officer.id,
        )
    )
    home_left = _appearance(db, reviewed, "accused.0")
    home_right = _appearance(db, waiting, "accused.0")
    away_left = _appearance(db, hidden, "accused.0")
    away_other = _document(db, away, officer, filename="away-pair.pdf", review="reviewed")
    away_right = _appearance(db, away_other, "accused.0")
    _queue(db, home_left, home_right, officer)
    _queue(db, away_left, away_right, officer)
    db.commit()

    login = client.post(
        "/auth/login",
        json={"email": officer.email, "password": "correct-password"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    db.expire_all()
    before = db.query(AuditLog).count()
    response = client.get("/dashboard", headers={"Authorization": f"Bearer {token}"})
    db.expire_all()
    assert db.query(AuditLog).count() == before
    assert response.status_code == 200
    body = response.json()
    assert body["waiting_review"] == 1
    assert body["cases_by_status"]["open"] == 1
    assert body["cases_by_status"]["under_investigation"] == 0
    assert body["queue_waiting"] == 1
    names = [item["filename"] for item in body["recent"]]
    assert "home-open.pdf" in names
    assert "home-reviewed.pdf" in names
    assert "away-open.pdf" not in names
    assert "away-pair.pdf" not in names
    kinds = {item["filename"]: item["kind"] for item in body["recent"]}
    assert kinds["home-reviewed.pdf"] in {"upload", "review"}
    reviewed = [item for item in body["recent"] if item["filename"] == "home-reviewed.pdf"]
    assert any(item["kind"] == "review" for item in reviewed)
