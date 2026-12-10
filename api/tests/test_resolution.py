import json
import uuid

from app.auth.passwords import hash_password
from app.models import (
    Appearance,
    AuditLog,
    District,
    Document,
    DocumentStep,
    ResolutionDecision,
    User,
)
from app.resolve.names import name_tokens
from app.resolve.score import Thresholds, classify, judge_person, score_pair
from app.resolve.service import (
    merge_people,
    resolve_document,
    split_appearance,
    undo_decision,
)
from app.review.service import reopen_review
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

AUTO = Thresholds(autolink=True)
MANUAL = Thresholds(autolink=False)


def _district(db: Session, name: str = "Visakhapatnam") -> District:
    district = District(code=f"T{uuid.uuid4().hex[:6].upper()}", name_en=name, name_te="జిల్లా")
    db.add(district)
    db.flush()
    return district


def _user(db: Session, district: District, role: str = "officer") -> User:
    user = User(
        email=f"{role}-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name=role,
        role=role,
        district_id=None if role == "admin" else district.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _token(client: TestClient, user: User) -> str:
    response = client.post(
        "/auth/login",
        json={"email": user.email, "password": "correct-password"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _field(path: str, value: str) -> dict:
    return {
        "path": path,
        "value": value,
        "confidence": 0.9,
        "source": value,
        "start_offset": 0,
        "end_offset": len(value),
        "page": 1,
        "box": None,
        "validation": "ok",
        "validation_note": None,
    }


def _document(db: Session, district: District, user: User, accused: dict) -> Document:
    document = Document(
        district_id=district.id,
        storage_key=f"documents/{uuid.uuid4()}/note.pdf",
        filename="note.pdf",
        content_type="application/pdf",
        byte_size=10,
        uploaded_by=user.id,
        processing_status="done",
        review_status="reviewed",
        review_revision=1,
    )
    db.add(document)
    db.flush()
    fields = [_field("fir_number", "FIR/1")]
    if accused.get("year"):
        fields.append(_field("offence_at", f"{accused['year']}-06-01"))
    fields.append(_field("accused.0.name", accused["name"]))
    if accused.get("father"):
        fields.append(_field("accused.0.father_name", accused["father"]))
    if accused.get("age") is not None:
        fields.append(_field("accused.0.age", str(accused["age"])))
    if accused.get("phone"):
        fields.append(_field("accused.0.phone", accused["phone"]))
    if accused.get("address"):
        fields.append(_field("accused.0.address", accused["address"]))
    if accused.get("vehicle"):
        fields.append(_field("vehicles.0.registration_number", accused["vehicle"]))
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="mock",
            raw_output={"fields": fields},
        )
    )
    db.flush()
    return document


def _facts(**kwargs) -> dict:
    return {
        "names": kwargs.get("names") or [],
        "aliases": kwargs.get("aliases") or [],
        "father": kwargs.get("father"),
        "age": kwargs.get("age"),
        "address": kwargs.get("address"),
        "phones": kwargs.get("phones") or [],
        "vehicles": kwargs.get("vehicles") or [],
        "offence_year": kwargs.get("year"),
    }


def _active(db: Session, document: Document) -> list[Appearance]:
    return (
        db.query(Appearance)
        .filter(Appearance.document_id == document.id, Appearance.status == "active")
        .all()
    )


def test_normalises_honorifics_and_transliterates() -> None:
    tokens = name_tokens("Sri V. Ramana S/o Venkata")
    latins = [token.latin for token in tokens]
    assert "sri" not in latins
    assert "v" in latins
    assert "ramana" in latins
    telugu = name_tokens("వెంకట రమణ")
    assert any(token.machine for token in telugu)
    assert any(token.phonetic == "vnktr" or token.latin.startswith("venkat") for token in telugu)
    ramana = [token for token in telugu if "ram" in token.latin or token.phonetic == "rmn"]
    assert ramana


def test_name_only_and_common_name_do_not_link() -> None:
    left = _facts(names=["Venkata Ramana"])
    right = _facts(names=["Venkata Ramana"])
    scored = score_pair(left, right)
    assert classify(scored, AUTO) == "none"
    assert "name_match" in scored.reasons
    collision = judge_person(
        "a:accused.0",
        _facts(names=["Ravi"], father="Rao"),
        [("b:accused.0", _facts(names=["Ravi"], father="Naidu"))],
        AUTO,
    )
    assert collision.kind == "none"


def test_phone_and_name_follow_the_autolink_switch() -> None:
    left = _facts(
        names=["Venkata Ramana"],
        father="Venkata Swamy",
        age=40,
        year=2020,
        phones=["9848011111"],
    )
    right = _facts(
        names=["V. Ramana"],
        father="Venkata Swamy",
        age=42,
        year=2022,
        phones=["98480 11111"],
    )
    scored = score_pair(left, right)
    assert scored.strong and scored.name_support
    assert classify(scored, AUTO) == "auto"
    assert classify(scored, MANUAL) == "queue"
    conflict = score_pair(
        left,
        _facts(
            names=["Venkata Ramana"],
            father="Ramesh Naidu",
            age=42,
            year=2022,
            phones=["9848011111"],
        ),
    )
    assert conflict.hard_against
    assert classify(conflict, AUTO) == "queue"


def test_chain_contradiction_blocks_auto_link(db: Session) -> None:
    district = _district(db)
    user = _user(db, district)
    first = _document(
        db,
        district,
        user,
        {
            "name": "Kiran Kumar",
            "father": "Lakshmi Narayana",
            "age": 30,
            "year": 2020,
            "phone": "9000000001",
        },
    )
    second = _document(
        db,
        district,
        user,
        {"name": "Kiran Kumar", "age": 32, "year": 2022, "phone": "9000000001"},
    )
    third = _document(
        db,
        district,
        user,
        {
            "name": "Kiran Kumar",
            "father": "Ramesh Naidu",
            "age": 33,
            "year": 2023,
            "phone": "9000000001",
        },
    )
    resolve_document(db, first.id, thresholds=AUTO)
    resolve_document(db, second.id, thresholds=AUTO)
    resolve_document(db, third.id, thresholds=AUTO)
    db.flush()
    first_person = _active(db, first)[0].person_id
    assert _active(db, second)[0].person_id == first_person
    assert _active(db, third)[0].person_id != first_person
    queued = db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").all()
    assert queued
    assert any("father_conflict" in (row.against_codes or []) for row in queued)


def test_reopen_marks_links_provisional_then_supersedes(db: Session) -> None:
    district = _district(db)
    user = _user(db, district)
    document = _document(
        db,
        district,
        user,
        {"name": "Arjun Rao", "father": "Rao", "age": 28, "year": 2021, "phone": "9000000002"},
    )
    resolve_document(db, document.id, thresholds=MANUAL)
    db.flush()
    appearance = _active(db, document)[0]
    reopen_review(db, user, document, expected_revision=1)
    db.refresh(appearance)
    assert appearance.status == "provisional"
    document.review_status = "reviewed"
    resolve_document(db, document.id, thresholds=MANUAL)
    db.flush()
    db.refresh(appearance)
    assert appearance.status == "superseded"
    assert _active(db, document)


def test_merge_split_and_undo(db: Session) -> None:
    district = _district(db)
    user = _user(db, district, role="admin")
    first = _document(db, district, user, {"name": "One Person", "phone": "9000000003"})
    second = _document(db, district, user, {"name": "Other Person", "phone": "9000000004"})
    resolve_document(db, first.id, thresholds=MANUAL)
    resolve_document(db, second.id, thresholds=MANUAL)
    db.flush()
    left = _active(db, first)[0]
    right = _active(db, second)[0]
    merge_people(db, user, left.person_id, right.person_id)
    db.refresh(left)
    db.refresh(right)
    assert left.person_id == right.person_id
    merge = db.query(ResolutionDecision).filter(ResolutionDecision.kind == "merge").one()
    undo_decision(db, user, merge.id)
    db.refresh(left)
    db.refresh(right)
    assert left.person_id != right.person_id
    merge_people(db, user, left.person_id, right.person_id)
    db.refresh(left)
    split_appearance(db, user, left.id)
    db.refresh(left)
    db.refresh(right)
    assert left.person_id != right.person_id
    split = db.query(ResolutionDecision).filter(ResolutionDecision.kind == "split").one()
    undo_decision(db, user, split.id)
    db.refresh(left)
    db.refresh(right)
    assert left.person_id == right.person_id


def test_officer_cannot_see_other_district_facts(db: Session, client: TestClient) -> None:
    home = _district(db, "Visakhapatnam")
    away = _district(db, "Guntur")
    officer = _user(db, home)
    admin = _user(db, home, role="admin")
    local = _document(
        db,
        home,
        officer,
        {"name": "Visible Rao", "father": "Rao", "phone": "9111111111", "age": 40, "year": 2020},
    )
    hidden = _document(
        db,
        away,
        admin,
        {
            "name": "Visible Rao",
            "father": "Rao",
            "phone": "9222222222",
            "age": 41,
            "year": 2021,
        },
    )
    resolve_document(db, local.id, thresholds=MANUAL)
    resolve_document(db, hidden.id, thresholds=MANUAL)
    db.flush()
    left = _active(db, local)[0]
    right = _active(db, hidden)[0]
    merge_people(db, admin, left.person_id, right.person_id)
    db.commit()
    token = _token(client, officer)
    listed = client.get("/people", headers={"Authorization": f"Bearer {token}"})
    assert listed.status_code == 200
    body = listed.json()
    assert len(body["people"]) == 1
    person_id = body["people"][0]["id"]
    assert body["people"][0]["hidden_case_count"] == 1
    detail = client.get(f"/people/{person_id}", headers={"Authorization": f"Bearer {token}"})
    assert detail.status_code == 200
    payload = json.dumps(detail.json())
    assert "9222222222" not in payload
    assert str(hidden.id) not in payload
    assert detail.json()["hidden_case_count"] == 1
    assert "Guntur" in detail.json()["hidden_districts"]
    headers = {"Authorization": f"Bearer {token}"}
    missed = client.get("/people", params={"q": "9222222222"}, headers=headers)
    assert missed.json()["people"] == []
    found = client.get("/people", params={"q": "Visible Rao"}, headers=headers)
    assert len(found.json()["people"]) == 1
    queue = client.get("/people/queue", headers={"Authorization": f"Bearer {token}"})
    assert queue.status_code == 200
    db.add(
        ResolutionDecision(
            kind="reject",
            score=-40,
            reason_codes=["father_conflict"],
            against_codes=[],
            pair=[],
            moved=[],
            left_appearance_id=left.id,
            right_appearance_id=right.id,
            actor_user_id=admin.id,
        )
    )
    db.commit()
    decided = client.get(f"/people/{person_id}", headers=headers)
    history = next(item for item in decided.json()["decisions"] if item["kind"] == "reject")
    assert history["kind"] == "reject"
    assert history["score"] is None
    assert history["left"] == {"hidden": False, "name": "Visible Rao"}
    assert history["right"] == {"hidden": True}
    assert history["actor_name"] == "admin"
    assert history["created_at"]
    assert "9222222222" not in json.dumps(decided.json())
    admin_token = _token(client, admin)
    admin_history = next(
        item
        for item in client.get(
            f"/people/{person_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).json()["decisions"]
        if item["kind"] == "reject"
    )
    assert admin_history["score"] == -40
    assert admin_history["right"]["hidden"] is False
    assert admin_history["right"]["name"] == "Visible Rao"


def test_officer_cannot_confirm_across_districts(db: Session, client: TestClient) -> None:
    home = _district(db, "Visakhapatnam")
    away = _district(db, "Guntur")
    officer = _user(db, home)
    admin = _user(db, home, role="admin")
    local = _document(
        db,
        home,
        officer,
        {
            "name": "Shared Name",
            "father": "Shared Father",
            "phone": "9333333333",
            "age": 36,
            "year": 2019,
        },
    )
    other = _document(
        db,
        away,
        admin,
        {
            "name": "Shared Name",
            "father": "Shared Father",
            "phone": "9333333333",
            "age": 38,
            "year": 2021,
        },
    )
    resolve_document(db, local.id, thresholds=MANUAL)
    resolve_document(db, other.id, thresholds=MANUAL)
    db.commit()
    queued = db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").one()
    token = _token(client, officer)
    denied = client.post(
        f"/people/queue/{queued.id}/confirm",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert denied.status_code == 403
    admin_token = _token(client, admin)
    allowed = client.post(
        f"/people/queue/{queued.id}/confirm",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200
    db.expire_all()
    assert _active(db, local)[0].person_id == _active(db, other)[0].person_id


def test_audit_detail_has_no_personal_values(db: Session) -> None:
    district = _district(db)
    user = _user(db, district)
    phone = "9444444444"
    name = "Audit Person"
    first = _document(
        db,
        district,
        user,
        {"name": name, "father": "Father One", "phone": phone, "age": 44, "year": 2018},
    )
    second = _document(
        db,
        district,
        user,
        {"name": "Audit Person", "father": "Father One", "phone": phone, "age": 46, "year": 2020},
    )
    resolve_document(db, first.id, actor_id=user.id, thresholds=AUTO)
    resolve_document(db, second.id, actor_id=user.id, thresholds=AUTO)
    db.flush()
    rows = db.query(AuditLog).filter(AuditLog.action == "resolution.auto_link").all()
    assert rows
    dumped = json.dumps([row.detail for row in rows])
    assert phone not in dumped
    assert name not in dumped
    assert rows[0].detail["kind"] == "auto_link"
    assert "same_phone" in rows[0].detail["reason_codes"]


def test_threshold_boundary_stays_in_queue() -> None:
    scored = score_pair(
        _facts(names=["Venkata Ramana"], phones=["9555555555"]),
        _facts(names=["Venkata Ramana"], phones=["9555555555"]),
    )
    assert scored.total < 85
    assert classify(scored, AUTO) == "queue"
    weak = score_pair(
        _facts(names=["Common Name"], address="Dwaraka Nagar"),
        _facts(names=["Common Name"], address="Dwaraka Nagar Visakhapatnam"),
    )
    assert classify(weak, AUTO) == "queue"
    district_only = score_pair(
        _facts(names=["A"], address="Visakhapatnam"),
        _facts(names=["B"], address="Visakhapatnam"),
        {"visakhapatnam"},
    )
    assert "address_overlap" not in district_only.reasons


def test_spellings_from_other_stations_still_score_as_one_person() -> None:
    home = _facts(
        names=["Kona Venkata Ramana"],
        father="Kona Satyanarayana",
        age=40,
        year=2025,
        address="Thupakulagudem (V), Tallapudi (M)",
    )
    for written in ("K. Venkata Ramana", "Venkata Ramana Kona", "Kona Venkata Ramanna"):
        other = _facts(
            names=[written],
            father="Kona Satyanarayana",
            age=41,
            year=2026,
            address="Tupakulagudem (V), Tallapudi (M)",
        )
        scored = score_pair(home, other)
        assert "name_match" in scored.reasons and "father_match" in scored.reasons
        assert "address_overlap" in scored.reasons
        assert classify(scored, MANUAL) == "queue"


def test_one_shared_word_or_a_wrong_initial_is_not_the_same_name() -> None:
    left = _facts(names=["Kona Ravi"], father="Kona Appa Rao", age=30, year=2025)
    right = _facts(names=["Kona Suri"], father="Kona Ramulu", age=30, year=2025)
    scored = score_pair(left, right)
    assert "name_match" not in scored.reasons and "father_conflict" in scored.against
    initial = score_pair(
        _facts(names=["R. Venkata Ramana"]), _facts(names=["Sadhu Venkata Ramana"])
    )
    assert "initial_conflict" in initial.against and "name_initial" not in initial.reasons


def test_block_keys_find_a_person_whatever_village_was_written() -> None:
    from app.resolve.batch import block_keys

    one = block_keys(
        {"names": ["Kona Venkata Ramana"], "father": "Kona Satyanarayana", "address": "Gokavaram"}
    )
    two = block_keys(
        {"names": ["K. Venkata Ramana"], "father": "Satyanarayana", "address": "Rampachodavaram"}
    )
    assert any(key[0] == "father" for key in one & two)
