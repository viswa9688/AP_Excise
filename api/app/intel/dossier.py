"""Person dossier: an investigator's analysis of one person, worked out from the app's data.

It reads the same records as the People, Graph and Crime map pages: the person's cases,
who they were caught with, who shares their phone or vehicle, where each of those people
operates, and what is still open. Nothing here is sent to a model, and every finding names
the cases or identifiers it rests on so an officer can check it.

District limits apply as on the People page: cases in districts the user cannot open are
counted, never shown.
"""

import math
import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app.cases.service import _facts
from app.crimemap.service import kind_of
from app.errors import APIError
from app.models import Appearance, Case, District, Document, Station, User
from app.resolve.insights import canonical_name, person_connections
from app.resolve.service import _allowed, _scope

ASSOCIATES_SHOWN = 12
QUICK_RETURN_DAYS = 90
HABITUAL_CASES = 3
TOPICS = (
    "summary",
    "network",
    "geography",
    "cross_border",
    "role",
    "timeline",
    "wanted",
    "actions",
)

# Where an address or a number plate says someone is from outside Andhra Pradesh.
_STATES = (
    ("Odisha", re.compile(r"\b(odisha|orissa|koraput|malkangiri|ganjam|rayagada)\b", re.I)),
    ("Telangana", re.compile(r"\b(telangana|hyderabad|secunderabad|khammam|bhadradri)\b", re.I)),
    ("Puducherry (Yanam)", re.compile(r"\b(yanam|puducherry|pondicherry)\b", re.I)),
    ("Karnataka", re.compile(r"\b(karnataka|bengaluru|bangalore)\b", re.I)),
    ("Tamil Nadu", re.compile(r"\b(tamil\s*nadu|chennai)\b", re.I)),
    ("Chhattisgarh", re.compile(r"\b(chhattisgarh|sukma|bastar)\b", re.I)),
)
_PLATE_STATES = {
    "TS": "Telangana",
    "TG": "Telangana",
    "OD": "Odisha",
    "OR": "Odisha",
    "KA": "Karnataka",
    "TN": "Tamil Nadu",
    "PY": "Puducherry (Yanam)",
    "CG": "Chhattisgarh",
}
_DISTRICT = re.compile(r"([A-Za-z][A-Za-z .]+?)\s+District", re.I)

# Kinds of offence, read as what part of the trade a person plays.
_MAKER = {"jaggery"}
_SELLER = {"id_liquor", "duty_paid", "toddy"}
_CONSUMER = {"public"}
_DRIVER = re.compile(r"\b(driver|lorry|auto|transport)\b", re.I)


@dataclass
class CaseLine:
    appearance_id: str
    person_id: uuid.UUID
    document_id: uuid.UUID
    case_id: str | None
    fir_number: str | None
    offence_on: date | None
    nature: str | None
    kind: str
    station: str | None
    district: str
    latitude: float | None
    longitude: float | None
    detected_by: str | None
    status: str | None
    arrest: str | None
    litres: float
    kg: float
    vehicles: list[str] = field(default_factory=list)

    def public(self) -> dict:
        return {
            "case_id": self.case_id,
            "document_id": str(self.document_id),
            "fir_number": self.fir_number,
            "offence_on": self.offence_on.isoformat() if self.offence_on else None,
            "nature_of_crime": self.nature,
            "kind": self.kind,
            "station": self.station,
            "district": self.district,
            "detected_by": self.detected_by,
            "status": self.status,
            "arrest": self.arrest,
            "litres": round(self.litres, 1) or None,
            "kg": round(self.kg, 1) or None,
            "vehicles": self.vehicles,
            "placed": self.latitude is not None and self.longitude is not None,
        }


