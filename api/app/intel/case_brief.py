"""Case brief: an investigator's analysis of one case, worked out from the app's data.

For a case it reads who was accused and their past, which other cases share an accused,
a phone or a vehicle, what else happened near the place, how big the seizure was against
the station's usual, cases with the same method elsewhere, what is still to be done, and
which lines of inquiry the records suggest. Nothing here is sent to a model, and every
finding names the cases it rests on.

District limits apply as everywhere else: cases in districts the user cannot open are
counted, never shown.
"""

import re
import statistics
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cases.service import _facts, visible_case
from app.crimemap.service import kind_of
from app.intel.dossier import (
    _PLATE_STATES,
    _PRONOUNS,
    HABITUAL_CASES,
    _km,
    _number,
    _quantities,
    _states,
)
from app.models import (
    Appearance,
    Case,
    CaseDraft,
    District,
    Document,
    SectionSuggestion,
    Station,
    User,
)
from app.resolve.service import _allowed, _scope

NEAR_KM = 2.0
RECENT_DAYS = 90
SIMILAR_DAYS = 180
SIMILAR_SHOWN = 6
NEARBY_SHOWN = 6
OTHER_CASES_SHOWN = 6
WIDER_SHOWN = 10
# Prohibition and excise offences mostly carry less than ten years, so the charge sheet is
# due within 60 days of arrest. The app has no arrest date, so this counts from the offence.
CHARGESHEET_DAYS = 60
_FIR = re.compile(r"(?<![\w/])((?:[A-Za-z0-9-]+\s*/\s*)+[A-Za-z0-9-]+)(?![\w/])")


def case_brief(db: Session, user: User, case_id: uuid.UUID) -> dict:
    case = visible_case(db, user, case_id)
    scope = _scope(db, user)
    stations = {row.id: row.name_en for row in db.query(Station).all()}
    districts = {row.id: row.name_en for row in db.query(District).all()}
    documents = db.query(Document).filter(Document.case_id == case.id).all()
    facts: dict[str, str] = {}
    unreviewed = 0
    for document in documents:
        found = _facts(db, document)
        if found is None:
            unreviewed += 1
            continue
        for path, value in found.items():
            facts.setdefault(path, value)
    index = _Index(db, scope, stations, districts)
    accused = _accused(db, index, case, documents, facts)
    seizure = _seizure(db, index, case, facts)
    links = _links(index, case, accused)
    location = _location(index, case)
    similar = _similar(db, index, case, seizure["litres"])
    cross_border = _cross_border(case, accused, seizure, links, districts.get(case.district_id))
    todo = _todo(db, case, accused, facts, seizure, unreviewed, documents)
    inquiry = _inquiry(case, accused, links, location, seizure, similar, cross_border)
    priority = _priority(accused, links, location, seizure, cross_border)
    return {
        "case_id": str(case.id),
        "fir_number": case.fir_number,
        "title": case.title,
        "offence_on": case.offence_on.isoformat() if case.offence_on else None,
        "nature_of_crime": case.nature_of_crime,
        "kind": kind_of(case.nature_of_crime),
        "station": stations.get(case.station_id) if case.station_id else None,
        "district": districts.get(case.district_id, ""),
        "place": facts.get("place_of_offence"),
        "detected_by": case.detected_by,
        "status": case.status,
        "placed": case.latitude is not None and case.longitude is not None,
        "days_since": (date.today() - case.offence_on).days if case.offence_on else None,
        "sections": _rows(facts, "sections", ("act", "section")),
        "priority": priority,
        "accused": accused,
        "links": links,
        "location": location,
        "seizure": seizure,
        "similar": similar,
        "cross_border": cross_border,
        "todo": todo,
        "inquiry": inquiry,
        "map_people": [item["person_id"] for item in accused if item["person_id"]],
    }


