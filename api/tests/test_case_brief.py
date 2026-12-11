"""The case brief the assistant builds from case records, and how questions reach it."""

from datetime import date, timedelta

from app.intel.case_brief import case_topic_of, without_case_topic
from app.library import service as library_service
from app.models import Person

from test_cases import _auth, _district, _token, _user
from test_dossier import _case


def _world(db):
    """A case whose accused is a repeat offender, shares a phone with someone else's case,
    and was caught near a growing cluster of cases."""
    home, away = _district(db), _district(db)
    officer = _user(db, role="officer", district=home)
    lead, partner, stranger, hidden = Person(), Person(), Person(), Person()
    village = "Gokavaram (V), Gokavaram (M)"
    odisha = "Padwa (V), Koraput (M), Koraput District, Odisha"
    today = date.today()
    main = _case(
        db,
        home,
        officer,
        fir="50/2026",
        day=today - timedelta(days=30),
        nature="Non-Duty Paid - Liquor",
        lat=17.0,
        litres=60,
        vehicle="AP 05 AB 1234",
        crew=[
            (lead, "Kona Ravi", village, "9000000001", "arrested"),
            (partner, "Bonu Appa Rao", odisha, None, "to be arrested"),
        ],
    )
    _case(
        db,
        home,
        officer,
        fir="40/2026",
        day=today - timedelta(days=60),
        nature="Illicitly Distilled - Liquor",
        lat=17.001,
        litres=10,
        crew=[(lead, "Kona Ravi", village, None, "arrested")],
    )
    _case(
        db,
        home,
        officer,
        fir="41/2026",
        day=today - timedelta(days=50),
        nature="Fermented Jaggery Wash",
        lat=17.002,
        litres=200,
        crew=[(stranger, "Gandi Suri", village, "9000000001", "arrested")],
    )
    _case(
        db,
        home,
        officer,
        fir="42/2026",
        day=today - timedelta(days=40),
        nature="Duty Paid - Liquor",
        lat=17.003,
        litres=5,
        vehicle="AP 05 AB 1234",
        crew=[(stranger, "Gandi Suri", village, None, "arrested")],
    )
    _case(
        db,
        away,
        officer,
        fir="99/2026",
        day=today - timedelta(days=45),
        nature="Duty Paid - Liquor",
        lat=17.0,
        crew=[(hidden, "Hidden", village, None, "arrested")],
    )
    db.commit()
    return officer, main, lead, partner, stranger


def test_brief_reads_accused_links_place_seizure_and_todo(db, client, monkeypatch):
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    officer, main, lead, partner, stranger = _world(db)
    token = _token(client, officer)
    body = client.post(
        "/library/ask", json={"question": "Analyse case 50/2026"}, headers=_auth(token)
    ).json()
    assert body["kind"] == "case" and body["focus"] == "summary"
    brief = body["brief"]
    assert brief["case_id"] == str(main.id)

    accused = {item["name"]: item for item in brief["accused"]}
    assert accused["Kona Ravi"]["case_count"] == 2 and accused["Kona Ravi"]["label"] == "A1"
    assert accused["Kona Ravi"]["days_since_last"] == 30
    assert accused["Bonu Appa Rao"]["arrest"] == "to be arrested"
    assert accused["Bonu Appa Rao"]["home_states"] == ["Odisha"]

    links = brief["links"]
    assert [item["phone"] for item in links["phones"]] == ["9000000001"]
    assert links["phones"][0]["people"] == [{"id": str(stranger.id), "name": "Gandi Suri"}]
    assert [item["plate"] for item in links["vehicles"]] == ["AP 05 AB 1234"]
    assert {item["fir_number"] for item in links["cases"]} == {"40/2026", "41/2026", "42/2026"}

    place = brief["location"]
    # The other district's case sits on the same spot but is outside this officer's reach.
    assert place["near_total"] == 3 and place["near_recent"] == 3 and place["trend"] == "growing"
    assert place["maker_cases"] == ["41/2026"]

    seizure = brief["seizure"]
    assert seizure["litres"] == 60 and seizure["non_duty_paid"] is True
    assert seizure["larger_than_pct"] is None  # no station on the test cases

    assert brief["cross_border"]["states"] == ["Odisha"]
    todo = {item["code"] for item in brief["todo"]}
    assert {"arrest_pending", "chargesheet_due", "suggest_sections", "draft_chargesheet"} <= todo
    inquiry = {item["code"] for item in brief["inquiry"]}
    assert {"trace", "repeat", "bail", "phone", "vehicle", "source", "hotspot"} <= inquiry
    assert brief["priority"]["level"] == "high"


def test_case_follow_ups_and_several_cases_with_one_number(db, client, monkeypatch):
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    officer, main, *_ = _world(db)
    token = _token(client, officer)
    follow = client.post(
        "/library/ask",
        json={"question": "what is still pending?", "case_id": str(main.id)},
        headers=_auth(token),
    ).json()
    assert follow["kind"] == "case" and follow["focus"] == "todo"
    chip = client.post(
        "/library/ask",
        json={"question": "anything", "case_id": str(main.id), "focus": "similar"},
        headers=_auth(token),
    ).json()
    assert chip["focus"] == "similar"

    home = main.district_id
    from app.models import Case

    db.add(Case(district_id=home, fir_number="50/2025", created_by=officer.id))
    twin = _district(db)
    db.add(Case(district_id=twin.id, fir_number="50/2026", created_by=officer.id))
    db.commit()
    # The twin is in a district this officer cannot open, so the number still means one case.
    single = client.post(
        "/library/ask", json={"question": "FIR 50 / 2026"}, headers=_auth(token)
    ).json()
    assert single["kind"] == "case" and single["brief"]["case_id"] == str(main.id)


def test_case_brief_is_hidden_outside_the_officers_districts(db, client):
    _, main, *_ = _world(db)
    stranger = _user(db, role="officer", district=_district(db))
    db.commit()
    blocked = client.post(
        "/library/ask",
        json={"question": "analyse", "case_id": str(main.id), "focus": "summary"},
        headers=_auth(_token(client, stranger)),
    )
    assert blocked.status_code == 404
    unknown = client.post(
        "/library/ask",
        json={"question": "Analyse case 50/2026"},
        headers=_auth(_token(client, stranger)),
    ).json()
    assert unknown.get("kind") != "case"


def test_reading_case_topics_from_questions():
    assert case_topic_of("what is still pending?") == "todo"
    assert case_topic_of("who are the accused") == "accused"
    assert case_topic_of("how big was the seizure") == "seizure"
    assert case_topic_of("any similar cases elsewhere?") == "similar"
    assert case_topic_of("what lines of inquiry?") == "inquiry"
    assert without_case_topic("where did it happen") == ""
    assert without_case_topic("what is the punishment under section 8B") != ""
