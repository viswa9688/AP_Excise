"""Person lookups in the assistant: "Test Accused-7 from Gokavaram", "details of Ravi, Tuni".

Answered from the database only. Person details are never sent to a model.
District limits are the same as on the People page.
"""

import re
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Case, District, Document, Station, User
from app.resolve.service import _scope

PEOPLE_LIMIT = 8
CASES_PER_PERSON = 12
CO_ACCUSED_LIMIT = 8
NAME_SIMILARITY = 0.55
_CACHE_SECONDS = 300
_PLACE = re.compile(r"([^,()]+?)\s*\((V|M)\)", re.IGNORECASE)
_CUE = re.compile(
    r"\b(accused|person|people|suspect|offender|named?|who is|details|history|record|"
    r"find|search|look ?up|cases? (?:of|against)|village|mandal)\b",
    re.IGNORECASE,
)
# Placeholder names in the test register look like "Test Accused-7"; keep them whole.
_PLACEHOLDER = re.compile(r"\b(test\s+accused\s*-\s*\d+)\b", re.IGNORECASE)
_FILLER = {
    "accused",
    "person",
    "people",
    "suspect",
    "offender",
    "name",
    "named",
    "who",
    "is",
    "details",
    "detail",
    "history",
    "record",
    "records",
    "criminal",
    "find",
    "search",
    "look",
    "lookup",
    "up",
    "show",
    "me",
    "give",
    "get",
    "all",
    "the",
    "a",
    "an",
    "of",
    "from",
    "in",
    "at",
    "village",
    "mandal",
    "v",
    "m",
    "cases",
    "case",
    "against",
    "about",
    "any",
    "please",
    "and",
    "with",
    "his",
    "her",
    "their",
    "info",
    "information",
    "tell",
    "list",
    "links",
    "linked",
    "previous",
    "past",
    "old",
    "already",
    "fetch",
    "matching",
}
_places: tuple[float, list[str]] = (0.0, [])


@dataclass
class Lookup:
    name: str
    place: str


def parse_lookup(db: Session, question: str) -> Lookup | None:
    """A name and/or village when the question reads like a person search, else None."""
    lowered = question.casefold()
    place = _find_place(db, lowered)
    if place is None and not _CUE.search(question):
        return None
    protected = _PLACEHOLDER.search(question)
    name_source = question
    if protected:
        name = " ".join(protected.group(1).split())
    else:
        if place:
            name_source = re.sub(re.escape(place), " ", name_source, flags=re.IGNORECASE)
        words = re.findall(r"[A-Za-z][A-Za-z.'-]*", name_source)
        name = " ".join(word for word in words if word.casefold().strip(".") not in _FILLER)
    if not name and place is None:
        return None
    return Lookup(name=name.strip(), place=place or "")


def name_only(question: str) -> Lookup | None:
    """For a short question with no cue, such as just "Venkata Ramana"."""
    protected = _PLACEHOLDER.search(question)
    if protected:
        return Lookup(name=" ".join(protected.group(1).split()), place="")
    words = re.findall(r"[A-Za-z][A-Za-z.'-]*", question)
    kept = [word for word in words if word.casefold().strip(".") not in _FILLER]
    if not kept or len(kept) > 4 or len(kept) != len(words):
        return None
    return Lookup(name=" ".join(kept), place="")


def find_people(db: Session, user: User, lookup: Lookup) -> dict:
    scope = _scope(db, user)
    params: dict = {"limit": 400}
    where = ["a.status = 'active'"]
    if scope is not None:
        if not scope:
            return {"people": [], "total": 0, "name": lookup.name, "place": lookup.place}
        where.append("a.district_id = ANY(:scope)")
        params["scope"] = list(scope)
    if lookup.place:
        where.append("a.facts->>'address' ILIKE :place")
        params["place"] = f"%{lookup.place}%"
    score = "1.0"
    if lookup.name:
        params["name"] = lookup.name.casefold()
        params["norm"] = _norm(lookup.name)
        digits = re.findall(r"\d+", lookup.name)
        score = (
            "(SELECT max(CASE WHEN regexp_replace(lower(n), '[^a-z0-9]', '', 'g') = :norm "
            "THEN 1.0 ELSE similarity(lower(n), :name) END) "
            "FROM jsonb_array_elements_text(a.facts->'names') AS n)"
        )
        where.append(f"{score} >= :threshold")
        params["threshold"] = 1.0 if digits else NAME_SIMILARITY
    rows = db.execute(
        text(
            f"""
            SELECT a.person_id, max({score}) AS score
            FROM appearances a
            WHERE {" AND ".join(where)}
            GROUP BY a.person_id
            ORDER BY score DESC, count(*) DESC
            LIMIT :limit
            """
        ),
        params,
    ).all()
    total = len(rows)
    person_ids = [row[0] for row in rows[:PEOPLE_LIMIT]]
    people = _details(db, scope, person_ids)
    return {"people": people, "total": total, "name": lookup.name, "place": lookup.place}


