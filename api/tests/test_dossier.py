"""The person dossier the assistant builds from case records, and how questions reach it."""

from datetime import date

from app.intel.dossier import topic_of, without_topic
from app.library import service as library_service
from app.models import Appearance, Case, DocumentStep, Person, UserDistrict

from test_cases import _auth, _district, _document, _token, _user


def _case(db, district, officer, *, fir, day, nature, lat, crew, litres=None, vehicle=None):
    """One register-style case: each crew entry is (person, name, address, phone, arrest)."""
    case = Case(
        district_id=district.id,
        fir_number=fir,
        created_by=officer.id,
        offence_on=day,
        nature_of_crime=nature,
        latitude=lat,
        longitude=81.8,
    )
    db.add(case)
    db.flush()
    document = _document(db, district, officer)
    document.case_id = case.id
    fields = [("fir_number", fir)]
    if litres is not None:
        fields += [("seizures.0.item", "ID liquor"), ("seizures.0.quantity", str(litres))]
        fields += [("seizures.0.unit", "litres")]
    for index, (person, name, address, phone, arrest) in enumerate(crew):
        db.add(person)
        db.flush()
        fields.append((f"accused.{index}.arrest_status", arrest))
        db.add(
            Appearance(
                person_id=person.id,
                document_id=document.id,
                district_id=district.id,
                accused_path=f"accused.{index}",
                offence_year=day.year,
                facts={
                    "names": [name],
                    "address": address,
                    "father": "Rama",
                    "age": 40,
                    "occupation": "Lorry driver" if index == 0 else "Labourer",
                    "phones": [phone] if phone else [],
                    "vehicles": [vehicle] if vehicle else [],
                },
            )
        )
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="dossier-test",
            raw_output={
                "fields": [
                    {"path": path, "value": value, "confidence": 0.9, "source": value}
                    for path, value in fields
                ]
            },
        )
    )
    db.flush()
    return case


def _world(db):
    """A seller caught with two crews that never meet, one partner from Odisha."""
    home, away = _district(db), _district(db)
    officer = _user(db, role="officer", district=home)
    supervisor = _user(db, role="supervisor")
    for district in (home, away):
        db.add(UserDistrict(user_id=supervisor.id, district_id=district.id))
    lead, crew_a, crew_b, hidden = Person(), Person(), Person(), Person()
    village = "Gokavaram (V), Gokavaram (M), East Godavari District"
    odisha = "Padwa (V), Koraput (M), Koraput District, Odisha"
    _case(
        db,
        home,
        officer,
        fir="1/2026",
        day=date(2026, 1, 5),
        nature="Illicitly Distilled - Liquor",
        lat=17.0,
        litres=10,
        crew=[
            (lead, "Kona Ravi", village, "9000000001", "arrested"),
            (crew_a, "Bonu Appa Rao", odisha, "9000000001", "to be arrested"),
        ],
    )
    _case(
        db,
        home,
        officer,
        fir="2/2026",
        day=date(2026, 2, 1),
        nature="Illicitly Distilled - Liquor",
        lat=17.4,
        litres=30,
        vehicle="AP 05 AB 1234",
        crew=[
            (lead, "K. Ravi", village, None, "arrested"),
            (crew_b, "Gandi Suri", village, None, "arrested"),
        ],
    )
    _case(
        db,
        home,
        officer,
        fir="3/2026",
        day=date(2026, 6, 1),
        nature="Non-Duty Paid - Liquor",
        lat=17.2,
        litres=60,
        vehicle="AP 05 AB 1234",
        crew=[(lead, "Kona Ravi", village, None, "to be arrested")],
    )
    _case(
        db,
        away,
        officer,
        fir="9/2026",
        day=date(2026, 3, 1),
        nature="Duty Paid - Liquor",
        lat=16.0,
        crew=[
            (hidden, "Kona Ravi", village, None, "arrested"),
            (crew_b, "Gandi Suri", village, None, "arrested"),
        ],
    )
    db.commit()
    return officer, supervisor, lead, crew_a, crew_b