class _Index:
    """Every visible active appearance and case, indexed for the questions a brief asks."""

    def __init__(self, db: Session, scope, stations: dict, districts: dict) -> None:
        self.stations = stations
        self.districts = districts
        self.hidden_documents: set[uuid.UUID] = set()
        rows = db.execute(
            text(
                """
                SELECT a.person_id, a.document_id, a.district_id, a.accused_path,
                       a.facts, d.case_id
                FROM appearances a JOIN documents d ON d.id = a.document_id
                WHERE a.status = 'active'
                """
            )
        ).all()
        self.by_person: dict[uuid.UUID, list] = defaultdict(list)
        self.by_case: dict[uuid.UUID, list] = defaultdict(list)
        self.phones: dict[str, set[uuid.UUID]] = defaultdict(set)
        self.vehicles: dict[str, set[uuid.UUID]] = defaultdict(set)
        self.hidden_by_person: Counter[uuid.UUID] = Counter()
        for row in rows:
            if not _allowed(scope, row.district_id):
                self.hidden_by_person[row.person_id] += 1
                continue
            self.by_person[row.person_id].append(row)
            if row.case_id:
                self.by_case[row.case_id].append(row)
                for phone in (row.facts or {}).get("phones") or []:
                    self.phones[str(phone)].add(row.case_id)
                for plate in (row.facts or {}).get("vehicles") or []:
                    self.vehicles[_plate(plate)].add(row.case_id)
        self.cases: dict[uuid.UUID, Case] = {
            case.id: case for case in db.query(Case).all() if _allowed(scope, case.district_id)
        }

    def case_line(self, case_id: uuid.UUID, **extra) -> dict:
        case = self.cases[case_id]
        return {
            "case_id": str(case.id),
            "fir_number": case.fir_number,
            "offence_on": case.offence_on.isoformat() if case.offence_on else None,
            "nature_of_crime": case.nature_of_crime,
            "kind": kind_of(case.nature_of_crime),
            "station": self.stations.get(case.station_id) if case.station_id else None,
            "district": self.districts.get(case.district_id, ""),
            **extra,
        }

    def name(self, person_id: uuid.UUID) -> str:
        for row in self.by_person.get(person_id, []):
            names = (row.facts or {}).get("names") or []
            if names:
                return str(names[0])
        return ""


def _accused(db, index: _Index, case: Case, documents, facts) -> list[dict]:
    found: dict[str, dict] = {}
    rows = (
        db.query(Appearance)
        .filter(
            Appearance.document_id.in_([document.id for document in documents]),
            Appearance.status == "active",
        )
        .all()
        if documents
        else []
    )
    for row in sorted(rows, key=lambda item: item.accused_path):
        key = str(row.person_id)
        person = row.facts or {}
        arrest = facts.get(f"{row.accused_path}.arrest_status")
        others = [
            other
            for other in index.by_person.get(row.person_id, [])
            if other.case_id and other.case_id != case.id and other.case_id in index.cases
        ]
        other_cases = sorted(
            {other.case_id for other in others},
            key=lambda case_id: index.cases[case_id].offence_on or date.min,
            reverse=True,
        )
        wanted_elsewhere = sum(
            1 for other in others if (_document_arrest(db, other) or "") == "to be arrested"
        )
        dated = [
            index.cases[case_id].offence_on
            for case_id in other_cases
            if index.cases[case_id].offence_on
        ]
        before = [day for day in dated if case.offence_on and day < case.offence_on]
        gap = (case.offence_on - max(before)).days if before and case.offence_on else None
        found.setdefault(
            key,
            {
                "person_id": key,
                "label": f"A{len(found) + 1}",
                "name": (person.get("names") or [""])[0],
                "father": person.get("father"),
                "age": person.get("age"),
                "occupation": person.get("occupation"),
                "address": person.get("address"),
                "home_states": _states(person.get("address") or ""),
                "phones": [str(phone) for phone in person.get("phones") or []],
                "arrest": arrest.casefold() if arrest else None,
                "case_count": 1 + len(other_cases),
                "hidden_cases": index.hidden_by_person.get(row.person_id, 0),
                "other_cases": [
                    index.case_line(case_id) for case_id in other_cases[:OTHER_CASES_SHOWN]
                ],
                "kinds": [
                    {"kind": kind, "count": count}
                    for kind, count in Counter(
                        kind_of(index.cases[case_id].nature_of_crime) for case_id in other_cases
                    ).most_common()
                ],
                "first_on": min(dated).isoformat() if dated else None,
                "days_since_last": gap,
                "wanted_elsewhere": wanted_elsewhere,
            },
        )
    return list(found.values())


