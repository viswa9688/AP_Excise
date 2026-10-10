import json
import uuid

from app.auth.passwords import hash_password
from app.config import get_settings
from app.models import AuditLog, District, Document, DocumentStep, User
from app.storage.local import build_storage
from sqlalchemy.orm import Session

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
TEXT = "FIR VSP/EX/2099/0001\nRamesh Babu\n9848012345"


def _district(db: Session) -> District:
    district = District(
        code=f"T{uuid.uuid4().hex[:8].upper()}",
        name_en="Test district",
        name_te="పరీక్ష జిల్లా",
    )
    db.add(district)
    db.flush()
    return district


def _officer(db: Session, district: District) -> User:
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


def _token(client, user: User) -> str:
    response = client.post(
        "/auth/login",
        json={"email": user.email, "password": "correct-password"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _field(path: str, value: str) -> dict:
    start = TEXT.index(value)
    return {
        "path": path,
        "value": value,
        "confidence": 0.4 if path.endswith("phone") else 0.9,
        "source": value,
        "start_offset": start,
        "end_offset": start + len(value),
        "page": 1,
        "box": None,
        "validation": "ok",
        "validation_note": None,
    }


def _ready(db: Session, district: District, officer: User, *, status: str = "done") -> Document:
    document_id = uuid.uuid4()
    key = f"documents/{document_id}/note.pdf"
    build_storage(get_settings()).save(key, PDF, "application/pdf")
    document = Document(
        id=document_id,
        district_id=district.id,
        storage_key=key,
        filename="note.pdf",
        content_type="application/pdf",
        byte_size=len(PDF),
        uploaded_by=officer.id,
        processing_status=status,
    )
    fields = [
        _field("fir_number", "VSP/EX/2099/0001"),
        _field("accused.0.name", "Ramesh Babu"),
        _field("accused.0.phone", "9848012345"),
    ]
    raw = {"fields": fields, "dropped": [{"path": "accused.0.age", "reason": "source_not_found"}]}
    db.add(document)
    db.flush()
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="ocr",
            status="done",
            provider="mock",
            model_name="mock-ocr",
            plain_text=TEXT,
            raw_output={"pages": [{"page": 1, "text": TEXT}], "positions": "page_only"},
            spans=[],
        )
    )
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="mock-extract",
            plain_text="fields",
            raw_output=raw,
            spans=[],
        )
    )
    db.commit()
    return document


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _record(client, token: str, document_id) -> dict:
    response = client.get(f"/documents/{document_id}/reviewed-record", headers=_auth(token))
    assert response.status_code == 200
    return response.json()


def _by_path(record: dict, path: str) -> dict:
    return next(field for field in record["fields"] if field["path"] == path)


def test_other_district_is_not_found(client, db):
    home = _district(db)
    other = _district(db)
    officer = _officer(db, home)
    outsider = _officer(db, other)
    document = _ready(db, other, outsider)
    token = _token(client, officer)
    headers = _auth(token)
    for path in (
        f"/documents/{document.id}/review",
        f"/documents/{document.id}/file",
        f"/documents/{document.id}/reviewed-record",
    ):
        response = client.get(path, headers=headers)
        assert response.status_code == 404
    correction = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=headers,
        json={"path": "fir_number", "value": "X", "expected_revision": 0},
    )
    assert correction.status_code == 404