def test_dossier_reads_network_roles_border_and_open_arrests(db, client, monkeypatch):
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    officer, _, lead, crew_a, crew_b = _world(db)
    token = _token(client, officer)
    body = client.post(
        "/library/ask", json={"question": "Analyse Kona Ravi"}, headers=_auth(token)
    ).json()
    assert body["kind"] == "dossier" and body["focus"] == "summary"
    dossier = body["dossier"]
    assert dossier["person_id"] == str(lead.id)
    assert dossier["identity"]["names"] == ["Kona Ravi", "K. Ravi"]

    timeline = dossier["timeline"]
    assert timeline["case_count"] == 3 and timeline["total_litres"] == 100
    assert timeline["quickest_return"]["days"] == 27 and timeline["volume_trend"] == "rising"
    assert [item["fir_number"] for item in dossier["wanted"]["cases"]] == ["3/2026"]
    assert dossier["wanted"]["associates"] == [
        {"id": str(crew_a.id), "name": "Bonu Appa Rao", "cases": 1}
    ]

    network = dossier["network"]
    assert {item["id"] for item in network["associates"]} == {str(crew_a.id), str(crew_b.id)}
    assert network["crews"] == 2 and network["shared_phones"] == ["9000000001"]
    partner_a = next(item for item in network["associates"] if item["id"] == str(crew_a.id))
    assert partner_a["home_states"] == ["Odisha"]
    # The other district's case is outside this officer's reach: not counted for crew B.
    partner_b = next(item for item in network["associates"] if item["id"] == str(crew_b.id))
    assert partner_b["case_count"] == 1

    roles = {item["role"] for item in dossier["roles"]}
    assert {"seller", "transporter", "supplier"} <= roles
    border = dossier["cross_border"]
    assert border["states"] == ["Odisha"]
    assert {signal["type"] for signal in border["signals"]} >= {"associate_state", "non_duty_paid"}
    codes = {action["code"] for action in dossier["actions"]}
    assert {"trace_arrest", "habitual", "bail_review", "vehicle", "alert_state"} <= codes
    assert dossier["risk"]["level"] == "high"
    assert dossier["geography"]["spread_km"] > 40
    assert dossier["map_people"][0] == str(lead.id)


def test_follow_ups_use_the_conversation_person_and_named_people(db, client, monkeypatch):
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    officer, _, lead, crew_a, _ = _world(db)
    token = _token(client, officer)
    follow = client.post(
        "/library/ask",
        json={"question": "where do his associates sell?", "person_id": str(lead.id)},
        headers=_auth(token),
    ).json()
    assert follow["kind"] == "dossier" and follow["focus"] == "network"
    assert follow["dossier"]["person_id"] == str(lead.id)

    chip = client.post(
        "/library/ask",
        json={"question": "anything", "person_id": str(lead.id), "focus": "cross_border"},
        headers=_auth(token),
    ).json()
    assert chip["focus"] == "cross_border"

    other = client.post(
        "/library/ask",
        json={"question": "network of Bonu Appa Rao", "person_id": str(lead.id)},
        headers=_auth(token),
    ).json()
    assert other["kind"] == "dossier" and other["dossier"]["person_id"] == str(crew_a.id)


def test_dossier_hides_people_outside_the_officers_districts(db, client):
    officer, supervisor, lead, *_ = _world(db)
    stranger = _user(db, role="officer", district=_district(db))
    db.commit()
    blocked = client.post(
        "/library/ask",
        json={"question": "analyse", "person_id": str(lead.id), "focus": "summary"},
        headers=_auth(_token(client, stranger)),
    )
    assert blocked.status_code == 404
    wide = client.post(
        "/library/ask",
        json={"question": "analyse", "person_id": str(lead.id), "focus": "summary"},
        headers=_auth(_token(client, supervisor)),
    ).json()
    assert wide["dossier"]["timeline"]["case_count"] == 3
    assert wide["dossier"]["hidden_case_count"] == 0


def test_group_map_shows_a_person_with_associates(db, client):
    officer, _, lead, crew_a, crew_b = _world(db)
    token = _token(client, officer)
    people = ",".join(str(item.id) for item in (lead, crew_a, crew_b))
    body = client.get(f"/map/cases?people={people},not-an-id", headers=_auth(token)).json()
    assert sorted(point["fir_number"] for point in body["points"]) == ["1/2026", "2/2026", "3/2026"]
    assert body["group"]["lead"] == "Kona Ravi" and len(body["group"]["names"]) == 3


def test_reading_topics_from_questions():
    assert topic_of("where do his associates sell?") == "network"
    assert topic_of("any cross border links") == "cross_border"
    assert topic_of("is he wanted") == "wanted"
    assert topic_of("what is the punishment under section 8B") is None
    assert without_topic("where do his associates sell?") == ""
    assert without_topic("Analyse Kona Ravi") == "Kona Ravi"
    assert without_topic("where is the bar licence fee rule") == "bar licence fee rule"
