import uuid

from app.auth.passwords import hash_password
from app.graph.build import build_history, build_network, phone_key
from app.models import Appearance, AuditLog, Case, District, Document, Person, User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

VSP = "vsp"
GNT = "gnt"


def _row(person, district, phones=None, vehicles=None, names=None, case_id=None, document=None):
    document_id = document or str(uuid.uuid4())
    return {
        "id": document_id,
        "person_id": person,
        "document_id": document_id,
        "district_id": district,
        "phones": phones or [],
        "vehicles": vehicles or [],
        "names": names or [person],
        "case_id": case_id,
        "filename": f"{document_id}.pdf",
        "accused_path": "accused.0",
    }


def _case(case_id, district, fir, offence_on=None, status="open"):
    return {
        "id": case_id,
        "district_id": district,
        "fir_number": fir,
        "status": status,
        "district_name_en": "Visakhapatnam" if district == VSP else "Guntur",
        "district_name_te": "విశాఖపట్నం" if district == VSP else "గుంటూరు",
        "offence_on": offence_on,
    }


def _graph(focus, rows, cases, possible=None, allowed=None, **kwargs):
    return build_network(
        focus,
        rows,
        cases,
        possible or [],
        allowed if allowed is not None else {VSP},
        depth=kwargs.get("depth", 2),
        node_cap=kwargs.get("node_cap", 40),
        widely_shared=kwargs.get("widely_shared", 5),
        expand=kwargs.get("expand", set()),
    )


def test_phone_key_uses_the_last_ten_digits():
    assert phone_key("+91 98480 12301") == phone_key("9848012301")
    assert phone_key("09848012301") == "9848012301"


def test_shared_phone_and_vehicle_connect_two_people():
    rows = [
        _row("a", VSP, phones=["9848012301"], vehicles=["AP09ZZ1001"], names=["Ravi"], case_id="c1"),
        _row("b", VSP, phones=["+91 98480 12301"], vehicles=["ap09 zz1001"], names=["Babu"], case_id="c2"),
    ]
    cases = [_case("c1", VSP, "FIR-1"), _case("c2", VSP, "FIR-2")]
    graph = _graph("a", rows, cases)
    ids = {node["id"] for node in graph["nodes"]}
    assert "person:b" in ids
    assert "phone:9848012301" in ids
    assert "vehicle:ap09zz1001" in ids
    assert "case:c1" in ids
    kinds = {edge["kind"] for edge in graph["edges"]}
    assert "uses_phone" in kinds
    assert "uses_vehicle" in kinds
    phone = next(node for node in graph["nodes"] if node["kind"] == "phone")
    assert phone["reason"] == "same_phone"
    assert graph["nodes"][0]["connections"] if False else next(
        node["connections"] for node in graph["nodes"] if node["id"] == "person:a"
    ) == 1


def test_possible_pair_is_not_counted_as_two_people():
    rows = [
        _row("a", VSP, phones=["9848012301"], names=["Venkata Ramana"]),
        _row("b", VSP, phones=["9848012301"], names=["V. Ramana"]),
    ]
    graph = _graph("a", rows, [], possible=[{"left": "a", "right": "b", "sources": []}])
    kinds = {edge["kind"] for edge in graph["edges"]}
    assert "possible_same_person" in kinds
    assert "uses_phone" not in kinds
    focus = next(node for node in graph["nodes"] if node["id"] == "person:a")
    assert focus["connections"] == 0
    assert focus["most_connected"] is False


def test_widely_shared_counts_visible_people_only():
    rows = [_row("a", VSP, phones=["9000000001"], names=["Ravi"])]
    rows += [_row(f"p{index}", VSP, phones=["9000000001"], names=[f"Person {index}"]) for index in range(4)]
    rows.append(_row("hidden", GNT, phones=["9000000001"], names=["Secret"], case_id="secret"))
    cases = [_case("secret", GNT, "FIR-SECRET")]
    collapsed = _graph("a", rows, cases, widely_shared=5)
    phone = next(node for node in collapsed["nodes"] if node["kind"] == "phone")
    assert phone["widely_shared"] is True
    assert phone["collapsed"] is True
    assert all(not node["id"].startswith("person:p") for node in collapsed["nodes"])
    open_graph = _graph("a", rows, cases, widely_shared=5, expand={"phone:9000000001"})
    assert any(node["id"] == "person:p0" for node in open_graph["nodes"])
    below = _graph("a", rows[:4] + rows[-1:], [], widely_shared=5)
    own = next(node for node in below["nodes"] if node["kind"] == "phone")
    assert own["widely_shared"] is False


