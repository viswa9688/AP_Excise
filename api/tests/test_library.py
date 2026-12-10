import json
import shutil
from pathlib import Path

import pytest
from app.library import people as people_module
from app.library import service as library_service
from app.library.answer import Source, check_citations, extractive_answer
from app.library.chunk import normalise_section, split_document
from app.library.load import load_library
from app.library.search import Hit, search, search_terms, section_refs
from app.models import Appearance, Case, Person

from test_cases import _auth, _district, _document, _token, _user

LIBRARY = Path(__file__).resolve().parents[2] / "sample_data" / "library"
PAGES = [
    "CONTENTS\n1. Short title and extent\n2. Definitions\n3. Penalty for transport",
    "1. Short title and extent - (1) This Act may be called the Test Act.\n"
    "2. Definitions - In this Act, liquor means any intoxicant.\n"
    "1. Substituted by Act No. 5 of 1997, section 2.",
    "3. Penalty for transport\nof illicit liquor - Whoever transports illicit liquor "
    "shall be punished with imprisonment up to five years.",
]


@pytest.fixture
def small_library(tmp_path: Path) -> Path:
    shutil.copy(LIBRARY / "ap-prohibition-act-1995.pdf", tmp_path / "prohibition.pdf")
    catalog = json.loads((LIBRARY / "library.json").read_text())
    entry = next(item for item in catalog["documents"] if item["slug"] == "ap-prohibition-act-1995")
    (tmp_path / "library.json").write_text(
        json.dumps({"documents": [{**entry, "file": "prohibition.pdf"}]})
    )
    return tmp_path


def test_split_document_follows_sections_and_skips_contents_and_footnotes() -> None:
    passages = split_document(PAGES, "act")
    assert [passage.label for passage in passages] == ["Section 1", "Section 2", "Section 3"]
    assert passages[2].heading == "Penalty for transport of illicit liquor"
    assert passages[2].page == 3
    assert "Substituted" not in passages[1].text
    assert normalise_section("8-B") == normalise_section("8B") == "8b"


def test_query_terms_and_section_references() -> None:
    assert search_terms("What is the punishment for ID liquor?") == [
        "punishment",
        "punished",
        "imprisonment",
        "illicitly",
        "distilled",
        "liquor",
    ]
    assert section_refs("Explain section 8-B and rule 29, also 7-B") == ["8b", "29", "7b"]


def test_check_citations_drops_unknown_numbers() -> None:
    hit = Hit("1", "doc", "Doc", "Doc", "Ref", "doc.pdf", "act", "Section 1", "", 1, "x", 0, 1)
    sources = [Source(1, hit, "x"), Source(2, hit, "y")]
    answer, used = check_citations("Fine is ₹2 lakh [2][7]. See also [1].\nNOT_FOUND", sources)
    assert answer == "Fine is ₹2 lakh [2]. See also [1]."
    assert used == [2, 1]
    quoted, numbers = extractive_answer(
        "punishment for transport",
        [Source(1, hit, "Whoever transports liquor shall be punished with imprisonment.")],
    )
    assert quoted.endswith("[1]") and numbers == [1]


def test_load_search_and_ask_in_practice_mode(db, client, small_library: Path, monkeypatch) -> None:
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    counts = load_library(db, small_library)
    db.commit()
    assert counts["ap-prohibition-act-1995"] > 40
    hits = search(db, "section 8-B")
    assert hits[0].label == "Section 8-B"
    assert search(db, "bail")[0].label == "Section 11-A"

    officer = _user(db, role="admin")
    db.commit()
    token = _token(client, officer)
    listed = client.get("/library", headers=_auth(token)).json()
    assert listed["mode"] == "passages"
    assert listed["documents"][0]["slug"] == "ap-prohibition-act-1995"

    response = client.post(
        "/library/ask",
        json={"question": "What is the punishment for transporting illicitly distilled liquor?"},
        headers=_auth(token),
    )
    body = response.json()
    assert response.status_code == 200
    assert body["found"] is True and body["mode"] == "passages"
    assert body["cited"]
    assert all(f"[{number}]" in body["answer"] for number in body["cited"])
    labels = [source["label"] for source in body["sources"]]
    assert "Section 8-B" in labels and "Section 8-A" in labels

    missing = client.post(
        "/library/ask", json={"question": "capital of France"}, headers=_auth(token)
    ).json()
    assert missing["found"] is False

    off_topic = client.post(
        "/library/ask",
        json={"question": "minimum liquor accepted for transport from andhra to telangana"},
        headers=_auth(token),
    ).json()
    assert off_topic["found"] is False

    telugu = client.post(
        "/library/ask", json={"question": "బెయిల్ ఎవరు ఇస్తారు?"}, headers=_auth(token)
    ).json()
    assert "telugu_needs_model" in telugu["notices"]


