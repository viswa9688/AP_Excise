from datetime import date

from app.fir.export import export_fir
from app.fir.service import get_fir
from app.models import Appearance, Case, Document, DocumentStep, Station
from app.register.load import load_rows, render
from app.register.parse import parse_accused, parse_row, split_section, vehicle_numbers
from app.review.service import reviewed_record

from test_cases import _auth, _district, _token, _user

ROW = {
    "A": "2",
    "B": "DEVARAPALLI\nEast Godavari District",
    "C": "841/2025\n03-01-2025",
    "D": "6-126/1, -, near high school, Devarapalli, Devarapalli",
    "E": "Fermented Jaggery Wash",
    "F": "u/s - r/w 7B r/w 8A, 7B r/w 8B of AP Prohibition Act, 1995",
    "G": "SHO, DEVARAPALLI",
    "H": "A-1 -  Test Accused-1853, R/o Devarapalli (V), Devarapalle (M).\n\n",
    "I": "A-2 -  Test Accused-77, R/o Gowripatnam (V), Devarapalle (M).",
    "J": "Seized 10 Ltrs of ID Liquor and one Motor Cycle ,Regd.No.AP 39 FP 3879",
    "K": "Fermented Jaggery Wash : 6300.000 Lts, Illicitly Distilled - Liquor : 35.000 Lts",
    "L": "6335",
    "M": "0",
    "N": "0",
    "O": "1",
    "P": "17.032",
    "Q": "81.5563",
}


class _Storage:
    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}

    def save(self, key: str, data: bytes, content_type: str) -> str:
        self.saved[key] = data
        return key


def test_parse_row_reads_every_column() -> None:
    row = parse_row(ROW)
    assert row is not None
    assert row.station == "DEVARAPALLI"
    assert row.district == "East Godavari"
    assert row.crime_number == "841/2025"
    assert row.offence_on == date(2025, 1, 3)
    assert row.place == "6-126/1, near high school, Devarapalli"
    assert row.act == "AP Prohibition Act, 1995"
    assert row.section == "7B r/w 8A, 7B r/w 8B"
    assert [(item.name, item.village, item.arrested) for item in row.accused] == [
        ("Test Accused-1853", "Devarapalli", True),
        ("Test Accused-77", "Gowripatnam", False),
    ]
    assert [(item.item, item.quantity, item.unit) for item in row.seizures] == [
        ("Fermented Jaggery Wash", "6300", "litres"),
        ("Illicitly Distilled - Liquor", "35", "litres"),
    ]
    assert row.vehicle_numbers == ["AP 39 FP 3879"]
    assert (row.latitude, row.longitude) == (17.032, 81.5563)


def test_parse_row_skips_header_and_total_rows() -> None:
    assert parse_row({"A": "S.No", "B": "Name of the station"}) is None
    assert parse_row({"A": "\xa0", "G": "Total:-", "L": "761169.946"}) is None


def test_split_section_and_vehicle_numbers() -> None:
    assert split_section("u/s 34(a) r/w 34(1)(i) of AP Excise Act, 1968") == (
        "AP Excise Act, 1968",
        "34(a) r/w 34(1)(i)",
    )
    assert split_section("") == (None, None)
    assert vehicle_numbers("AP 20 R 3524 Splendor and ap-5-dj-0536") == [
        "AP 20 R 3524",
        "AP 05 DJ 0536",
    ]
    assert parse_accused("", arrested=True) == []


def test_render_points_fields_at_their_words() -> None:
    row = parse_row(ROW)
    text, fields = render(row, "Devarapalli", "East Godavari")
    for field in fields:
        assert text[field["start_offset"] : field["end_offset"]] == field["value"]
    paths = {field["path"] for field in fields}
    assert {"nature_of_crime", "detected_by", "accused.1.arrest_status"} <= paths