def _document_arrest(db: Session, row) -> str | None:
    """Arrest status of one appearance, from the reviewed record of its document."""
    document = db.get(Document, row.document_id)
    if document is None:
        return None
    value = (_facts(db, document) or {}).get(f"{row.accused_path}.arrest_status")
    return value.casefold() if value else None


def _links(index: _Index, case: Case, accused: list[dict]) -> dict:
    mine = {uuid.UUID(item["person_id"]) for item in accused}
    reasons: dict[uuid.UUID, dict] = {}

    def link(case_id: uuid.UUID, reason: str, via: str) -> None:
        if case_id == case.id or case_id not in index.cases:
            return
        entry = reasons.setdefault(case_id, {"reasons": set(), "via": set()})
        entry["reasons"].add(reason)
        entry["via"].add(via)

    phones: list[dict] = []
    vehicles: list[dict] = []
    for item in accused:
        person_id = uuid.UUID(item["person_id"])
        for row in index.by_person.get(person_id, []):
            if row.case_id:
                link(row.case_id, "accused", item["name"])
        for phone in item["phones"]:
            # Only cases where someone else gave this number: the person's own other cases
            # are already linked through the accused.
            holders: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
            for case_id in index.phones.get(phone, set()) - {case.id}:
                for row in index.by_case.get(case_id, []):
                    numbers = [str(value) for value in (row.facts or {}).get("phones") or []]
                    if phone in numbers and row.person_id != person_id:
                        holders[row.person_id].add(case_id)
            if not holders:
                continue
            shared = set().union(*holders.values())
            for case_id in shared:
                link(case_id, "phone", phone)
            phones.append(
                {
                    "phone": phone,
                    "accused": item["name"],
                    "people": [
                        {"id": str(other), "name": index.name(other)}
                        for other in holders
                        if other not in mine
                    ],
                    "cases": [index.case_line(case_id) for case_id in sorted(shared, key=str)[:6]],
                }
            )
    plates = {
        _plate(plate)
        for row in index.by_case.get(case.id, [])
        for plate in (row.facts or {}).get("vehicles") or []
    }
    for plate in sorted(plates):
        shared = index.vehicles.get(plate, set()) - {case.id}
        if shared:
            for case_id in shared:
                link(case_id, "vehicle", plate)
            vehicles.append(
                {
                    "plate": plate,
                    "cases": [index.case_line(case_id) for case_id in sorted(shared, key=str)[:6]],
                }
            )
    linked = sorted(
        reasons.items(),
        key=lambda pair: index.cases[pair[0]].offence_on or date.min,
        reverse=True,
    )
    wider_cases: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    via_of: dict[uuid.UUID, set[str]] = defaultdict(set)
    for item in accused:
        person_id = uuid.UUID(item["person_id"])
        for row in index.by_person.get(person_id, []):
            if not row.case_id or row.case_id == case.id:
                continue
            for other in index.by_case.get(row.case_id, []):
                if other.person_id not in mine:
                    wider_cases[other.person_id].add(row.case_id)
                    via_of[other.person_id].add(item["name"])
    wider = Counter({person_id: len(cases) for person_id, cases in wider_cases.items()})
    stations_of = {
        person_id: Counter(
            index.stations.get(index.cases[row.case_id].station_id)
            for row in index.by_person.get(person_id, [])
            if row.case_id in index.cases and index.cases[row.case_id].station_id
        )
        for person_id in wider
    }
    return {
        "cases": [
            index.case_line(case_id, reasons=sorted(entry["reasons"]), via=sorted(entry["via"]))
            for case_id, entry in linked[:12]
        ],
        "case_total": len(linked),
        "phones": phones,
        "vehicles": vehicles,
        "wider": [
            {
                "id": str(person_id),
                "name": index.name(person_id),
                "via": sorted(via_of[person_id]),
                "shared_cases": count,
                "case_count": len({row.case_id for row in index.by_person.get(person_id, [])}),
                "stations": [name for name, _ in stations_of[person_id].most_common(3) if name],
            }
            for person_id, count in wider.most_common(WIDER_SHOWN)
        ],
        "wider_total": len(wider),
    }