def _details(db: Session, scope, person_ids: list[uuid.UUID]) -> list[dict]:
    if not person_ids:
        return []
    appearances = db.execute(
        text(
            """
            SELECT a.person_id, a.document_id, a.district_id, a.facts
            FROM appearances a
            WHERE a.status = 'active' AND a.person_id = ANY(:ids)
            """
        ),
        {"ids": person_ids},
    ).all()
    visible = [row for row in appearances if scope is None or row[2] in scope]
    hidden_count: dict[uuid.UUID, int] = defaultdict(int)
    for row in appearances:
        if scope is not None and row[2] not in scope:
            hidden_count[row[0]] += 1
    document_ids = list({row[1] for row in visible})
    documents = {
        document.id: document
        for document in db.query(Document).filter(Document.id.in_(document_ids)).all()
    }
    case_ids = {document.case_id for document in documents.values() if document.case_id}
    cases = {case.id: case for case in db.query(Case).filter(Case.id.in_(case_ids)).all()}
    stations = {row.id: row for row in db.query(Station).all()}
    districts = {row.id: row for row in db.query(District).all()}
    co_accused = _co_accused(db, scope, document_ids, set(person_ids))

    grouped: dict[uuid.UUID, list] = defaultdict(list)
    for row in visible:
        grouped[row[0]].append(row)
    people = []
    for person_id in person_ids:
        rows = grouped.get(person_id, [])
        if not rows:
            continue
        names: list[str] = []
        addresses: list[str] = []
        fathers: list[str] = []
        ages: list[int] = []
        for _, _, _, facts in rows:
            for name in facts.get("names") or []:
                if name not in names:
                    names.append(name)
            for value, bucket in (
                (facts.get("address"), addresses),
                (facts.get("father"), fathers),
            ):
                if value and value not in bucket:
                    bucket.append(value)
            if isinstance(facts.get("age"), int):
                ages.append(facts["age"])
        person_cases = []
        partners: dict[str, str] = {}
        for _, document_id, district_id, _ in rows:
            document = documents.get(document_id)
            case = cases.get(document.case_id) if document and document.case_id else None
            station = stations.get(case.station_id) if case and case.station_id else None
            district = districts.get(district_id)
            person_cases.append(
                {
                    "case_id": str(case.id) if case else None,
                    "document_id": str(document_id),
                    "fir_number": case.fir_number if case else None,
                    "offence_on": case.offence_on.isoformat() if case and case.offence_on else None,
                    "nature_of_crime": case.nature_of_crime if case else None,
                    "status": case.status if case else None,
                    "station": station.name_en if station else None,
                    "district": district.name_en if district else "",
                }
            )
            for other_id, other_name in co_accused.get(document_id, []):
                if other_id != str(person_id):
                    partners.setdefault(other_id, other_name)
        person_cases.sort(key=lambda item: item["offence_on"] or "", reverse=True)
        people.append(
            {
                "id": str(person_id),
                "names": names,
                "addresses": addresses[:3],
                "fathers": fathers[:2],
                "age": max(ages) if ages else None,
                "case_count": len(person_cases),
                "hidden_case_count": hidden_count.get(person_id, 0),
                "cases": person_cases[:CASES_PER_PERSON],
                "co_accused": [
                    {"id": other_id, "name": other_name}
                    for other_id, other_name in list(partners.items())[:CO_ACCUSED_LIMIT]
                ],
            }
        )
    return people


def _co_accused(db, scope, document_ids, exclude) -> dict[uuid.UUID, list[tuple[str, str]]]:
    if not document_ids:
        return {}
    rows = db.execute(
        text(
            """
            SELECT a.document_id, a.person_id, a.facts->'names'->>0, a.district_id
            FROM appearances a
            WHERE a.status = 'active' AND a.document_id = ANY(:docs)
            """
        ),
        {"docs": document_ids},
    ).all()
    found: dict[uuid.UUID, list[tuple[str, str]]] = defaultdict(list)
    for document_id, person_id, name, district_id in rows:
        if scope is not None and district_id not in scope:
            continue
        found[document_id].append((str(person_id), name or ""))
    return found


def _find_place(db: Session, lowered: str) -> str | None:
    best = None
    for place in _known_places(db):
        if len(place) < 4:
            continue
        if re.search(rf"(?<![a-z]){re.escape(place.casefold())}(?![a-z])", lowered):
            if best is None or len(place) > len(best):
                best = place
    return best


def _known_places(db: Session) -> list[str]:
    global _places
    stamp, cached = _places
    if cached and time.monotonic() - stamp < _CACHE_SECONDS:
        return cached
    addresses = db.execute(
        text("SELECT DISTINCT facts->>'address' FROM appearances WHERE facts ? 'address'")
    ).scalars()
    places: set[str] = set()
    for address in addresses:
        for match in _PLACE.finditer(address or ""):
            places.add(" ".join(match.group(1).split()))
    _places = (time.monotonic(), sorted(places))
    return _places[1]


def reset_place_cache() -> None:
    global _places
    _places = (0.0, [])


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())