def test_load_rows_builds_reviewed_cases_and_groups_people(db, client) -> None:
    admin = _user(db, role="admin")
    first = parse_row(ROW)
    second = parse_row({**ROW, "A": "3", "C": "900/2025\n05-01-2025", "I": ""})
    storage = _Storage()
    counts = load_rows(db, admin, [first, second, first], storage)
    db.commit()
    assert {key: counts[key] for key in ("cases", "appearances", "people", "skipped")} == {
        "cases": 2,
        "appearances": 3,
        "people": 2,
        "skipped": 1,
    }
    case = db.query(Case).filter(Case.fir_number == "841/2025", Case.source == "register").one()
    assert case.nature_of_crime == "Fermented Jaggery Wash"
    station = db.get(Station, case.station_id)
    assert station.name_en == "Devarapalli"
    document = db.query(Document).filter(Document.case_id == case.id).one()
    assert document.review_status == "reviewed"
    assert storage.saved[document.storage_key].startswith(b"CRIME REGISTER ENTRY")
    values = {
        field["path"]: field["current_value"] for field in reviewed_record(db, document)["fields"]
    }
    assert values["accused.0.arrest_status"] == "arrested"
    assert values["vehicles.0.registration_number"] == "AP 39 FP 3879"
    assert db.query(DocumentStep).filter(DocumentStep.document_id == document.id).count() == 2
    first_accused = db.query(Appearance).filter(Appearance.accused_path == "accused.0").all()
    assert len({row.person_id for row in first_accused}) == 1
    facts = first_accused[0].facts
    assert "Test" not in facts["names"][0]
    assert facts["father"] and facts["age"] and facts["relation"] in {"S/o", "W/o", "D/o"}
    assert "Devarapalli (V)" in facts["address"]

    token = _token(client, admin)
    listed = client.get("/cases?limit=1&nature=Fermented Jaggery Wash", headers=_auth(token))
    assert listed.status_code == 200
    assert listed.headers["X-Total-Count"] == "2"
    assert len(listed.json()) == 1
    assert listed.json()[0]["station"]["name_en"] == "Devarapalli"
    filters = client.get("/cases/filters", headers=_auth(token)).json()
    assert filters["natures"] == [{"value": "Fermented Jaggery Wash", "count": 2}]
    assert [item["name_en"] for item in filters["stations"]] == ["Devarapalli"]

    form = get_fir(db, admin, case.id)
    lines = {line["label"]: line["value"] for item in form["items"] for line in item["lines"]}
    assert lines["P&E Station"] == "Devarapalli"
    assert lines["Sections"] == "u/s 7B r/w 8A, 7B r/w 8B of AP Prohibition Act, 1995"
    assert lines["A-1 (arrested)"] == facts["names"][0]
    assert lines["GD Entry Ref. No."] is None
    pdf, media, name = export_fir(form, "pdf")
    assert media == "application/pdf" and pdf.startswith(b"%PDF") and name == "FIR-841-2025.pdf"
    exported = client.get(f"/cases/{case.id}/fir/export?file_format=docx", headers=_auth(token))
    assert exported.status_code == 200
    assert exported.content[:2] == b"PK"


def test_fir_is_hidden_outside_the_officers_district(db, client) -> None:
    admin = _user(db, role="admin")
    load_rows(db, admin, [parse_row(ROW)], _Storage())
    officer = _user(db, role="officer", district=_district(db))
    db.commit()
    case = db.query(Case).filter(Case.source == "register").one()
    response = client.get(f"/cases/{case.id}/fir", headers=_auth(_token(client, officer)))
    assert response.status_code == 404


def test_personify_names_everyone_and_plants_linked_repeat_offenders() -> None:
    from collections import Counter
    from datetime import date

    from app.register.people import personify

    rows = []
    for number in range(120):
        row = parse_row({**ROW, "A": str(number), "C": f"{number + 1}/2025\n05-01-2025"})
        row.offence_on = date(2025, 1 + number % 12, 1 + number % 28)
        rows.append(row)
    first = [[(a.name, a.person_key) for a in row.accused] for row in rows]
    personify(rows)
    again = [parse_row({**ROW, "A": str(n), "C": f"{n + 1}/2025\n05-01-2025"}) for n in range(120)]
    for row, source in zip(again, rows, strict=True):
        row.offence_on = source.offence_on
    personify(again)

    names = [accused.name for row in rows for accused in row.accused]
    assert all("Test" not in name for name in names)
    assert [[a.name for a in row.accused] for row in rows] == [
        [a.name for a in row.accused] for row in again
    ]
    keys = Counter(accused.person_key for row in rows for accused in row.accused)
    planted = [key for key, uses in keys.items() if key.startswith("g") and uses >= 3]
    assert planted
    assert first[0][0][1] is None