def _location(index: _Index, case: Case) -> dict:
    station_recent = 0
    if case.offence_on and case.station_id:
        start = case.offence_on - timedelta(days=365)
        station_recent = sum(
            1
            for other in index.cases.values()
            if other.station_id == case.station_id
            and other.offence_on
            and start <= other.offence_on <= case.offence_on
            and other.id != case.id
        )
    if case.latitude is None or case.longitude is None:
        return {"placed": False, "station_last_year": station_recent}
    here = (case.latitude, case.longitude)
    near = []
    for other in index.cases.values():
        if other.id == case.id or other.latitude is None or other.longitude is None:
            continue
        distance = _km(here, (other.latitude, other.longitude))
        if distance <= NEAR_KM:
            near.append((distance, other))
    recent = previous = 0
    if case.offence_on:
        for _, other in near:
            if not other.offence_on:
                continue
            days = (case.offence_on - other.offence_on).days
            if 0 <= days <= RECENT_DAYS:
                recent += 1
            elif RECENT_DAYS < days <= 2 * RECENT_DAYS:
                previous += 1
    kinds = Counter(kind_of(other.nature_of_crime) for _, other in near)
    repeaters: Counter[uuid.UUID] = Counter()
    for _, other in near:
        for row in index.by_case.get(other.id, []):
            repeaters[row.person_id] += 1
    near.sort(key=lambda pair: pair[1].offence_on or date.min, reverse=True)
    makers = [other.fir_number for _, other in near if kind_of(other.nature_of_crime) == "jaggery"]
    return {
        "placed": True,
        "radius_km": NEAR_KM,
        "near_total": len(near),
        "near_recent": recent,
        "near_previous": previous,
        "trend": (
            "growing"
            if recent > previous and recent >= 2
            else "falling"
            if previous > recent
            else "steady"
        ),
        "kinds": [{"kind": kind, "count": count} for kind, count in kinds.most_common()],
        "near": [
            index.case_line(other.id, distance_km=round(distance, 2))
            for distance, other in near[:NEARBY_SHOWN]
        ],
        "repeat_people": [
            {"id": str(person_id), "name": index.name(person_id), "count": count}
            for person_id, count in repeaters.most_common(5)
            if count >= 2
        ],
        "maker_cases": makers[:4],
        "station_last_year": station_recent,
    }


def _seizure(db: Session, index: _Index, case: Case, facts: dict[str, str]) -> dict:
    litres, kg = _quantities(facts)
    items = _rows(facts, "seizures", ("item", "quantity", "unit"))
    station_litres: list[float] = []
    if case.station_id:
        ids = [other.id for other in index.cases.values() if other.station_id == case.station_id]
        station_litres = [value for value in _litres_by_case(db, ids).values() if value > 0]
    rank = None
    if litres and station_litres:
        rank = round(
            100 * sum(1 for value in station_litres if value < litres) / len(station_litres)
        )
    plates = sorted(
        {
            _plate(plate)
            for row in index.by_case.get(case.id, [])
            for plate in (row.facts or {}).get("vehicles") or []
        }
    )
    return {
        "items": items,
        "litres": round(litres, 1),
        "kg": round(kg, 1),
        "station_median": round(statistics.median(station_litres), 1) if station_litres else None,
        "station_largest": round(max(station_litres), 1) if station_litres else None,
        "station_cases": len(station_litres),
        "larger_than_pct": rank,
        "non_duty_paid": "non-duty" in (case.nature_of_crime or "").casefold(),
        "vehicles": [
            {"plate": plate, "state": _PLATE_STATES.get(plate.replace(" ", "")[:2])}
            for plate in plates
        ],
    }