def test_library_file_stays_inside_the_folder(db, client, small_library, monkeypatch) -> None:
    load_library(db, small_library)
    db.commit()
    monkeypatch.setattr(library_service, "library_folder", lambda: small_library)
    user = _user(db, role="admin")
    db.commit()
    token = _token(client, user)
    ok = client.get("/library/ap-prohibition-act-1995/file", headers=_auth(token))
    assert ok.status_code == 200 and ok.content.startswith(b"%PDF")
    assert client.get("/library/nope/file", headers=_auth(token)).status_code == 404
    assert client.get("/library/ap-prohibition-act-1995/file").status_code == 401


def test_ask_uses_model_and_falls_back_when_it_fails(db, client, small_library, monkeypatch):
    load_library(db, small_library)
    user = _user(db, role="admin")
    db.commit()

    class Result:
        text = "Up to eight years [2] and a fine [9]."

    class Model:
        def complete(self, *, messages, **_):
            assert "untrusted" in messages[0]["content"]
            assert "simple, everyday English" in messages[0]["content"]
            return Result()

    class Broken:
        def complete(self, **_):
            raise RuntimeError("down")

    monkeypatch.setattr(library_service, "library_model", lambda: Model())
    body = library_service.ask(db, user, "punishment for transport of illicitly distilled liquor")
    assert body["mode"] == "model" and body["answer"] == "Up to eight years [2] and a fine."
    assert body["cited"] == [2]

    monkeypatch.setattr(library_service, "library_model", lambda: Broken())
    body = library_service.ask(db, user, "punishment for transport of illicitly distilled liquor")
    assert body["mode"] == "passages" and "model_failed" in body["notices"] and body["found"]


def _accused(db, district, officer, *, fir, names, address, father=None, partner=None):
    case = Case(district_id=district.id, fir_number=fir, created_by=officer.id)
    db.add(case)
    db.flush()
    document = _document(db, district, officer)
    document.case_id = case.id
    for index, (person, name) in enumerate([names, *(partner or [])]):
        db.add(person)
        db.flush()
        db.add(
            Appearance(
                person_id=person.id,
                document_id=document.id,
                district_id=district.id,
                accused_path=f"accused.{index}",
                facts={"names": [name], "address": address, "father": father, "age": 40},
            )
        )
    db.flush()
    return case


