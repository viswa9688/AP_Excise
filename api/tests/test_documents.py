import json
import uuid
import zlib
from datetime import UTC, datetime
from pathlib import Path

from app.auth.passwords import hash_password
from app.config import get_settings
from app.models import Case, District, Document, User, UserDistrict
from app.processing import EXTRACT_FAILED, SCAN_UNREADABLE
from app.startup import INTERRUPTED_MESSAGE, QUEUED_ABANDONED_MESSAGE, mark_interrupted_documents
from sqlalchemy import text

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return len(data).to_bytes(4, "big") + tag + data + crc.to_bytes(4, "big")

    ihdr = (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def _district(db, code: str | None = None) -> District:
    district = District(
        code=code or f"T{uuid.uuid4().hex[:8].upper()}",
        name_en="Test district",
        name_te="పరీక్ష జిల్లా",
    )
    db.add(district)
    db.flush()
    return district


def _user(db, *, role: str, district: District | None = None) -> User:
    user = User(
        email=f"{role}-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name=role,
        role=role,
        district_id=district.id if role == "officer" else None,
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


def _upload(client, token: str, district_id, *, filename="note.pdf", content=PDF, **fields):
    data = {"district_id": str(district_id), **fields}
    return client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        data=data,
        files={"file": (filename, content, "application/octet-stream")},
    )


def test_officer_cannot_use_another_district(client, db):
    home = _district(db)
    other = _district(db)
    officer = _user(db, role="officer", district=home)
    outsider = _user(db, role="officer", district=other)
    hidden = Document(
        district_id=other.id,
        storage_key=f"hidden-{uuid.uuid4().hex}",
        filename="hidden.pdf",
        content_type="application/pdf",
        byte_size=4,
        uploaded_by=outsider.id,
        processing_status="done",
    )
    db.add(hidden)
    db.commit()
    token = _token(client, officer)

    denied = _upload(client, token, other.id)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden"

    missing = client.get(
        f"/documents/{hidden.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    listed = client.get("/documents", headers={"Authorization": f"Bearer {token}"})
    assert listed.status_code == 200
    assert listed.json() == []

    districts = client.get("/districts", headers={"Authorization": f"Bearer {token}"})
    assert [row["id"] for row in districts.json()] == [str(home.id)]


def test_supervisor_uses_only_assigned_districts(client, db):
    first = _district(db)
    second = _district(db)
    third = _district(db)
    supervisor = _user(db, role="supervisor")
    db.add_all(
        [
            UserDistrict(user_id=supervisor.id, district_id=first.id),
            UserDistrict(user_id=supervisor.id, district_id=second.id),
        ]
    )
    db.commit()
    token = _token(client, supervisor)

    codes = {
        row["code"]
        for row in client.get("/districts", headers={"Authorization": f"Bearer {token}"}).json()
    }
    assert codes == {first.code, second.code}

    allowed = _upload(client, token, second.id)
    assert allowed.status_code == 201
    blocked = _upload(client, token, third.id)
    assert blocked.status_code == 403


def test_upload_reaches_done_and_is_audited(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    case = Case(
        district_id=district.id,
        fir_number="VSP/EX/2099/0001",
        title="Practice",
        created_by=officer.id,
    )
    db.add(case)
    db.commit()
    token = _token(client, officer)

    created = _upload(client, token, district.id, case_id=str(case.id))
    assert created.status_code == 201
    body = created.json()
    assert body["processing_status"] == "queued"
    assert body["case_id"] == str(case.id)
    assert body["steps"] == []

    detail = client.get(
        f"/documents/{body['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200
    done = detail.json()
    assert done["processing_status"] == "done"
    assert done["attempt_count"] == 1
    assert done["error_message"] is None
    steps = {step["step"]: step for step in done["steps"]}
    assert set(steps) == {"ocr", "extract"}
    assert steps["ocr"]["provider"] == "mock"
    assert steps["ocr"]["model_name"] == "mock-ocr"
    assert steps["ocr"]["status"] == "done"
    assert steps["ocr"]["spans"] == []
    assert "Demo Rao" in steps["ocr"]["plain_text"]
    assert steps["extract"]["model_name"] == "mock-extract"
    extracted = {item["path"]: item for item in steps["extract"]["raw_output"]["fields"]}
    assert extracted["fir_number"]["value"] == "VSP/EX/2099/0001"
    assert extracted["fir_number"]["source"] == "VSP/EX/2099/0001"
    assert "accused.0.phone" not in extracted
    dropped = [item["path"] for item in steps["extract"]["raw_output"]["dropped"]]
    assert "accused.0.address" in dropped
    assert steps["extract"]["raw_output"]["prompt_version"] == "extract-v1"
    assert any(span["path"] == "fir_number" for span in steps["extract"]["spans"])

    actions = (
        db.execute(
            text("SELECT action FROM audit_log WHERE entity_id = :id ORDER BY id"),
            {"id": body["id"]},
        )
        .scalars()
        .all()
    )
    assert actions == [
        "document.uploaded",
        "document.step_started",
        "document.step_finished",
        "document.step_started",
        "document.step_finished",
    ]
    finished = db.execute(
        text(
            "SELECT detail FROM audit_log "
            "WHERE entity_id = :id AND action = 'document.step_finished' "
            "ORDER BY id LIMIT 1"
        ),
        {"id": body["id"]},
    ).scalar_one()
    assert finished["provider"] == "mock"
    assert finished["model"] == "mock-ocr"
    assert finished["step"] == "ocr"
    assert finished["attempt"] == 1
    assert "duration_ms" in finished
    assert "Demo Rao" not in str(finished)
    extract_finished = db.execute(
        text(
            "SELECT detail FROM audit_log "
            "WHERE entity_id = :id AND action = 'document.step_finished' "
            "ORDER BY id DESC LIMIT 1"
        ),
        {"id": body["id"]},
    ).scalar_one()
    assert extract_finished["step"] == "extract"
    assert extract_finished["provider"] == "mock"
    assert extract_finished["model"] == "mock-extract"
    assert extract_finished["prompt_version"] == "extract-v1"
    assert extract_finished["prompt_tokens"] == 0
    assert extract_finished["completion_tokens"] == 0
    assert "untrusted_document" not in json.dumps(extract_finished)
    assert "api-subscription-key" not in json.dumps(extract_finished)


def test_forced_ocr_failure_can_be_retried(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    db.commit()
    token = _token(client, officer)

    created = _upload(client, token, district.id, simulate_failure="ocr")
    assert created.status_code == 201
    document_id = created.json()["id"]
    failed = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert failed["processing_status"] == "failed"
    assert failed["error_message"] == SCAN_UNREADABLE
    assert failed["attempt_count"] == 1
    assert failed["steps"][0]["status"] == "failed"

    retry = client.post(
        f"/documents/{document_id}/retry",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert retry.status_code == 200
    assert retry.json()["processing_status"] == "queued"

    done = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert done["processing_status"] == "done"
    assert done["attempt_count"] == 2
    assert done["error_message"] is None

    actions = (
        db.execute(
            text(
                "SELECT action FROM audit_log WHERE entity_id = :id AND action IN "
                "('document.step_failed', 'document.retry') ORDER BY id"
            ),
            {"id": document_id},
        )
        .scalars()
        .all()
    )
    assert actions == ["document.step_failed", "document.retry"]


def test_forced_extract_failure_message(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    db.commit()
    token = _token(client, officer)
    created = _upload(client, token, district.id, simulate_failure="extract")
    document_id = created.json()["id"]
    failed = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert failed["processing_status"] == "failed"
    assert failed["error_message"] == EXTRACT_FAILED
    assert [step["step"] for step in failed["steps"]] == ["ocr", "extract"]
    assert failed["steps"][0]["status"] == "done"
    assert failed["steps"][1]["status"] == "failed"


def test_rejects_bad_files_and_mismatched_cases(client, db):
    home = _district(db)
    other = _district(db)
    officer = _user(db, role="officer", district=home)
    case = Case(
        district_id=other.id,
        fir_number="OTHER/1",
        created_by=officer.id,
    )
    db.add(case)
    db.commit()
    token = _token(client, officer)

    bad_type = _upload(client, token, home.id, filename="notes.txt", content=b"hello")
    assert bad_type.status_code == 400
    assert bad_type.json()["error"]["code"] == "unsupported_file_type"

    mismatch = _upload(client, token, home.id, case_id=str(case.id))
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "case_district_mismatch"

    settings = get_settings()
    original = settings.max_upload_bytes
    settings.max_upload_bytes = 8
    try:
        too_big = _upload(client, token, home.id, content=PDF)
    finally:
        settings.max_upload_bytes = original
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "file_too_large"

    png = _upload(
        client,
        token,
        home.id,
        filename="scan.png",
        content=_png(),
    )
    assert png.status_code == 201


def test_retry_requires_failure(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    db.commit()
    token = _token(client, officer)
    created = _upload(client, token, district.id)
    document_id = created.json()["id"]
    retry = client.post(
        f"/documents/{document_id}/retry",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert retry.status_code == 409
    assert retry.json()["error"]["code"] == "not_failed"


def test_startup_recovers_queued_and_running(db):
    district = _district(db)
    user = _user(db, role="officer", district=district)
    running = Document(
        district_id=district.id,
        storage_key=f"running-{uuid.uuid4().hex}",
        filename="note.pdf",
        content_type="application/pdf",
        byte_size=4,
        uploaded_by=user.id,
        processing_status="running",
        attempt_count=2,
        started_at=datetime.now(UTC),
    )
    queued = Document(
        district_id=district.id,
        storage_key=f"queued-{uuid.uuid4().hex}",
        filename="other.pdf",
        content_type="application/pdf",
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
    assert running.attempt_count == 2
    assert queued.processing_status == "failed"
    assert queued.error_message == QUEUED_ABANDONED_MESSAGE
    assert queued.attempt_count == 0
    assert queued.finished_at is not None


def test_known_sample_text_differs_from_ground_truth(client, db):
    root = Path(__file__).resolve().parents[2] / "sample_data"
    catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    story = next(item for item in catalog if item["filename"] == "01-english-vsp.pdf")
    truth = json.loads((root / "firs" / "01-english-vsp.json").read_text(encoding="utf-8"))
    assert story["extraction"] != truth
    assert truth["accused"][0]["phone"] == "9848012345"
    assert story["extraction"]["accused"][0]["phone"] is None

    district = _district(db)
    officer = _user(db, role="officer", district=district)
    db.commit()
    token = _token(client, officer)
    created = _upload(
        client,
        token,
        district.id,
        filename="01-english-vsp.pdf",
        content=(root / "firs" / "01-english-vsp.pdf").read_bytes(),
    )
    assert created.status_code == 201
    detail = client.get(
        f"/documents/{created.json()['id']}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    ocr = next(step for step in detail["steps"] if step["step"] == "ocr")
    extracted = next(step for step in detail["steps"] if step["step"] == "extract")
    assert "Ramessh" in ocr["plain_text"]
    fields = {item["path"]: item for item in extracted["raw_output"]["fields"]}
    assert fields["accused.0.name"]["value"] == "Ramessh Babu"
    assert "accused.0.phone" not in fields
    assert any(span["path"] == "accused.0.name" for span in extracted["spans"])


def test_provider_status_requires_login(client, db):
    anonymous = client.get("/providers")
    assert anonymous.status_code == 401
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    db.commit()
    token = _token(client, officer)
    response = client.get("/providers", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"ocr", "llm", "ocr_notice", "llm_notice"}
    assert body["ocr"] == "mock"
    assert body["llm"] == "mock"
    assert "sarvam_api" not in json.dumps(body)


def test_document_file_opens_inline_for_its_district_only(client, db):
    home = _district(db)
    other = _district(db)
    officer = _user(db, role="officer", district=home)
    outsider = _user(db, role="officer", district=other)
    db.commit()
    token = _token(client, officer)
    created = _upload(client, token, home.id).json()
    headers = {"Authorization": f"Bearer {token}"}

    opened = client.get(f"/documents/{created['id']}/file", headers=headers)
    assert opened.status_code == 200
    assert opened.content == PDF
    assert opened.headers["content-type"] == "application/pdf"
    assert opened.headers["content-disposition"].startswith("inline")
    assert opened.headers["x-content-type-options"] == "nosniff"

    other_token = _token(client, outsider)
    blocked = client.get(
        f"/documents/{created['id']}/file", headers={"Authorization": f"Bearer {other_token}"}
    )
    assert blocked.status_code == 404
    assert client.get(f"/documents/{created['id']}/file").status_code == 401