def _similar(db: Session, index: _Index, case: Case, litres: float) -> list[dict]:
    if not case.offence_on:
        return []
    kind = kind_of(case.nature_of_crime)
    window = timedelta(days=SIMILAR_DAYS)
    candidates = [
        other
        for other in index.cases.values()
        if other.id != case.id
        and other.station_id != case.station_id
        and other.offence_on
        and abs(other.offence_on - case.offence_on) <= window
        and kind_of(other.nature_of_crime) == kind
    ]
    amounts = _litres_by_case(db, [other.id for other in candidates]) if litres else {}
    scored = []
    for other in candidates:
        amount = amounts.get(other.id, 0.0)
        if litres:
            if not amount or abs(amount - litres) > max(litres * 0.3, 1):
                continue
        distance = (
            _km((case.latitude, case.longitude), (other.latitude, other.longitude))
            if None not in (case.latitude, case.longitude, other.latitude, other.longitude)
            else None
        )
        scored.append((distance if distance is not None else 10_000, other, amount, distance))
    scored.sort(key=lambda item: item[0])
    return [
        index.case_line(
            other.id,
            litres=round(amount, 1) or None,
            distance_km=round(distance, 1) if distance is not None else None,
        )
        for _, other, amount, distance in scored[:SIMILAR_SHOWN]
    ]


def _cross_border(
    case: Case, accused: list[dict], seizure: dict, links: dict, home: str | None
) -> dict:
    signals = []
    for item in accused:
        for state in item["home_states"]:
            signals.append({"type": "home_state", "state": state, "who": item["name"]})
    if seizure["non_duty_paid"]:
        signals.append({"type": "non_duty_paid", "fir_number": case.fir_number})
    for vehicle in seizure["vehicles"]:
        if vehicle["state"]:
            signals.append(
                {"type": "vehicle_state", "state": vehicle["state"], "plate": vehicle["plate"]}
            )
    away = sorted({item["district"] for item in links["cases"] if item["district"]} - {home})
    if away:
        signals.append({"type": "linked_districts", "districts": away})
    states = sorted({signal["state"] for signal in signals if "state" in signal})
    return {"states": states, "interstate": bool(states), "signals": signals}


def _todo(db, case: Case, accused, facts, seizure, unreviewed: int, documents) -> list[dict]:
    todo = []
    pending = [item["name"] for item in accused if item["arrest"] == "to be arrested"]
    if pending:
        todo.append({"code": "arrest_pending", "names": pending})
    if unreviewed:
        todo.append({"code": "review_documents", "count": unreviewed})
    if not documents:
        todo.append({"code": "no_documents"})
    missing = [
        name
        for name, present in (
            ("offence_date", case.offence_on),
            ("nature", case.nature_of_crime),
            ("location", case.latitude is not None),
            ("seizure_quantity", seizure["litres"] or seizure["kg"] or not seizure["items"]),
            ("sections", any(path.startswith("sections.") for path in facts)),
        )
        if not present
    ]
    if missing:
        todo.append({"code": "missing", "fields": missing})
    arrested = any(item["arrest"] == "arrested" for item in accused)
    if case.offence_on and arrested and case.status in {"open", "under_investigation"}:
        due = case.offence_on + timedelta(days=CHARGESHEET_DAYS)
        todo.append(
            {
                "code": "chargesheet_due",
                "due": due.isoformat(),
                "days_left": (due - date.today()).days,
            }
        )
    if seizure["items"] and seizure["litres"]:
        todo.append({"code": "sample_analysis"})
    if not db.query(SectionSuggestion.id).filter(SectionSuggestion.case_id == case.id).first():
        todo.append({"code": "suggest_sections"})
    if case.status in {"open", "under_investigation"} and not (
        db.query(CaseDraft.id)
        .filter(CaseDraft.case_id == case.id, CaseDraft.kind == "chargesheet")
        .first()
    ):
        todo.append({"code": "draft_chargesheet"})
    return todo


