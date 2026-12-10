"""Who links to whom: repeat offenders, co-accused, shared phones and vehicles.

Powers the People overview and the "linked people" part of a person's page.
Everything is computed from active appearances the user may see, so district
limits match the rest of the People pages.
"""

import uuid
from collections import Counter, defaultdict

from sqlalchemy.orm import Session

from app.models import Appearance, Case, Document, ResolutionDecision, Station, User
from app.resolve.service import (
    _allowed,
    _already_undone,
    _closed_pairs,
    _matches,
    _pair_key,
    _scope,
    resolution_status,
)

PAGE = 30
MAX_PAGE = 200
NETWORK_MIN = 3


def people_overview(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    min_cases: int = 1,
    sort: str = "cases",
    limit: int = PAGE,
    offset: int = 0,
) -> dict:
    scope = _scope(db, user)
    rows = [
        row
        for row in db.query(Appearance).filter(Appearance.status == "active").all()
        if _allowed(scope, row.district_id)
    ]
    context = _Context(db, rows)
    needle = (query or "").casefold().strip()
    people = []
    for person_id, person_rows in context.by_person.items():
        if len(person_rows) < min_cases:
            continue
        if needle and not (
            _matches(person_rows, needle)
            or any(needle in str(row.facts.get("address") or "").casefold() for row in person_rows)
        ):
            continue
        people.append(context.summary(person_id))
    if sort == "name":
        people.sort(key=lambda item: item["name"].casefold())
    elif sort == "recent":
        people.sort(key=lambda item: item["last_offence"] or "", reverse=True)
    else:
        people.sort(
            key=lambda item: (item["case_count"], item["linked_count"], item["last_offence"] or ""),
            reverse=True,
        )
    limit = max(1, min(limit, MAX_PAGE))
    return {
        "people": people[offset : offset + limit],
        "total": len(people),
        "summary": context.totals(),
        "status": resolution_status(),
    }


def person_connections(db: Session, user: User, person_id: uuid.UUID) -> dict:
    """Case details for each of the person's appearances, and the people linked to them."""
    scope = _scope(db, user)
    rows = [
        row
        for row in db.query(Appearance).filter(Appearance.status == "active").all()
        if _allowed(scope, row.district_id)
    ]
    context = _Context(db, rows)
    mine = context.by_person.get(person_id, [])
    cases = {}
    for row in mine:
        info = context.case_info(row.document_id)
        info["co_accused"] = [
            {"id": str(other.person_id), "name": _name(other)}
            for other in context.by_document[row.document_id]
            if other.person_id != person_id
        ]
        cases[str(row.id)] = info
    linked: dict[uuid.UUID, dict] = {}
    for row in mine:
        for other in context.by_document[row.document_id]:
            if other.person_id != person_id:
                _link(linked, other.person_id, "case", row.document_id)
        for phone in row.facts.get("phones") or []:
            for other_id in context.phones.get(phone, set()) - {person_id}:
                _link(linked, other_id, "phone", phone)
        for vehicle in row.facts.get("vehicles") or []:
            for other_id in context.vehicles.get(vehicle, set()) - {person_id}:
                _link(linked, other_id, "vehicle", vehicle)
    connections = []
    for other_id, link in linked.items():
        summary = context.summary(other_id)
        connections.append(
            {
                "id": str(other_id),
                "name": summary["name"],
                "address": summary["address"],
                "case_count": summary["case_count"],
                "shared_cases": len(link["case"]),
                "shared_phones": sorted(link["phone"]),
                "shared_vehicles": sorted(link["vehicle"]),
            }
        )
    connections.sort(
        key=lambda item: (
            item["shared_cases"] + 2 * len(item["shared_phones"]) + len(item["shared_vehicles"]),
            item["case_count"],
        ),
        reverse=True,
    )
    return {
        "cases": cases,
        "connections": connections,
        "network_size": len(context.component(person_id)),
        "spellings": _spellings(db, mine),
        "possible_matches": _possible_matches(db, scope, context, mine),
    }