def test_file_is_served_inline_with_the_stored_type(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    response = client.get(f"/documents/{document.id}/file", headers=_auth(_token(client, officer)))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"] == 'inline; filename="note.pdf"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content == PDF


def test_correction_does_not_change_ai_output_and_can_revert(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    token = _token(client, officer)
    before = (
        db.query(DocumentStep)
        .filter(DocumentStep.document_id == document.id, DocumentStep.step == "extract")
        .one()
        .raw_output
    )
    saved = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={
            "path": "accused.0.name",
            "value": "Suresh Babu",
            "reason": "Read the line again",
            "expected_revision": 0,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["review_status"] == "in_review"
    record = _record(client, token, document.id)
    name = _by_path(record, "accused.0.name")
    assert name["current_value"] == "Suresh Babu"
    assert name["ai_value"] == "Ramesh Babu"
    assert name["origin"] == "correction"
    db.expire_all()
    after = (
        db.query(DocumentStep)
        .filter(DocumentStep.document_id == document.id, DocumentStep.step == "extract")
        .one()
        .raw_output
    )
    assert after == before
    reverted = client.post(
        f"/documents/{document.id}/review/reverts",
        headers=_auth(token),
        json={"path": "accused.0.name", "expected_revision": 1},
    )
    assert reverted.status_code == 200
    restored = _by_path(_record(client, token, document.id), "accused.0.name")
    assert restored["current_value"] == "Ramesh Babu"
    assert restored["origin"] == "ai"


def test_add_and_remove_rows_and_revert_restores_the_row(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    token = _token(client, officer)
    corrected = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={"path": "accused.0.name", "value": "Suresh Babu", "expected_revision": 0},
    )
    assert corrected.status_code == 200
    added = client.post(
        f"/documents/{document.id}/review/rows",
        headers=_auth(token),
        json={
            "group": "accused",
            "values": {"name": "New Person"},
            "sources": {"name": {"start": TEXT.index("Ramesh"), "end": TEXT.index("Ramesh") + 6}},
            "expected_revision": corrected.json()["review_revision"],
        },
    )
    assert added.status_code == 200
    record = _record(client, token, document.id)
    manual = _by_path(record, "accused.1.name")
    assert manual["origin"] == "manual"
    assert manual["current_value"] == "New Person"
    assert manual["source"]["quote"] == "Ramesh"
    removed = client.post(
        f"/documents/{document.id}/review/rows/remove",
        headers=_auth(token),
        json={"path": "accused.0", "expected_revision": added.json()["review_revision"]},
    )
    assert removed.status_code == 200
    hidden = _record(client, token, document.id)
    assert _by_path(hidden, "accused.0.name")["origin"] == "removed"
    assert _by_path(hidden, "accused.0.name")["current_value"] is None
    assert _by_path(hidden, "accused.0.phone")["current_value"] is None
    restored = client.post(
        f"/documents/{document.id}/review/reverts",
        headers=_auth(token),
        json={"path": "accused.0", "expected_revision": removed.json()["review_revision"]},
    )
    assert restored.status_code == 200
    back = _record(client, token, document.id)
    assert _by_path(back, "accused.0.name")["current_value"] == "Suresh Babu"
    assert _by_path(back, "accused.0.name")["origin"] == "correction"
    assert _by_path(back, "accused.0.phone")["current_value"] == "9848012345"
    assert _by_path(back, "accused.0.phone")["origin"] == "ai"


def test_stale_revision_does_not_overwrite(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    token = _token(client, officer)
    first = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={"path": "fir_number", "value": "VSP/EX/2099/0002", "expected_revision": 0},
    )
    assert first.status_code == 200
    second = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={"path": "fir_number", "value": "OTHER", "expected_revision": 0},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "review_conflict"
    assert _by_path(_record(client, token, document.id), "fir_number")["current_value"] == (
        "VSP/EX/2099/0002"
    )


def test_reviewed_document_must_be_reopened(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    token = _token(client, officer)
    done = client.post(
        f"/documents/{document.id}/review/complete",
        headers=_auth(token),
        json={"expected_revision": 0},
    )
    assert done.status_code == 200
    assert done.json()["review_status"] == "reviewed"
    blocked = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={
            "path": "fir_number",
            "value": "VSP/EX/2099/0002",
            "expected_revision": done.json()["review_revision"],
        },
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "review_closed"
    opened = client.post(
        f"/documents/{document.id}/review/reopen",
        headers=_auth(token),
        json={"expected_revision": done.json()["review_revision"]},
    )
    assert opened.status_code == 200
    assert opened.json()["review_status"] == "in_review"
    saved = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={
            "path": "fir_number",
            "value": "VSP/EX/2099/0002",
            "expected_revision": opened.json()["review_revision"],
        },
    )
    assert saved.status_code == 200


def test_retry_is_blocked_after_review_starts(client, db):
    district = _district(db)
    officer = _officer(db, district)
    failed = _ready(db, district, officer, status="failed")
    failed.review_status = "in_review"
    done = _ready(db, district, officer)
    done.review_status = "reviewed"
    db.commit()
    token = _token(client, officer)
    failed_retry = client.post(f"/documents/{failed.id}/retry", headers=_auth(token))
    done_retry = client.post(f"/documents/{done.id}/retry", headers=_auth(token))
    assert failed_retry.status_code == 409
    assert failed_retry.json()["error"]["code"] == "review_started"
    assert done_retry.status_code == 409
    assert done_retry.json()["error"]["code"] == "review_started"
    db.expire_all()
    assert db.get(Document, failed.id).processing_status == "failed"
    assert db.get(Document, done.id).processing_status == "done"


def test_audit_detail_has_no_personal_values(client, db):
    district = _district(db)
    officer = _officer(db, district)
    document = _ready(db, district, officer)
    token = _token(client, officer)
    saved = client.post(
        f"/documents/{document.id}/review/corrections",
        headers=_auth(token),
        json={
            "path": "accused.0.name",
            "value": "Suresh Babu",
            "reason": "Read the line again",
            "expected_revision": 0,
        },
    )
    assert saved.status_code == 200
    db.expire_all()
    entry = (
        db.query(AuditLog)
        .filter(AuditLog.entity_id == document.id, AuditLog.action == "review.correct")
        .one()
    )
    encoded = json.dumps(entry.detail)
    assert "Suresh" not in encoded
    assert "Ramesh" not in encoded
    assert "Read the line" not in encoded
    assert entry.detail["path"] == "accused.0.name"
    assert entry.detail["kind"] == "correct"
    assert set(entry.detail) <= {
        "path",
        "correction_id",
        "kind",
        "review_revision",
        "review_status",
    }