def test_person_lookup_by_name_and_village_stays_in_district(db, client, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(library_service, "library_model", lambda: calls.append(1))
    people_module.reset_place_cache()
    home, away = _district(db), _district(db)
    officer = _user(db, role="officer", district=home)
    stranger = _user(db, role="officer", district=away)
    ravi, sita, ravi_away = Person(), Person(), Person()
    _accused(
        db,
        home,
        officer,
        fir="11/2026",
        names=(ravi, "Ravi Kumar"),
        address="Gokavaram (V), Gokavaram (M)",
        father="Rama",
        partner=[(sita, "Sita Devi")],
    )
    _accused(
        db,
        home,
        officer,
        fir="12/2026",
        names=(ravi, "Ravi Kumar"),
        address="Gokavaram (V), Gokavaram (M)",
    )
    _accused(
        db,
        away,
        stranger,
        fir="99/2026",
        names=(ravi_away, "Ravi Kumar"),
        address="Tuni (V), Tuni (M)",
    )
    db.commit()
    token = _token(client, officer)

    # One clear match opens that person's dossier straight away.
    body = client.post(
        "/library/ask", json={"question": "Ravi Kumar from Gokavaram"}, headers=_auth(token)
    ).json()
    assert body["kind"] == "dossier" and body["found"] is True
    dossier = body["dossier"]
    assert dossier["person_id"] == str(ravi.id) and dossier["timeline"]["case_count"] == 2
    assert {item["fir_number"] for item in dossier["cases"]} == {"11/2026", "12/2026"}
    assert [item["id"] for item in dossier["network"]["associates"]] == [str(sita.id)]
    assert dossier["identity"]["fathers"] == ["Rama"]

    by_name = client.post(
        "/library/ask", json={"question": "Ravi Kumar"}, headers=_auth(token)
    ).json()
    assert by_name["kind"] == "dossier" and by_name["dossier"]["person_id"] == str(ravi.id)

    village = client.post(
        "/library/ask", json={"question": "accused in Gokavaram village"}, headers=_auth(token)
    ).json()
    assert {person["id"] for person in village["people"]["people"]} == {str(ravi.id), str(sita.id)}

    hidden = client.post(
        "/library/ask", json={"question": "Ravi Kumar from Tuni"}, headers=_auth(token)
    ).json()
    assert hidden["kind"] == "people" and hidden["found"] is False
    assert calls == []


def test_people_overview_ranks_repeat_offenders_and_explains_links(db, client) -> None:
    home, away = _district(db), _district(db)
    officer = _user(db, role="officer", district=home)
    other_officer = _user(db, role="officer", district=away)
    leader, partner, loner, hidden = Person(), Person(), Person(), Person()
    address = "Gokavaram (V), Gokavaram (M)"
    for fir in ("21/2026", "22/2026", "23/2026"):
        _accused(
            db,
            home,
            officer,
            fir=fir,
            names=(leader, "Kona Ravi"),
            address=address,
            partner=[(partner, "Gandi Suri")] if fir != "23/2026" else None,
        )
    _accused(db, home, officer, fir="24/2026", names=(loner, "Bonu Appa Rao"), address=address)
    _accused(
        db, away, other_officer, fir="31/2026", names=(hidden, "Hidden Person"), address=address
    )
    shared = db.query(Appearance).filter(Appearance.person_id == loner.id).one()
    shared.facts = {**shared.facts, "phones": ["9000000001"]}
    first = db.query(Appearance).filter(Appearance.person_id == leader.id).first()
    first.facts = {**first.facts, "phones": ["9000000001"]}
    db.commit()
    token = _token(client, officer)

    overview = client.get("/people/overview?min_cases=1", headers=_auth(token)).json()
    assert [item["name"] for item in overview["people"]][:2] == ["Kona Ravi", "Gandi Suri"]
    assert "Hidden Person" not in {item["name"] for item in overview["people"]}
    top = overview["people"][0]
    assert top["case_count"] == 3 and top["linked_count"] == 1 and top["shared_phone"] is True
    assert overview["summary"]["repeat_offenders"] == 2
    assert overview["summary"]["networks"] == 1 and overview["summary"]["shared_phones"] == 1

    repeat = client.get("/people/overview?min_cases=2", headers=_auth(token)).json()
    assert repeat["total"] == 2
    by_village = client.get("/people/overview?q=gokavaram", headers=_auth(token)).json()
    assert by_village["total"] == 3

    links = client.get(f"/people/{leader.id}/connections", headers=_auth(token)).json()
    assert links["network_size"] == 3
    reasons = {item["name"]: item for item in links["connections"]}
    assert reasons["Gandi Suri"]["shared_cases"] == 2
    assert reasons["Bonu Appa Rao"]["shared_phones"] == ["9000000001"]
    assert all(len(item["co_accused"]) <= 1 for item in links["cases"].values())

    blocked = client.get(f"/people/{hidden.id}/connections", headers=_auth(token))
    assert blocked.status_code == 404


def test_crime_map_places_cases_marks_repeat_offenders_and_maps_one_person(db, client) -> None:
    from datetime import date

    home, away = _district(db), _district(db)
    officer = _user(db, role="officer", district=home)
    other = _user(db, role="officer", district=away)
    repeat, once, nowhere, hidden = Person(), Person(), Person(), Person()
    first = _accused(db, home, officer, fir="41/2026", names=(repeat, "Kona Ravi"), address="X")
    second = _accused(db, home, officer, fir="42/2026", names=(repeat, "K. Ravi"), address="X")
    third = _accused(db, home, officer, fir="43/2026", names=(once, "Bonu Appa Rao"), address="X")
    unplaced = _accused(
        db, home, officer, fir="44/2026", names=(nowhere, "Gandi Suri"), address="X"
    )
    away_case = _accused(db, away, other, fir="51/2026", names=(hidden, "Hidden"), address="X")
    for case, lat, nature, day in (
        (first, 17.1, "Illicitly Distilled - Liquor", date(2025, 3, 1)),
        (second, 17.2, "Fermented Jaggery Wash", date(2026, 1, 5)),
        (third, 17.3, "Duty Paid - Liquor", date(2026, 2, 9)),
        (away_case, 16.1, "Public Consumption", date(2026, 2, 9)),
    ):
        case.latitude, case.longitude, case.nature_of_crime, case.offence_on = (
            lat,
            81.8,
            nature,
            day,
        )
    unplaced.nature_of_crime = "Public Consumption"
    db.commit()
    token = _token(client, officer)

    everything = client.get("/map/cases", headers=_auth(token)).json()
    assert [point["fir_number"] for point in everything["points"]] == [
        "41/2026",
        "42/2026",
        "43/2026",
    ]
    assert everything["unplaced"] == 1 and everything["years"] == [2026, 2025]
    kinds = {point["fir_number"]: point["kind"] for point in everything["points"]}
    assert kinds == {"41/2026": "id_liquor", "42/2026": "jaggery", "43/2026": "duty_paid"}
    assert everything["points"][0]["repeat"] is True
    assert everything["points"][0]["accused"][0][2] == 2

    repeat_only = client.get("/map/cases?repeat_only=true", headers=_auth(token)).json()
    assert {point["fir_number"] for point in repeat_only["points"]} == {"41/2026", "42/2026"}
    jaggery = client.get("/map/cases?kind=jaggery&year=2026", headers=_auth(token)).json()
    assert [point["fir_number"] for point in jaggery["points"]] == ["42/2026"]

    route = client.get(f"/map/cases?person_id={repeat.id}", headers=_auth(token)).json()
    assert [point["fir_number"] for point in route["points"]] == ["41/2026", "42/2026"]
    assert route["person"]["first_offence"] == "2025-03-01"
    blocked = client.get(f"/map/cases?person_id={hidden.id}", headers=_auth(token)).json()
    assert blocked["points"] == [] and blocked["person"] is None