def test_hidden_district_leaks_no_name_number_or_case():
    rows = [
        _row("a", VSP, phones=["9111222333"], names=["Ravi"], case_id="home"),
        _row("secret", GNT, phones=["9111222333"], names=["Godavari Prasad"], case_id="secret"),
    ]
    cases = [_case("home", VSP, "FIR-HOME"), _case("secret", GNT, "FIR-SECRET")]
    graph = _graph("a", rows, cases)
    dumped = str(graph)
    assert "Godavari Prasad" not in dumped
    assert "FIR-SECRET" not in dumped
    assert "person:secret" not in {node["id"] for node in graph["nodes"]}
    phone = next(node for node in graph["nodes"] if node["kind"] == "phone")
    assert phone["id"] == "phone:9111222333"
    assert phone["reason"] == "uses_phone"
    focus = next(node for node in graph["nodes"] if node["id"] == "person:a")
    assert focus["hidden"]["count"] == 1
    assert focus["hidden"]["districts"][0]["name_en"] == "Guntur"
    assert _graph("secret", rows, cases) is None


def test_a_phone_recorded_only_in_a_hidden_district_stays_off_the_network():
    rows = [
        _row("a", VSP, phones=["1111111111"], names=["Ravi"], case_id="home"),
        _row("a", GNT, phones=["2222222222"], names=["Secret Ravi"], case_id="secret"),
    ]
    cases = [_case("home", VSP, "FIR-HOME"), _case("secret", GNT, "FIR-SECRET")]
    graph = _graph("a", rows, cases)
    dumped = str(graph)
    assert "phone:1111111111" in {node["id"] for node in graph["nodes"]}
    assert "2222222222" not in dumped
    assert "Secret Ravi" not in dumped
    assert "FIR-SECRET" not in dumped


def test_cap_keeps_a_direct_link_and_counts_the_rest():
    rows = [
        _row("a", VSP, phones=["9848012301"], names=["Ravi"]),
        _row("b", VSP, phones=["9848012301"], names=["Babu"]),
    ]
    graph = _graph("a", rows, [], node_cap=2)
    ids = [node["id"] for node in graph["nodes"]]
    assert ids[0] == "person:a"
    assert "phone:9848012301" in ids
    assert "person:b" not in ids
    assert graph["omitted"] >= 1


def test_a_corrected_phone_changes_who_is_connected():
    shared = [
        _row("a", VSP, phones=["1111111111"], names=["Ravi"]),
        _row("b", VSP, phones=["1111111111"], names=["Babu"]),
    ]
    corrected = [
        _row("a", VSP, phones=["2222222222"], names=["Ravi"]),
        shared[1],
    ]
    before = _graph("a", shared, [])
    after = _graph("a", corrected, [])
    assert any(node["id"] == "person:b" for node in before["nodes"])
    assert all(node["id"] != "person:b" for node in after["nodes"])


def test_depth_one_stops_before_the_other_person():
    rows = [
        _row("a", VSP, phones=["9848012301"], names=["Ravi"]),
        _row("b", VSP, phones=["9848012301"], names=["Babu"]),
    ]
    graph = _graph("a", rows, [], depth=1)
    assert any(node["kind"] == "phone" for node in graph["nodes"])
    assert all(node["id"] != "person:b" for node in graph["nodes"])


def test_history_orders_dates_and_hides_other_districts():
    cases = [
        _case("late", VSP, "FIR-LATE", "2022-06-01"),
        _case("early", VSP, "FIR-EARLY", "2019-06-01", status="under_investigation"),
        _case("none", VSP, "FIR-NONE", None),
        _case("away", GNT, "FIR-AWAY", "2020-06-01"),
    ]
    history = build_history(cases, {VSP})
    assert [item["fir_number"] for item in history["cases"]] == ["FIR-EARLY", "FIR-LATE", "FIR-NONE"]
    assert history["cases"][0]["offence_on"] == "2019-06-01"
    assert history["hidden"]["count"] == 1
    assert "FIR-AWAY" not in str(history["cases"])