def _inquiry(case, accused, links, location, seizure, similar, cross_border) -> list[dict]:
    lines = []
    for item in accused:
        if item["arrest"] == "to be arrested":
            partners = [
                person["name"] for person in links["wider"] if item["name"] in person["via"]
            ][:3]
            lines.append({"code": "trace", "name": item["name"], "partners": partners})
    for item in accused:
        if item["case_count"] >= HABITUAL_CASES:
            lines.append({"code": "habitual", "name": item["name"], "count": item["case_count"]})
        elif item["case_count"] == 2:
            lines.append({"code": "repeat", "name": item["name"]})
        if item["days_since_last"] is not None and item["days_since_last"] <= 90:
            lines.append({"code": "bail", "name": item["name"], "days": item["days_since_last"]})
    for phone in links["phones"]:
        lines.append(
            {
                "code": "phone",
                "name": phone["accused"],
                "phone": phone["phone"],
                "cases": [entry["fir_number"] for entry in phone["cases"]],
                "people": [person["name"] for person in phone["people"]],
            }
        )
    for vehicle in links["vehicles"]:
        lines.append(
            {
                "code": "vehicle",
                "plate": vehicle["plate"],
                "cases": [entry["fir_number"] for entry in vehicle["cases"]],
            }
        )
    for vehicle in seizure["vehicles"]:
        if not any(entry["plate"] == vehicle["plate"] for entry in links["vehicles"]):
            lines.append({"code": "vehicle_owner", "plate": vehicle["plate"]})
    kind = kind_of(case.nature_of_crime)
    if kind in {"id_liquor", "duty_paid", "toddy"} and seizure["litres"]:
        lines.append({"code": "source", "makers": location.get("maker_cases", [])})
    if location.get("trend") == "growing":
        lines.append({"code": "hotspot", "count": location["near_recent"]})
    if similar:
        lines.append(
            {
                "code": "similar",
                "cases": [f"{entry['fir_number']} ({entry['station']})" for entry in similar[:3]],
            }
        )
    if cross_border["interstate"]:
        lines.append({"code": "interstate", "states": cross_border["states"]})
    other_districts = sorted({entry["district"] for entry in links["cases"]} - {""})
    if len(other_districts) > 1:
        lines.append({"code": "districts", "districts": other_districts})
    return lines


def _priority(accused, links, location, seizure, cross_border) -> dict:
    reasons = []
    score = 0
    if any(item["case_count"] >= HABITUAL_CASES for item in accused):
        reasons.append("habitual_accused")
        score += 2
    elif any(item["case_count"] >= 2 for item in accused):
        reasons.append("repeat_accused")
        score += 1
    if any(item["arrest"] == "to be arrested" for item in accused):
        reasons.append("accused_at_large")
        score += 1
    if links["phones"] or links["vehicles"]:
        reasons.append("hidden_links")
        score += 1
    if location.get("trend") == "growing":
        reasons.append("growing_hotspot")
        score += 1
    if (seizure["larger_than_pct"] or 0) >= 90:
        reasons.append("large_seizure")
        score += 1
    if cross_border["interstate"]:
        reasons.append("interstate")
        score += 1
    level = "high" if score >= 4 else "medium" if score >= 2 else "low"
    return {"level": level, "reasons": reasons}


