import uuid

from app.auth.passwords import hash_password
from app.models import (
    Appearance,
    AuditLog,
    Case,
    District,
    Document,
    DocumentStep,
    Person,
    User,
    UserDistrict,
)


def _district(db, code: str | None = None) -> District:
    district = District(
        code=code or f"C{uuid.uuid4().hex[:8].upper()}",
        name_en="Case district",
        name_te="కేసు జిల్లా",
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


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _document(db, district, user, *, review="reviewed", filename="note.pdf") -> Document:
    document = Document(
        district_id=district.id,
        storage_key=f"case-{uuid.uuid4().hex}",
        filename=filename,
        content_type="application/pdf",
        byte_size=4,
        uploaded_by=user.id,
        processing_status="done",
        review_status=review,
        review_revision=1 if review == "reviewed" else 0,
        reviewed_by=user.id if review == "reviewed" else None,
    )
    db.add(document)
    db.flush()
    return document


def _fields(db, document: Document, fields: list[tuple[str, str]]) -> None:
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="case-test",
            raw_output={
                "fields": [
                    {"path": path, "value": value, "confidence": 0.9, "source": value}
                    for path, value in fields
                ]
            },
        )
    )
    db.flush()


def test_create_duplicate_and_status(client, db):
    home = _district(db)
    other = _district(db)
    officer = _user(db, role="officer", district=home)
    supervisor = _user(db, role="supervisor")
    db.add(UserDistrict(user_id=supervisor.id, district_id=home.id))
    db.commit()
    token = _token(client, officer)
    created = client.post(
        "/cases",
        headers=_auth(token),
        json={"district_id": str(home.id), "fir_number": "GNT/1", "title": "Lane"},
    )
    assert created.status_code == 201
    case_id = created.json()["case"]["id"]
    duplicate = client.post(
        "/cases",
        headers=_auth(token),
        json={"district_id": str(home.id), "fir_number": "GNT/1"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_fir"
    hidden = client.post(
        "/cases",
        headers=_auth(token),
        json={"district_id": str(other.id), "fir_number": "OTHER/1"},
    )
    assert hidden.status_code == 403
    closed = client.patch(
        f"/cases/{case_id}",
        headers=_auth(token),
        json={"status": "closed"},
    )
    assert closed.status_code == 403
    supervisor_token = _token(client, supervisor)
    closed = client.patch(
        f"/cases/{case_id}",
        headers=_auth(supervisor_token),
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    assert closed.json()["case"]["status"] == "closed"
    reopened = client.patch(
        f"/cases/{case_id}",
        headers=_auth(token),
        json={"status": "open"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["case"]["status"] == "open"
    detail = (
        db.query(AuditLog)
        .filter(AuditLog.action == "case.status", AuditLog.entity_id == uuid.UUID(case_id))
        .all()
    )
    assert detail
    blob = " ".join(str(row.detail) for row in detail)
    assert "Lane" not in blob
    assert home.name_en not in blob


def test_attach_hidden_case_is_404_and_visible_mismatch_is_400(client, db):
    home = _district(db)
    second = _district(db)
    hidden = _district(db)
    officer = _user(db, role="officer", district=home)
    supervisor = _user(db, role="supervisor")
    db.add_all(
        [
            UserDistrict(user_id=supervisor.id, district_id=home.id),
            UserDistrict(user_id=supervisor.id, district_id=second.id),
        ]
    )
    home_case = Case(
        district_id=home.id,
        fir_number="HOME/1",
        status="open",
        created_by=officer.id,
    )
    other_case = Case(
        district_id=second.id,
        fir_number="SECOND/1",
        status="open",
        created_by=supervisor.id,
    )
    hidden_case = Case(
        district_id=hidden.id,
        fir_number="SECRET/1",
        status="open",
        created_by=supervisor.id,
    )
    document = _document(db, home, officer, review="open")
    other_document = _document(db, second, supervisor, review="open")
    db.add_all([home_case, other_case, hidden_case])
    db.commit()
    token = _token(client, officer)
    missing = client.post(
        f"/documents/{document.id}/case",
        headers=_auth(token),
        json={"case_id": str(hidden_case.id)},
    )
    assert missing.status_code == 404
    assert "SECRET/1" not in missing.text
    supervisor_token = _token(client, supervisor)
    mismatch = client.post(
        f"/cases/{other_case.id}/documents",
        headers=_auth(supervisor_token),
        json={"document_id": str(document.id)},
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "district_mismatch"
    attached = client.post(
        f"/cases/{other_case.id}/documents",
        headers=_auth(supervisor_token),
        json={"document_id": str(other_document.id)},
    )
    assert attached.status_code == 200
    reviewing = _document(db, second, supervisor, review="in_review")
    db.commit()
    blocked = client.post(
        f"/cases/{other_case.id}/documents",
        headers=_auth(supervisor_token),
        json={"document_id": str(reviewing.id)},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "review_in_progress"
    confirmed = client.post(
        f"/cases/{other_case.id}/documents",
        headers=_auth(supervisor_token),
        json={"document_id": str(reviewing.id), "confirm": True},
    )
    assert confirmed.status_code == 200
    detached = client.delete(
        f"/cases/{other_case.id}/documents/{other_document.id}",
        headers=_auth(supervisor_token),
    )
    assert detached.status_code == 200
    assert all(item["id"] != str(other_document.id) for item in detached.json()["documents"])


def test_overview_uses_reviewed_values_and_shows_conflicts(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    case = Case(
        district_id=district.id,
        fir_number="GNT/EX/2024/0110",
        title="Practice",
        status="open",
        created_by=officer.id,
    )
    first = _document(db, district, officer, filename="first.pdf")
    second = _document(db, district, officer, filename="second.pdf")
    waiting = _document(db, district, officer, review="open", filename="draft.pdf")
    _fields(
        db,
        first,
        [
            ("fir_number", "GNT/EX/2024/0110"),
            ("offence_at", "2024-06-01T20:10:00"),
            ("registered_at", "2024-06-02"),
            ("accused.0.name", "Suresh Kumar"),
            ("vehicles.0.registration_number", "AP07BX9090"),
            ("vehicles.0.type", "goods van"),
            ("seizures.0.item", "IMFL"),
            ("seizures.0.quantity", "10"),
            ("seizures.0.unit", "bottles"),
            ("sections.0.act", "AP Excise Act"),
            ("sections.0.section", "34(a)"),
        ],
    )
    _fields(
        db,
        second,
        [
            ("fir_number", "GNT/EX/2024/9999"),
            ("offence_at", "2024-07-01"),
            ("seizures.0.item", "IMFL"),
            ("seizures.0.quantity", "20"),
            ("seizures.0.unit", "bottles"),
        ],
    )
    db.add(case)
    db.flush()
    first.case_id = case.id
    second.case_id = case.id
    waiting.case_id = case.id
    person = Person()
    db.add(person)
    db.flush()
    db.add(
        Appearance(
            person_id=person.id,
            document_id=first.id,
            district_id=district.id,
            accused_path="accused.0",
            facts={"names": ["Suresh Kumar"]},
            status="active",
        )
    )
    db.commit()
    body = client.get(f"/cases/{case.id}", headers=_auth(_token(client, officer))).json()
    assert body["included_count"] == 2
    assert body["excluded_count"] == 1
    draft = next(item for item in body["documents"] if item["filename"] == "draft.pdf")
    assert draft["included"] is False
    offence = next(field for field in body["fields"] if field["key"] == "offence_at")
    assert offence["needs_attention"] is True
    assert {item["value"] for item in offence["values"]} == {"2024-06-01T20:10:00", "2024-07-01"}
    fir = next(field for field in body["fields"] if field["key"] == "fir_number")
    assert fir["needs_attention"] is True
    assert any(item["source"] == "case" for item in fir["values"])
    assert len(body["seizures"]) == 2
    assert {row["quantity"] for row in body["seizures"]} == {"10", "20"}
    assert all(row["possible_duplicate"] for row in body["seizures"])
    assert body["people"][0]["person_id"] == str(person.id)
    assert body["missing_dates"] == []
    kinds = [event["kind"] for event in body["timeline"]]
    assert "offence_at" in kinds
    assert "uploaded" in kinds
    text_dump = str(body)
    assert "draft secret" not in text_dump


def test_hidden_linked_case_is_a_count(client, db):
    home = _district(db, f"H{uuid.uuid4().hex[:6].upper()}")
    away = _district(db, f"A{uuid.uuid4().hex[:6].upper()}")
    away.name_en = "Far district"
    away.name_te = "దూర జిల్లా"
    officer = _user(db, role="officer", district=home)
    outsider = _user(db, role="officer", district=away)
    home_case = Case(
        district_id=home.id, fir_number="HOME/9", status="open", created_by=officer.id
    )
    away_case = Case(
        district_id=away.id, fir_number="SECRET-FIR-44", status="open", created_by=outsider.id
    )
    home_doc = _document(db, home, officer)
    away_doc = _document(db, away, outsider)
    _fields(db, home_doc, [("accused.0.name", "Ravi")])
    _fields(db, away_doc, [("accused.0.name", "Ravi")])
    person = Person()
    db.add(person)
    db.flush()
    db.add_all(
        [
            home_case,
            away_case,
            Appearance(
                person_id=person.id,
                document_id=home_doc.id,
                district_id=home.id,
                accused_path="accused.0",
                facts={"names": ["Ravi"]},
                status="active",
            ),
            Appearance(
                person_id=person.id,
                document_id=away_doc.id,
                district_id=away.id,
                accused_path="accused.0",
                facts={"names": ["Ravi"]},
                status="active",
            ),
        ]
    )
    db.flush()
    home_doc.case_id = home_case.id
    away_doc.case_id = away_case.id
    db.commit()
    denied = client.get(f"/cases/{away_case.id}", headers=_auth(_token(client, officer)))
    assert denied.status_code == 404
    body = client.get(f"/cases/{home_case.id}", headers=_auth(_token(client, officer))).json()
    assert body["linked_cases"]["cases"] == []
    assert body["linked_cases"]["hidden"]["count"] == 1
    assert body["linked_cases"]["hidden"]["districts"][0]["name_en"] == "Far district"
    assert "SECRET-FIR-44" not in str(body)


def test_case_list_filters(client, db):
    district = _district(db)
    officer = _user(db, role="officer", district=district)
    case = Case(
        district_id=district.id,
        fir_number="FIND/1",
        title="Brodipet",
        status="under_investigation",
        created_by=officer.id,
    )
    db.add(case)
    db.commit()
    token = _token(client, officer)
    found = client.get("/cases?q=brodi", headers=_auth(token))
    assert found.status_code == 200
    assert found.json()[0]["fir_number"] == "FIND/1"
    assert found.json()[0]["document_count"] == 0
    empty = client.get("/cases?status=closed", headers=_auth(token))
    assert empty.json() == []


def test_case_location_date_and_nature_place_it_on_the_map(client, db):
    home = _district(db)
    officer = _user(db, role="officer", district=home)
    db.commit()
    token = _token(client, officer)
    created = client.post(
        "/cases",
        headers=_auth(token),
        json={
            "district_id": str(home.id),
            "fir_number": "MAP/1",
            "offence_on": "2026-03-04",
            "nature_of_crime": "  Toddy   sale ",
            "latitude": 16.3,
            "longitude": 80.4,
        },
    )
    assert created.status_code == 201
    case = created.json()["case"]
    assert case["offence_on"] == "2026-03-04"
    assert case["nature_of_crime"] == "Toddy sale"
    assert (case["latitude"], case["longitude"]) == (16.3, 80.4)
    points = client.get("/map/cases", headers=_auth(token)).json()["points"]
    placed = next(point for point in points if point["id"] == case["id"])
    assert placed["kind"] == "toddy"
    assert placed["lat"] == 16.3

    half = client.post(
        "/cases",
        headers=_auth(token),
        json={"district_id": str(home.id), "fir_number": "MAP/2", "latitude": 16.3},
    )
    assert half.status_code == 400
    assert half.json()["error"]["code"] == "invalid_location"
    future = client.post(
        "/cases",
        headers=_auth(token),
        json={"district_id": str(home.id), "fir_number": "MAP/3", "offence_on": "2999-01-01"},
    )
    assert future.json()["error"]["code"] == "invalid_offence_date"

    moved = client.patch(
        f"/cases/{case['id']}",
        headers=_auth(token),
        json={"latitude": 17.0, "longitude": 81.0, "nature_of_crime": "ID liquor"},
    )
    assert moved.status_code == 200
    assert moved.json()["case"]["latitude"] == 17.0
    out_of_range = client.patch(
        f"/cases/{case['id']}", headers=_auth(token), json={"longitude": 200}
    )
    assert out_of_range.json()["error"]["code"] == "invalid_location"
    cleared = client.patch(
        f"/cases/{case['id']}",
        headers=_auth(token),
        json={"latitude": None, "longitude": None, "offence_on": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["case"]["latitude"] is None
    assert cleared.json()["case"]["offence_on"] is None