def test_unreviewed_and_other_district_focus_are_refused(client: TestClient, db: Session):
    district = District(code=f"T{uuid.uuid4().hex[:6].upper()}", name_en="Visakhapatnam", name_te="విశాఖపట్నం")
    other = District(code=f"T{uuid.uuid4().hex[:6].upper()}", name_en="Guntur", name_te="గుంటూరు")
    db.add_all([district, other])
    db.flush()
    officer = User(
        email=f"officer-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name="Officer",
        role="officer",
        district_id=district.id,
        is_active=True,
    )
    db.add(officer)
    db.flush()
    hidden_person = Person()
    open_person = Person()
    db.add_all([hidden_person, open_person])
    db.flush()
    hidden_doc = _document(db, other, officer)
    open_doc = _document(db, district, officer, review_status="open")
    db.add(Appearance(person_id=hidden_person.id, document_id=hidden_doc.id, district_id=other.id, accused_path="accused.0", facts={"names": ["Secret"], "phones": ["9000000099"]}, status="active"))
    db.add(Appearance(person_id=open_person.id, document_id=open_doc.id, district_id=district.id, accused_path="accused.0", facts={"names": ["Draft"], "phones": ["9000000088"]}, status="active"))
    db.commit()
    token = _token(client, officer)
    hidden = client.get(f"/people/{hidden_person.id}/network", headers={"Authorization": f"Bearer {token}"})
    draft = client.get(f"/people/{open_person.id}/network", headers={"Authorization": f"Bearer {token}"})
    assert hidden.status_code == 404
    assert draft.status_code == 404
    assert db.query(AuditLog).filter(AuditLog.action == "people.network_open", AuditLog.entity_id == hidden_person.id).count() == 0


def test_opening_a_network_audits_ids_only(client: TestClient, db: Session):
    district = District(code=f"T{uuid.uuid4().hex[:6].upper()}", name_en="Visakhapatnam", name_te="విశాఖపట్నం")
    db.add(district)
    db.flush()
    officer = User(
        email=f"officer-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("correct-password"),
        full_name="Officer",
        role="officer",
        district_id=district.id,
        is_active=True,
    )
    db.add(officer)
    db.flush()
    person = Person()
    other = Person()
    db.add_all([person, other])
    db.flush()
    case = Case(district_id=district.id, fir_number=f"FIR-{uuid.uuid4().hex[:6]}", status="open", created_by=officer.id)
    db.add(case)
    db.flush()
    first = _document(db, district, officer, case_id=case.id)
    second = _document(db, district, officer)
    db.add(Appearance(person_id=person.id, document_id=first.id, district_id=district.id, accused_path="accused.0", facts={"names": ["Ravi"], "phones": ["9848012301"]}, status="active"))
    db.add(Appearance(person_id=other.id, document_id=second.id, district_id=district.id, accused_path="accused.0", facts={"names": ["Babu"], "phones": ["9848012301"], "vehicles": ["AP31AB1202"]}, status="active"))
    db.commit()
    token = _token(client, officer)
    opened = client.get(f"/people/{person.id}/network", headers={"Authorization": f"Bearer {token}"})
    assert opened.status_code == 200
    body = opened.json()
    assert any(node["id"] == f"person:{other.id}" for node in body["nodes"])
    entry = (
        db.query(AuditLog)
        .filter(AuditLog.action == "people.network_open", AuditLog.entity_id == person.id)
        .one()
    )
    assert entry.detail == {"person_id": str(person.id), "depth": 2}
    assert "9848012301" not in str(entry.detail)
    assert "Ravi" not in str(entry.detail)
    history = client.get(f"/people/{person.id}/history", headers={"Authorization": f"Bearer {token}"})
    assert history.status_code == 200
    assert history.json()["cases"][0]["fir_number"] == case.fir_number


def _document(db, district, user, *, review_status="reviewed", case_id=None):
    document = Document(
        district_id=district.id,
        case_id=case_id,
        storage_key=f"documents/{uuid.uuid4()}/note.pdf",
        filename="note.pdf",
        content_type="application/pdf",
        byte_size=10,
        uploaded_by=user.id,
        processing_status="done",
        review_status=review_status,
        review_revision=1,
    )
    db.add(document)
    db.flush()
    return document


def _token(client: TestClient, user: User) -> str:
    response = client.post("/auth/login", json={"email": user.email, "password": "correct-password"})
    assert response.status_code == 200
    return response.json()["access_token"]
