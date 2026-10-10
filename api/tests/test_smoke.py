import json
import uuid
from datetime import UTC, datetime

import pytest
from app.auth.passwords import hash_password
from app.auth.permissions import assert_district_access, ensure_role
from app.config import DEV_JWT_SECRET, Settings, assert_production_safe
from app.errors import APIError
from app.models import District, Document, User, UserDistrict
from app.providers.registry import build_providers
from app.seed import require_dev
from app.startup import INTERRUPTED_MESSAGE, QUEUED_ABANDONED_MESSAGE, mark_interrupted_documents
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


def _district(db, code: str | None = None) -> District:
    district = District(
        code=code or f"T{uuid.uuid4().hex[:8].upper()}",
        name_en="Test district",
        name_te="పరీక్ష జిల్లా",
    )
    db.add(district)
    db.flush()
    return district


def _user(db, *, role: str, district: District | None = None, active: bool = True) -> User:
    user = User(
        email=f"{role}-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name=role,
        role=role,
        district_id=district.id if role == "officer" else None,
        is_active=active,
    )
    db.add(user)
    db.flush()
    return user


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_login_success_is_audited(client, db):
    district = _district(db)
    user = _user(db, role="officer", district=district)
    db.commit()

    response = client.post(
        "/auth/login",
        json={"email": user.email, "password": "correct-password"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "officer"
    assert body["user"]["district"]["code"] == district.code

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == user.email

    action = db.execute(
        text(
            "SELECT action FROM audit_log "
            "WHERE actor_user_id = :user_id AND action = 'auth.login' "
            "ORDER BY id DESC LIMIT 1"
        ),
        {"user_id": user.id},
    ).scalar_one()
    assert action == "auth.login"


def test_failed_login_records_email_not_password(client, db):
    password = "not-the-real-password"
    email = f"missing-{uuid.uuid4().hex}@example.com"
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"

    detail = db.execute(
        text(
            "SELECT detail FROM audit_log "
            "WHERE action = 'auth.login_failed' AND detail->>'email' = :email "
            "ORDER BY id DESC LIMIT 1"
        ),
        {"email": email},
    ).scalar_one()
    encoded = json.dumps(detail)
    assert password not in encoded
    assert "password" not in detail
    assert detail["email"] == email


def test_inactive_user_cannot_log_in(client, db):
    district = _district(db)
    user = _user(db, role="officer", district=district, active=False)
    db.commit()
    response = client.post(
        "/auth/login",
        json={"email": user.email, "password": "correct-password"},
    )
    assert response.status_code == 401


def test_login_rate_limit(client, monkeypatch):
    settings = __import__("app.config", fromlist=["get_settings"]).get_settings()
    monkeypatch.setattr(settings, "login_rate_limit_per_email", 2)
    monkeypatch.setattr(settings, "login_rate_limit_per_ip", 100)
    email = f"rate-{uuid.uuid4().hex}@example.com"
    for _ in range(2):
        client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    blocked = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_preference_update_is_audited(client, db):
    district = _district(db)
    user = _user(db, role="officer", district=district)
    db.commit()
    login = client.post(
        "/auth/login",
        json={"email": user.email, "password": "correct-password"},
    )
    token = login.json()["access_token"]
    response = client.patch(
        "/auth/me/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json={"locale": "te", "font_scale": "lg", "high_contrast": True},
    )
    assert response.status_code == 200
    assert response.json()["locale"] == "te"
    detail = db.execute(
        text(
            "SELECT detail FROM audit_log "
            "WHERE actor_user_id = :user_id AND action = 'user.preferences_updated' "
            "ORDER BY id DESC LIMIT 1"
        ),
        {"user_id": user.id},
    ).scalar_one()
    assert detail == {"locale": "te", "font_scale": "lg", "high_contrast": True}


def test_audit_log_rejects_mutation(client, db):
    district = _district(db)
    user = _user(db, role="officer", district=district)
    db.commit()
    client.post("/auth/login", json={"email": user.email, "password": "correct-password"})
    audit_id = db.execute(
        text(
            "SELECT id FROM audit_log WHERE actor_user_id = :user_id "
            "AND action = 'auth.login' ORDER BY id DESC LIMIT 1"
        ),
        {"user_id": user.id},
    ).scalar_one()
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE audit_log SET action = 'tamper' WHERE id = :id"), {"id": audit_id})
        db.commit()
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
        db.commit()
    db.rollback()


def test_district_access_by_role(db):
    first = _district(db)
    second = _district(db)
    officer = _user(db, role="officer", district=first)
    supervisor = _user(db, role="supervisor")
    admin = _user(db, role="admin")
    db.add(UserDistrict(user_id=supervisor.id, district_id=first.id))
    db.flush()

    assert_district_access(db, admin, second.id)
    assert_district_access(db, officer, first.id)
    assert_district_access(db, supervisor, first.id)
    with pytest.raises(APIError):
        assert_district_access(db, officer, second.id)
    with pytest.raises(APIError):
        assert_district_access(db, supervisor, second.id)
    with pytest.raises(APIError):
        ensure_role(officer, "admin")


def test_startup_marks_running_documents_failed(db):
    district = _district(db)
    user = _user(db, role="officer", district=district)
    running = Document(
        district_id=district.id,
        storage_key=f"running-{uuid.uuid4().hex}",
        filename="note.txt",
        content_type="text/plain",
        byte_size=4,
        uploaded_by=user.id,
        processing_status="running",
        attempt_count=1,
        started_at=datetime.now(UTC),
    )
    queued = Document(
        district_id=district.id,
        storage_key=f"queued-{uuid.uuid4().hex}",
        filename="other.txt",
        content_type="text/plain",
        byte_size=4,
        uploaded_by=user.id,
        processing_status="queued",
        attempt_count=0,
    )
    db.add_all([running, queued])
    db.commit()

    mark_interrupted_documents(db)
    db.refresh(running)
    db.refresh(queued)
    assert running.processing_status == "failed"
    assert running.error_message == INTERRUPTED_MESSAGE
    assert running.attempt_count == 1
    assert running.finished_at is not None
    assert queued.processing_status == "failed"
    assert queued.error_message == QUEUED_ABANDONED_MESSAGE
    assert queued.attempt_count == 0
    assert queued.finished_at is not None


def test_validation_error_shape(client):
    response = client.post("/auth/login", json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_production_rejects_default_jwt_secret():
    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test",
        jwt_secret=DEV_JWT_SECRET,
    )
    with pytest.raises(SystemExit):
        assert_production_safe(settings)
    safe = Settings(
        app_env="production",
        database_url="postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test",
        jwt_secret="a-real-production-secret",
    )
    assert_production_safe(safe)


def test_seed_refuses_production():
    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test",
        jwt_secret="a-real-production-secret",
    )
    with pytest.raises(SystemExit):
        require_dev(settings)


def test_unknown_embedding_provider_is_rejected():
    settings = Settings(
        app_env="dev",
        database_url="postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test",
        ocr_provider="mock",
        llm_provider="mock",
        embedding_provider="unknown-vendor",
    )
    with pytest.raises(ValueError):
        build_providers(settings)
