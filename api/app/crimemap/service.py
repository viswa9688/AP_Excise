"""Case locations for the crime map, within the districts the user may open."""

import uuid
from collections import Counter, defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.models import Appearance, Case, District, Document, Station, User
from app.resolve.insights import canonical_name
from app.resolve.service import _allowed, _scope

HOTSPOTS = 12

# The register's natures of crime, folded into a few kinds that the map colours.
KINDS = (
    ("jaggery", ("jaggery", "fj wash", "wash")),
    ("toddy", ("toddy",)),
    ("id_liquor", ("illicitly distilled", "id liquor")),
    ("public", ("public consumption", "permitting consumption")),
    ("duty_paid", ("duty paid", "non-duty paid", "beer", "mrp", "a4 shops")),
)


def kind_of(nature: str | None) -> str:
    lowered = (nature or "").casefold()
    for kind, words in KINDS:
        if any(word in lowered for word in words):
            return kind
    return "other"


def crime_map(
    db: Session,
    user: User,
    *,
    kind: str | None = None,
    year: int | None = None,
    repeat_only: bool = False,
    person_id: uuid.UUID | None = None,
    group: list[uuid.UUID] | None = None,
) -> dict:
    scope = _scope(db, user)
    stations = {row.id: row.name_en for row in db.query(Station).all()}
    districts = {row.id: row.name_en for row in db.query(District).all()}
    cases = [case for case in db.query(Case).all() if _allowed(scope, case.district_id)]
    case_of_document = dict(
        db.query(Document.id, Document.case_id).filter(Document.case_id.isnot(None)).all()
    )
    rows = db.query(Appearance).filter(Appearance.status == "active").all()
    by_person: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    by_case: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    for row in rows:
        if not _allowed(scope, row.district_id):
            continue
        by_person[row.person_id].append(row)
        case_id = case_of_document.get(row.document_id)
        if case_id:
            by_case[case_id].append(row)
    names = {person: canonical_name(items) for person, items in by_person.items()}
    years = sorted({case.offence_on.year for case in cases if case.offence_on}, reverse=True)
    wanted: set[uuid.UUID] | None = None
    if person_id is not None:
        wanted = {case_of_document.get(row.document_id) for row in by_person.get(person_id, [])}
    elif group:
        wanted = {
            case_of_document.get(row.document_id)
            for member in group
            for row in by_person.get(member, [])
        }
    points = []
    unplaced = 0
    kinds: Counter[str] = Counter()
    for case in cases:
        if wanted is not None and case.id not in wanted:
            continue
        accused = []
        repeat = False
        for row in by_case.get(case.id, []):
            count = len(by_person[row.person_id])
            repeat = repeat or count > 1
            accused.append([str(row.person_id), names[row.person_id], count])
        case_kind = kind_of(case.nature_of_crime)
        if wanted is None:
            if kind and case_kind != kind:
                continue
            if year and (case.offence_on is None or case.offence_on.year != year):
                continue
            if repeat_only and not repeat:
                continue
        if case.latitude is None or case.longitude is None:
            unplaced += 1
            continue
        kinds[case_kind] += 1
        points.append(
            {
                "id": str(case.id),
                "fir_number": case.fir_number,
                "lat": case.latitude,
                "lng": case.longitude,
                "kind": case_kind,
                "nature": case.nature_of_crime,
                "offence_on": case.offence_on.isoformat() if case.offence_on else None,
                "status": case.status,
                "station": stations.get(case.station_id) if case.station_id else None,
                "district": districts.get(case.district_id),
                "repeat": repeat,
                "accused": accused,
            }
        )
    points.sort(key=lambda item: item["offence_on"] or "")
    return {
        "points": points,
        "hotspots": _hotspots(points),
        "kinds": dict(kinds),
        "years": years,
        "unplaced": unplaced,
        "person": _person(person_id, names, points) if person_id else None,
        "group": _group(group, names, points) if group and person_id is None else None,
    }


def _hotspots(points: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for point in points:
        if point["station"]:
            grouped[point["station"]].append(point)
    found = []
    for station, items in grouped.items():
        lat = sorted(item["lat"] for item in items)[len(items) // 2]
        lng = sorted(item["lng"] for item in items)[len(items) // 2]
        kinds = Counter(item["kind"] for item in items)
        found.append(
            {
                "station": station,
                "district": items[0]["district"],
                "cases": len(items),
                "repeat_cases": sum(1 for item in items if item["repeat"]),
                "lat": lat,
                "lng": lng,
                "top_kind": kinds.most_common(1)[0][0],
                "last_offence": max((item["offence_on"] or "" for item in items), default=None),
            }
        )
    found.sort(key=lambda item: (-item["cases"], item["station"]))
    return found[:HOTSPOTS]


def _group(group: list[uuid.UUID], names: dict, points: list[dict]) -> dict:
    """A person and their associates: who is shown and where they were caught."""
    stations = Counter(point["station"] or point["district"] for point in points)
    return {
        "names": [names[member] for member in group if member in names],
        "lead": names.get(group[0]),
        "stations": [name for name, _ in stations.most_common(6)],
        "districts": sorted({point["district"] for point in points if point["district"]}),
    }


def _person(person_id: uuid.UUID, names: dict, points: list[dict]) -> dict | None:
    if person_id not in names:
        return None
    dated = [point for point in points if point["offence_on"]]
    first = date.fromisoformat(dated[0]["offence_on"]) if dated else None
    last = date.fromisoformat(dated[-1]["offence_on"]) if dated else None
    return {
        "id": str(person_id),
        "name": names[person_id],
        "stations": list(dict.fromkeys(point["station"] for point in points if point["station"])),
        "first_offence": first.isoformat() if first else None,
        "last_offence": last.isoformat() if last else None,
    }