class _Loader:
    """Case lines for appearances, reading each document once."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.stations = {row.id: row.name_en for row in db.query(Station).all()}
        self.districts = {row.id: row.name_en for row in db.query(District).all()}
        self._facts: dict[uuid.UUID, dict[str, str]] = {}
        self._documents: dict[uuid.UUID, Document] = {}
        self._cases: dict[uuid.UUID, Case] = {}

    def lines(self, rows: list[Appearance]) -> list[CaseLine]:
        self._prefetch({row.document_id for row in rows})
        found = [self._line(row) for row in rows]
        found.sort(key=lambda item: (item.offence_on or date.min, item.fir_number or ""))
        return found

    def _prefetch(self, document_ids: set[uuid.UUID]) -> None:
        missing = document_ids - set(self._documents)
        if not missing:
            return
        for document in self.db.query(Document).filter(Document.id.in_(missing)).all():
            self._documents[document.id] = document
        case_ids = {
            document.case_id
            for document in self._documents.values()
            if document.case_id and document.case_id not in self._cases
        }
        if case_ids:
            for case in self.db.query(Case).filter(Case.id.in_(case_ids)).all():
                self._cases[case.id] = case

    def _facts_for(self, document: Document | None) -> dict[str, str]:
        if document is None:
            return {}
        if document.id not in self._facts:
            self._facts[document.id] = _facts(self.db, document) or {}
        return self._facts[document.id]

    def _line(self, row: Appearance) -> CaseLine:
        document = self._documents.get(row.document_id)
        case = self._cases.get(document.case_id) if document and document.case_id else None
        facts = self._facts_for(document)
        litres, kg = _quantities(facts)
        arrest = facts.get(f"{row.accused_path}.arrest_status")
        return CaseLine(
            appearance_id=str(row.id),
            person_id=row.person_id,
            document_id=row.document_id,
            case_id=str(case.id) if case else None,
            fir_number=case.fir_number if case else facts.get("fir_number"),
            offence_on=case.offence_on if case else None,
            nature=case.nature_of_crime if case else None,
            kind=kind_of(case.nature_of_crime if case else None),
            station=self.stations.get(case.station_id) if case and case.station_id else None,
            district=self.districts.get(row.district_id, ""),
            latitude=case.latitude if case else None,
            longitude=case.longitude if case else None,
            detected_by=case.detected_by if case else None,
            status=case.status if case else None,
            arrest=arrest.casefold() if arrest else None,
            litres=litres,
            kg=kg,
            vehicles=[str(value) for value in (row.facts or {}).get("vehicles") or []],
        )


def person_dossier(db: Session, user: User, person_id: uuid.UUID) -> dict:
    scope = _scope(db, user)
    all_rows = (
        db.query(Appearance)
        .filter(Appearance.person_id == person_id, Appearance.status == "active")
        .all()
    )
    rows = [row for row in all_rows if _allowed(scope, row.district_id)]
    if not rows:
        raise APIError(404, "not_found", "That person was not found.")
    loader = _Loader(db)
    lines = loader.lines(rows)
    connections = person_connections(db, user, person_id)
    focus_docs = {line.document_id for line in lines}
    associates = _associates(
        db, scope, loader, connections["connections"][:ASSOCIATES_SHOWN], focus_docs
    )
    crews = _crews(associates)
    for item in associates:
        item.pop("_docs", None)
    identity = _identity(rows, connections)
    timeline = _timeline(lines)
    wanted = _wanted(lines, associates)
    roles = _roles(lines, rows, associates, crews)
    geography = _geography(lines, identity, associates)
    cross_border = _cross_border(lines, identity, associates, geography)
    network = {
        "associates": associates,
        "total": len(connections["connections"]),
        "network_size": connections["network_size"],
        "crews": crews,
        "shared_phones": sorted(
            {phone for item in connections["connections"] for phone in item["shared_phones"]}
        ),
        "shared_vehicles": sorted(
            {plate for item in connections["connections"] for plate in item["shared_vehicles"]}
        ),
    }
    actions = _actions(lines, identity, timeline, wanted, roles, geography, cross_border, network)
    risk = _risk(lines, timeline, wanted, network, cross_border)
    return {
        "person_id": str(person_id),
        "name": identity["name"],
        "identity": identity,
        "risk": risk,
        "cases": [line.public() for line in reversed(lines)],
        "hidden_case_count": len(all_rows) - len(rows),
        "timeline": timeline,
        "wanted": wanted,
        "roles": roles,
        "network": network,
        "geography": geography,
        "cross_border": cross_border,
        "actions": actions,
        "map_people": [str(person_id), *[item["id"] for item in associates]],
    }


def _identity(rows: list[Appearance], connections: dict) -> dict:
    names: list[str] = []
    fathers: list[str] = []
    addresses: list[str] = []
    phones: list[str] = []
    occupations: list[str] = []
    ages: list[int] = []
    for row in sorted(rows, key=lambda item: item.offence_year or 0, reverse=True):
        facts = row.facts or {}
        for name in [*(facts.get("names") or []), *(facts.get("aliases") or [])]:
            _add(names, name)
        _add(fathers, facts.get("father"))
        _add(addresses, facts.get("address"))
        _add(occupations, facts.get("occupation"))
        for phone in facts.get("phones") or []:
            _add(phones, phone)
        if isinstance(facts.get("age"), int):
            ages.append(facts["age"])
    return {
        "name": canonical_name(rows),
        "names": names,
        "fathers": fathers[:3],
        "addresses": addresses[:4],
        "home_states": _states(" ".join(addresses)),
        "home_districts": _home_districts(addresses),
        "phones": phones,
        "occupations": occupations[:3],
        "age": max(ages) if ages else None,
        "possible_matches": len(connections.get("possible_matches") or []),
    }


def _associates(
    db: Session, scope, loader: _Loader, connections: list[dict], focus_docs: set[uuid.UUID]
) -> list[dict]:
    if not connections:
        return []
    ids = [uuid.UUID(item["id"]) for item in connections]
    by_person: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    for row in (
        db.query(Appearance)
        .filter(Appearance.person_id.in_(ids), Appearance.status == "active")
        .all()
    ):
        if _allowed(scope, row.district_id):
            by_person[row.person_id].append(row)
    found = []
    for item in connections:
        person_id = uuid.UUID(item["id"])
        rows = by_person.get(person_id, [])
        lines = loader.lines(rows)
        stations = Counter(line.station or line.district for line in lines)
        kinds = Counter(line.kind for line in lines)
        addresses = [row.facts.get("address") for row in rows if row.facts.get("address")]
        dated = [line.offence_on for line in lines if line.offence_on]
        found.append(
            {
                "id": item["id"],
                "name": item["name"],
                "address": item["address"],
                "home_states": _states(" ".join(addresses)),
                "case_count": len(lines),
                "shared_cases": item["shared_cases"],
                "own_cases": len(lines) - item["shared_cases"],
                "shared_phones": item["shared_phones"],
                "shared_vehicles": item["shared_vehicles"],
                "links": [
                    kind
                    for kind, present in (
                        ("case", item["shared_cases"]),
                        ("phone", item["shared_phones"]),
                        ("vehicle", item["shared_vehicles"]),
                    )
                    if present
                ],
                "stations": [
                    {"name": name, "count": count} for name, count in stations.most_common(4)
                ],
                "districts": sorted({line.district for line in lines if line.district}),
                "kinds": [{"kind": kind, "count": count} for kind, count in kinds.most_common()],
                "litres": round(sum(line.litres for line in lines), 1),
                "last_on": max(dated).isoformat() if dated else None,
                "wanted": sum(1 for line in lines if line.arrest == "to be arrested"),
                "_docs": {line.document_id for line in lines} & focus_docs,
            }
        )
    return found


def _timeline(lines: list[CaseLine]) -> dict:
    dated = [line for line in lines if line.offence_on]
    gaps = [
        {
            "days": (later.offence_on - earlier.offence_on).days,
            "from": earlier.fir_number,
            "to": later.fir_number,
        }
        for earlier, later in zip(dated, dated[1:], strict=False)
    ]
    quickest = min(gaps, key=lambda item: item["days"]) if gaps else None
    by_year = Counter(line.offence_on.year for line in dated)
    measured = [line.litres for line in dated if line.litres]
    trend = None
    if len(measured) >= 3:
        half = len(measured) // 2
        early = sum(measured[:half]) / half
        late = sum(measured[-half:]) / half
        if late >= early * 1.5:
            trend = "rising"
        elif late <= early / 1.5:
            trend = "falling"
        else:
            trend = "steady"
    return {
        "case_count": len(lines),
        "first_on": dated[0].offence_on.isoformat() if dated else None,
        "last_on": dated[-1].offence_on.isoformat() if dated else None,
        "span_days": (dated[-1].offence_on - dated[0].offence_on).days if len(dated) > 1 else 0,
        "average_gap_days": round(sum(gap["days"] for gap in gaps) / len(gaps)) if gaps else None,
        "quickest_return": quickest,
        "quick_returns": sum(1 for gap in gaps if gap["days"] <= QUICK_RETURN_DAYS),
        "by_year": [{"year": year, "count": count} for year, count in sorted(by_year.items())],
        "total_litres": round(sum(line.litres for line in lines), 1),
        "largest_litres": round(max((line.litres for line in lines), default=0), 1) or None,
        "volume_trend": trend,
    }


def _wanted(lines: list[CaseLine], associates: list[dict]) -> dict:
    open_cases = [line.public() for line in lines if line.arrest == "to be arrested"]
    return {
        "cases": open_cases,
        "arrested": sum(1 for line in lines if line.arrest == "arrested"),
        "associates": [
            {"id": item["id"], "name": item["name"], "cases": item["wanted"]}
            for item in associates
            if item["wanted"]
        ],
    }


def _roles(
    lines: list[CaseLine], rows: list[Appearance], associates: list[dict], crews: int
) -> list[dict]:
    kinds = Counter(line.kind for line in lines)
    roles = []
    made = sum(kinds[kind] for kind in _MAKER)
    if made:
        roles.append({"role": "maker", "cases": made})
    sold = sum(kinds[kind] for kind in _SELLER)
    if sold:
        roles.append({"role": "seller", "cases": sold})
    with_vehicle = sum(1 for line in lines if line.vehicles)
    drives = any(_DRIVER.search((row.facts or {}).get("occupation") or "") for row in rows)
    if with_vehicle or drives:
        roles.append({"role": "transporter", "cases": with_vehicle, "occupation": drives})
    drank = sum(kinds[kind] for kind in _CONSUMER)
    if drank:
        roles.append({"role": "consumer", "cases": drank})
    if crews >= 2:
        roles.append({"role": "supplier", "groups": crews})
    if len(associates) >= 3 and sum(1 for item in associates if "case" in item["links"]) >= 3:
        roles.append({"role": "gang_core", "associates": len(associates)})
    roles.sort(key=lambda item: item.get("cases", 0), reverse=True)
    return roles


def _crews(associates: list[dict]) -> int:
    """How many separate crews the person was caught with.

    Two associates are one crew when they were in the same case with the person. A person
    caught with two or more crews that never meet looks like a supplier or a go-between.
    """
    groups: list[set] = []
    for item in associates:
        docs = set(item.get("_docs") or ())
        if not docs:
            continue
        joined = [group for group in groups if group & docs]
        for group in joined:
            groups.remove(group)
            docs |= group
        groups.append(docs)
    return len(groups)


def _geography(lines: list[CaseLine], identity: dict, associates: list[dict]) -> dict:
    stations = Counter(line.station or line.district for line in lines)
    districts = sorted({line.district for line in lines if line.district})
    points = [(line.latitude, line.longitude) for line in lines if line.latitude is not None]
    spread = _spread(points)
    gang_stations: Counter[str] = Counter(stations)
    gang_districts = set(districts)
    for item in associates:
        for entry in item["stations"]:
            gang_stations[entry["name"]] += entry["count"]
        gang_districts.update(item["districts"])
    home = identity["home_districts"]
    away = [
        name for name in districts if home and name.casefold() not in {h.casefold() for h in home}
    ]
    return {
        "stations": [{"name": name, "count": count} for name, count in stations.most_common()],
        "districts": districts,
        "home_districts": home,
        "away_districts": away,
        "placed": len(points),
        "spread_km": spread,
        "centre": _centre(points),
        "gang_stations": [
            {"name": name, "count": count} for name, count in gang_stations.most_common(8)
        ],
        "gang_districts": sorted(gang_districts),
    }


def _cross_border(
    lines: list[CaseLine], identity: dict, associates: list[dict], geography: dict
) -> dict:
    signals = []
    for state in identity["home_states"]:
        signals.append({"type": "home_state", "state": state, "who": identity["name"]})
    for item in associates:
        for state in item["home_states"]:
            signals.append(
                {"type": "associate_state", "state": state, "who": item["name"], "id": item["id"]}
            )
    for line in lines:
        if line.nature and "non-duty" in line.nature.casefold():
            signals.append(
                {"type": "non_duty_paid", "fir_number": line.fir_number, "case_id": line.case_id}
            )
        for plate in line.vehicles:
            state = _PLATE_STATES.get(re.sub(r"[^A-Z]", "", plate.upper())[:2])
            if state:
                signals.append({"type": "vehicle_state", "state": state, "plate": plate})
    if len(geography["districts"]) > 1:
        signals.append({"type": "cross_district", "districts": geography["districts"]})
    elif geography["away_districts"]:
        signals.append({"type": "away_from_home", "districts": geography["away_districts"]})
    if len(geography["gang_districts"]) > len(geography["districts"]):
        signals.append({"type": "gang_districts", "districts": geography["gang_districts"]})
    states = sorted({signal["state"] for signal in signals if "state" in signal})
    return {"states": states, "interstate": bool(states), "signals": signals}


def _actions(lines, identity, timeline, wanted, roles, geography, cross_border, network) -> list:
    actions = []
    if wanted["cases"]:
        actions.append(
            {
                "code": "trace_arrest",
                "count": len(wanted["cases"]),
                "stations": sorted(
                    {item["station"] or item["district"] for item in wanted["cases"]}
                ),
            }
        )
    if timeline["case_count"] >= HABITUAL_CASES:
        actions.append({"code": "habitual", "count": timeline["case_count"]})
    if timeline["quick_returns"]:
        actions.append({"code": "bail_review", "days": timeline["quickest_return"]["days"]})
    plates = Counter(plate for line in lines for plate in line.vehicles)
    reused = sorted(plate for plate, count in plates.items() if count >= 2)
    if reused or network["shared_vehicles"]:
        actions.append(
            {"code": "vehicle", "plates": sorted({*reused, *network["shared_vehicles"]})}
        )
    if identity["phones"] and (network["shared_phones"] or len(network["associates"]) >= 2):
        actions.append(
            {"code": "phone_records", "phones": network["shared_phones"] or identity["phones"][:2]}
        )
    if len(geography["gang_districts"]) > 1:
        actions.append({"code": "share_districts", "districts": geography["gang_districts"]})
    if cross_border["interstate"]:
        actions.append({"code": "alert_state", "states": cross_border["states"]})
    if wanted["associates"]:
        actions.append(
            {"code": "associates_wanted", "names": [item["name"] for item in wanted["associates"]]}
        )
    if any(role["role"] == "supplier" for role in roles):
        actions.append({"code": "supply_source"})
    if identity["possible_matches"]:
        actions.append({"code": "review_matches", "count": identity["possible_matches"]})
    return actions


def _risk(lines, timeline, wanted, network, cross_border) -> dict:
    reasons = []
    score = 0
    if timeline["case_count"] >= HABITUAL_CASES:
        reasons.append("habitual")
        score += 2
    elif timeline["case_count"] >= 2:
        reasons.append("repeat")
        score += 1
    if wanted["cases"]:
        reasons.append("wanted")
        score += 2
    if timeline["quick_returns"]:
        reasons.append("quick_return")
        score += 1
    if len(network["associates"]) >= 3:
        reasons.append("network")
        score += 1
    if cross_border["interstate"]:
        reasons.append("interstate")
        score += 1
    if timeline["volume_trend"] == "rising":
        reasons.append("rising_volume")
        score += 1
    level = "high" if score >= 4 else "medium" if score >= 2 else "low"
    return {"level": level, "reasons": reasons}


def _quantities(facts: dict[str, str]) -> tuple[float, float]:
    litres = kg = 0.0
    for path, unit in facts.items():
        match = re.fullmatch(r"seizures\.(\d+)\.unit", path)
        if not match:
            continue
        amount = _number(facts.get(f"seizures.{match.group(1)}.quantity"))
        lowered = unit.casefold()
        if lowered.startswith("lit") or lowered in {"l", "ltr", "ltrs", "lts"}:
            litres += amount
        elif lowered in {"kg", "kgs", "kilograms"}:
            kg += amount
    return litres, kg


def _number(value: str | None) -> float:
    try:
        return float((value or "").replace(",", ""))
    except ValueError:
        return 0.0


def _states(text: str) -> list[str]:
    return [state for state, pattern in _STATES if pattern.search(text or "")]


def _home_districts(addresses: list[str]) -> list[str]:
    found: list[str] = []
    for address in addresses:
        for match in _DISTRICT.finditer(address):
            name = " ".join(match.group(1).split()).title()
            name = re.sub(r"^.*,\s*", "", name)
            _add(found, name)
    return found


def _spread(points: list[tuple[float, float]]) -> float | None:
    if len(points) < 2:
        return None
    widest = max(_km(a, b) for index, a in enumerate(points) for b in points[index + 1 :])
    return round(widest, 1)


def _centre(points: list[tuple[float, float]]) -> list[float] | None:
    if not points:
        return None
    return [
        round(sum(point[0] for point in points) / len(points), 5),
        round(sum(point[1] for point in points) / len(points), 5),
    ]


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * 6371 * math.asin(math.sqrt(h))


def _add(items: list[str], value) -> None:
    if isinstance(value, str) and value.strip() and value.strip() not in items:
        items.append(value.strip())


# ---- Reading a question --------------------------------------------------------------

_TOPIC_WORDS = (
    (
        "cross_border",
        r"cross[- ]?border|inter[- ]?state|other states?|another state|"
        r"outside (?:the )?state|border|odisha|telangana|hyderabad|yanam|different states?|"
        r"cross[- ]?district|other districts?",
    ),
    ("wanted", r"wanted|abscond\w*|not (?:yet )?arrested|to be arrested|at large|arrest\w*"),
    (
        "network",
        r"network|gang|associates?|partners?|accomplices?|connected|connections?|"
        r"linked|links?|co[- ]?accused|friends|members?|who (?:does|do) (?:he|she|they) work with",
    ),
    (
        "geography",
        r"where|locations?|areas?|places?|map|stations?|villages?|operate\w*|"
        r"sell\w*|hotspots?|territory",
    ),
    (
        "role",
        r"role|supplier|supplies|supply|kingpin|leader|what (?:does|do) (?:he|she|they) do|"
        r"maker|manufactur\w*|transport\w*|distil\w*",
    ),
    ("timeline", r"timeline|history|when|how often|frequency|record|repeat\w*|pattern"),
    ("actions", r"actions?|next steps?|what should|recommend\w*|suggest\w*|what to do|plan"),
    (
        "summary",
        r"analy[sz]\w*|dossier|investigat\w*|profile|brief|full details|everything|"
        r"detective|risk|summary",
    ),
)
_TOPIC = [(topic, re.compile(rf"\b(?:{words})\b", re.I)) for topic, words in _TOPIC_WORDS]
_PRONOUNS = re.compile(
    r"\b(he|him|his|she|her|hers|they|them|their|this|that|person|man|woman|does|do|did|"
    r"what|which|whom?|how|many|much|are|were|was|has|have|any|all|its|for|on|to|by|"
    r"other|others|also|there|these|those|six|people|show|tell|me|give|about|is|the|a|an|"
    r"of|in|at|and|with|please|list|find|can|you|i|see|check|it|any|get|from|go|where's|"
    r"who's|on|all|every|each|now|then|again|more|details?|we|us|our|should|would|could|"
    r"need|next|be|been|ok|okay|so|why|high|low|level)\b",
    re.I,
)


def topic_of(question: str) -> str | None:
    for topic, pattern in _TOPIC:
        if pattern.search(question):
            return topic
    return None


def without_topic(question: str) -> str:
    """The question with topic words and pronouns removed, to find a name in what remains."""
    text = question
    for _, pattern in _TOPIC:
        text = pattern.sub(" ", text)
    text = _PRONOUNS.sub(" ", text)
    return " ".join(text.replace("?", " ").split())