def _spellings(db: Session, rows: list[Appearance]) -> list[dict]:
    """Every way the person's name was written, and who linked each spelling."""
    canonical = canonical_name(rows)
    by_name: dict[str, list[Appearance]] = defaultdict(list)
    for row in rows:
        by_name[_name(row) or canonical].append(row)
    ids = [row.id for row in rows]
    decisions = (
        db.query(ResolutionDecision)
        .filter(
            ResolutionDecision.kind.in_(("confirm", "merge", "auto_link")),
            ResolutionDecision.left_appearance_id.in_(ids)
            | ResolutionDecision.right_appearance_id.in_(ids),
        )
        .order_by(ResolutionDecision.created_at)
        .all()
    )
    users = {user.id: user.full_name for user in db.query(User).all()}
    found = []
    for name, items in by_name.items():
        entry = {"name": name, "cases": len(items), "main": name == canonical, "link": None}
        item_ids = {row.id for row in items}
        if name != canonical:
            for decision in decisions:
                touches = {decision.left_appearance_id, decision.right_appearance_id} & item_ids
                if touches and not _already_undone(db, decision.id):
                    entry["link"] = {
                        "kind": decision.kind,
                        "actor_name": users.get(decision.actor_user_id, ""),
                        "created_at": decision.created_at.isoformat()
                        if decision.created_at
                        else None,
                        "reasons": list(decision.reason_codes or []),
                    }
                    break
        found.append(entry)
    found.sort(key=lambda item: (not item["main"], -item["cases"], item["name"]))
    return found


def _possible_matches(db: Session, scope, context: "_Context", rows: list[Appearance]) -> list:
    """Open review items that would add another appearance to this person."""
    if not rows:
        return []
    mine = {row.id for row in rows}
    person_id = rows[0].person_id
    closed = _closed_pairs(db)
    items = []
    seen: set[uuid.UUID] = set()
    decisions = (
        db.query(ResolutionDecision)
        .filter(
            ResolutionDecision.kind == "queue",
            ResolutionDecision.left_appearance_id.in_(mine)
            | ResolutionDecision.right_appearance_id.in_(mine),
        )
        .all()
    )
    for decision in decisions:
        if _pair_key(decision.pair) in closed:
            continue
        other_id = (
            decision.right_appearance_id
            if decision.left_appearance_id in mine
            else decision.left_appearance_id
        )
        other = db.get(Appearance, other_id) if other_id else None
        if other is None or other.status != "active" or other.person_id == person_id:
            continue
        if not _allowed(scope, other.district_id) or other.person_id in seen:
            continue
        seen.add(other.person_id)
        info = context.case_info(other.document_id)
        items.append(
            {
                "decision_id": str(decision.id),
                "person_id": str(other.person_id),
                "name": _name(other),
                "fir_number": info["fir_number"],
                "case_id": info["case_id"],
                "station": info["station"],
                "score": decision.score,
                "reasons": list(decision.reason_codes or []),
                "against": list(decision.against_codes or []),
            }
        )
    items.sort(key=lambda item: -(item["score"] or 0))
    return items