def _litres_by_case(db: Session, case_ids: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    """Litres seized per case, read from the latest extraction of each case's documents.

    Used to compare a case with many others at once; reviewer corrections are not applied
    here, which only matters for comparisons, never for the case being briefed.
    """
    if not case_ids:
        return {}
    rows = db.execute(
        text(
            """
            SELECT DISTINCT ON (s.document_id) d.case_id, s.raw_output
            FROM document_steps s JOIN documents d ON d.id = s.document_id
            WHERE d.case_id = ANY(:ids) AND s.step = 'extract' AND s.status = 'done'
            ORDER BY s.document_id, s.attempt_number DESC
            """
        ),
        {"ids": list(case_ids)},
    ).all()
    found: dict[uuid.UUID, float] = defaultdict(float)
    for case_id, raw in rows:
        fields = {
            str(field.get("path")): str(field.get("value") or "")
            for field in (raw or {}).get("fields") or []
        }
        found[case_id] += _quantities(fields)[0]
    return found


def _rows(facts: dict[str, str], group: str, leaves: tuple[str, ...]) -> list[dict]:
    grouped: dict[int, dict] = {}
    for path, value in facts.items():
        match = re.fullmatch(rf"{group}\.(\d+)\.(\w+)", path)
        if match and match.group(2) in leaves:
            grouped.setdefault(int(match.group(1)), {})[match.group(2)] = value
    rows = [grouped[key] for key in sorted(grouped)]
    for row in rows:
        if "quantity" in row:
            row["quantity"] = _number(row["quantity"]) or row["quantity"]
    return rows


def _plate(value) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", str(value).upper())
    match = re.fullmatch(r"([A-Z]{2})(\d{1,2})([A-Z]{0,3})(\d{3,4})", cleaned)
    if not match:
        return str(value).upper().strip()
    return " ".join(part for part in match.groups() if part)


# ---- Reading a question --------------------------------------------------------------

_CASE_TOPIC_WORDS = (
    (
        "cross_border",
        r"cross[- ]?border|inter[- ]?state|other states?|another state|outside (?:the )?state|"
        r"border|odisha|telangana|yanam|source state",
    ),
    (
        "todo",
        r"pending|to ?do|missing|deadline|charge ?sheet|checklist|gaps?|incomplete|"
        r"what is left|still to be done",
    ),
    (
        "inquiry",
        r"inquir\w*|enquir\w*|lines? of|next steps?|what should|leads?|recommend\w*|"
        r"interrogat\w*|questions? to ask|what to do",
    ),
    ("seizure", r"seiz\w*|quantity|litres?|liters?|how (?:big|much)|volume|contraband|stock"),
    ("similar", r"similar|same (?:method|pattern|type|way)|modus|pattern|elsewhere"),
    ("accused", r"accused|suspects?|offenders?|who (?:are|were|is|was)|persons?|their past"),
    (
        "links",
        r"links?|linked|connected|connections?|network|gang|other cases|previous cases|"
        r"history|phones?|vehicles?|seen before",
    ),
    ("location", r"where|locations?|place|area|nearby|near|around|hotspots?|map|village"),
    (
        "summary",
        r"analy[sz]\w*|brief|summary|everything|detective|overview|risk|priority|investigat\w*",
    ),
)
CASE_TOPICS = (
    "summary",
    "accused",
    "links",
    "location",
    "seizure",
    "similar",
    "cross_border",
    "todo",
    "inquiry",
)
_CASE_TOPIC = [(topic, re.compile(rf"\b(?:{words})\b", re.I)) for topic, words in _CASE_TOPIC_WORDS]
_CASE_WORDS = re.compile(
    r"\b(case|cases|fir|crime|number|no|this|that|it|still|happen\w*|left|done|big|size|"
    r"there|here|one)\b",
    re.I,
)


def case_topic_of(question: str) -> str | None:
    for topic, pattern in _CASE_TOPIC:
        if pattern.search(question):
            return topic
    return None


def without_case_topic(question: str) -> str:
    rest = question
    for _, pattern in _CASE_TOPIC:
        rest = pattern.sub(" ", rest)
    rest = _CASE_WORDS.sub(" ", _PRONOUNS.sub(" ", rest))
    return " ".join(rest.replace("?", " ").replace(".", " ").split())


def find_cases(db: Session, user: User, question: str) -> tuple[str, list[dict]] | None:
    """Cases whose FIR number appears in the question, narrowed by a station name if given."""
    match = next(
        (found for found in _FIR.finditer(question) if re.search(r"\d", found.group(1))), None
    )
    if not match:
        return None
    number = re.sub(r"\s*/\s*", "/", match.group(1)).strip()
    scope = _scope(db, user)
    rows = [
        case
        for case in db.query(Case).filter(Case.fir_number.ilike(number)).all()
        if _allowed(scope, case.district_id)
    ]
    stations = {row.id: row.name_en for row in db.query(Station).all()}
    districts = {row.id: row.name_en for row in db.query(District).all()}
    lowered = question.casefold()
    narrowed = [
        case
        for case in rows
        if case.station_id and stations.get(case.station_id, "\0").casefold() in lowered
    ]
    chosen = narrowed or rows
    return number, [
        {
            "case_id": str(case.id),
            "fir_number": case.fir_number,
            "offence_on": case.offence_on.isoformat() if case.offence_on else None,
            "nature_of_crime": case.nature_of_crime,
            "station": stations.get(case.station_id) if case.station_id else None,
            "district": districts.get(case.district_id, ""),
            "status": case.status,
        }
        for case in sorted(chosen, key=lambda item: item.offence_on or date.min, reverse=True)
    ][:10]