class _Context:
    def __init__(self, db: Session, rows: list[Appearance]) -> None:
        self.by_person: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
        self.by_document: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
        self.phones: dict[str, set[uuid.UUID]] = defaultdict(set)
        self.vehicles: dict[str, set[uuid.UUID]] = defaultdict(set)
        for row in rows:
            self.by_person[row.person_id].append(row)
            self.by_document[row.document_id].append(row)
            for phone in row.facts.get("phones") or []:
                self.phones[phone].add(row.person_id)
            for vehicle in row.facts.get("vehicles") or []:
                self.vehicles[vehicle].add(row.person_id)
        document_ids = list(self.by_document)
        self.documents: dict[uuid.UUID, tuple[uuid.UUID | None]] = {}
        case_ids: set[uuid.UUID] = set()
        for start in range(0, len(document_ids), 5000):
            for document_id, case_id in (
                db.query(Document.id, Document.case_id)
                .filter(Document.id.in_(document_ids[start : start + 5000]))
                .all()
            ):
                self.documents[document_id] = case_id
                if case_id:
                    case_ids.add(case_id)
        self.cases: dict[uuid.UUID, Case] = {}
        ids = list(case_ids)
        for start in range(0, len(ids), 5000):
            for case in db.query(Case).filter(Case.id.in_(ids[start : start + 5000])).all():
                self.cases[case.id] = case
        self.stations = {row.id: row.name_en for row in db.query(Station).all()}
        self._components: dict[uuid.UUID, frozenset[uuid.UUID]] | None = None

    def case_info(self, document_id: uuid.UUID) -> dict:
        case = self.cases.get(self.documents.get(document_id))
        return {
            "case_id": str(case.id) if case else None,
            "document_id": str(document_id),
            "fir_number": case.fir_number if case else None,
            "offence_on": case.offence_on.isoformat() if case and case.offence_on else None,
            "nature_of_crime": case.nature_of_crime if case else None,
            "status": case.status if case else None,
            "station": self.stations.get(case.station_id) if case and case.station_id else None,
            "title": case.title if case else None,
        }

    def summary(self, person_id: uuid.UUID) -> dict:
        rows = self.by_person.get(person_id, [])
        names: list[str] = []
        aliases: list[str] = []
        for row in rows:
            for name in row.facts.get("names") or []:
                if name not in names:
                    names.append(name)
            for alias in row.facts.get("aliases") or []:
                if alias not in aliases and alias not in names:
                    aliases.append(alias)
        infos = [self.case_info(row.document_id) for row in rows]
        dates = sorted(info["offence_on"] for info in infos if info["offence_on"])
        stations = Counter(info["station"] for info in infos if info["station"])
        natures = Counter(info["nature_of_crime"] for info in infos if info["nature_of_crime"])
        partners = {
            other.person_id
            for row in rows
            for other in self.by_document[row.document_id]
            if other.person_id != person_id
        }
        shared_phone = any(
            len(self.phones[p]) > 1 for r in rows for p in r.facts.get("phones") or []
        )
        shared_vehicle = any(
            len(self.vehicles[v]) > 1 for r in rows for v in r.facts.get("vehicles") or []
        )
        latest = max(rows, key=lambda row: row.offence_year or 0) if rows else None
        facts = latest.facts if latest else {}
        return {
            "id": str(person_id),
            "name": canonical_name(rows),
            "names": names,
            "aliases": aliases,
            "father": facts.get("father"),
            "relation": facts.get("relation"),
            "age": facts.get("age"),
            "gender": facts.get("gender"),
            "occupation": facts.get("occupation"),
            "address": facts.get("address"),
            "case_count": len(rows),
            "first_offence": dates[0] if dates else None,
            "last_offence": dates[-1] if dates else None,
            "years": sorted({int(date[:4]) for date in dates}),
            "stations": [name for name, _ in stations.most_common(3)],
            "natures": [name for name, _ in natures.most_common(2)],
            "linked_count": len(partners),
            "shared_phone": shared_phone,
            "shared_vehicle": shared_vehicle,
        }

    def totals(self) -> dict:
        repeat = sum(1 for rows in self.by_person.values() if len(rows) > 1)
        networks = [
            group for group in set(self._component_map().values()) if len(group) >= NETWORK_MIN
        ]
        return {
            "people": len(self.by_person),
            "repeat_offenders": repeat,
            "networks": len(networks),
            "in_networks": sum(len(group) for group in networks),
            "shared_phones": sum(1 for owners in self.phones.values() if len(owners) > 1),
            "shared_vehicles": sum(1 for owners in self.vehicles.values() if len(owners) > 1),
        }

    def component(self, person_id: uuid.UUID) -> frozenset[uuid.UUID]:
        return self._component_map().get(person_id, frozenset({person_id}))

    def _component_map(self) -> dict[uuid.UUID, frozenset[uuid.UUID]]:
        if self._components is not None:
            return self._components
        parent: dict[uuid.UUID, uuid.UUID] = {person: person for person in self.by_person}

        def find(item: uuid.UUID) -> uuid.UUID:
            while parent[item] != item:
                parent[item] = parent[parent[item]]
                item = parent[item]
            return item

        def join(group) -> None:
            members = list(group)
            for other in members[1:]:
                left, right = find(members[0]), find(other)
                if left != right:
                    parent[right] = left

        for rows in self.by_document.values():
            join({row.person_id for row in rows})
        for owners in (*self.phones.values(), *self.vehicles.values()):
            join(owners)
        groups: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
        for person in parent:
            groups[find(person)].add(person)
        self._components = {
            person: frozenset(members) for members in groups.values() for person in members
        }
        return self._components


def _link(linked: dict, other_id: uuid.UUID, kind: str, value) -> None:
    entry = linked.setdefault(other_id, {"case": set(), "phone": set(), "vehicle": set()})
    entry[kind].add(value)


def canonical_name(rows: list[Appearance]) -> str:
    """The spelling used most often, preferring a full name over one with initials."""
    counts: Counter[str] = Counter()
    for row in rows:
        for name in (row.facts.get("names") or [])[:1]:
            counts[name] += 1
    if not counts:
        return ""

    def rank(item: tuple[str, int]) -> tuple[int, int]:
        name, count = item
        initials = sum(1 for part in name.replace(".", " ").split() if len(part) == 1)
        return (-initials, count)

    return max(counts.items(), key=rank)[0]


def _name(row: Appearance) -> str:
    names = row.facts.get("names") or []
    return names[0] if names else ""
