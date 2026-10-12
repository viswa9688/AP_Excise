"""Load a person's network and case history."""

import uuid

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import assigned_district_ids
from app.config import get_settings
from app.errors import APIError
from app.graph.build import build_history, build_network
from app.models import Appearance, Case, District, Document, ResolutionDecision, User
from app.review.service import reviewed_record

_DATE_PATHS = ("offence_at", "occurred_at")


def person_history(db: Session, user: User, person_id: uuid.UUID) -> dict:
    scope = _scope(db, user)
    rows = _appearance_rows(db)
    if not _focus_visible(rows, str(person_id), scope):
        raise APIError(404, "not_found", "That person was not found.")
    return build_history(_history_cases(db, rows, str(person_id)), _scope_strings(scope))


def person_network(
    db: Session,
    user: User,
    person_id: uuid.UUID,
    *,
    limit: int | None = None,
    expand: str | None = None,
) -> dict:
    settings = get_settings()
    scope = _scope(db, user)
    rows = _appearance_rows(db)
    focus = str(person_id)
    if not _focus_visible(rows, focus, scope):
        raise APIError(404, "not_found", "That person was not found.")
    cases = _cases(db, rows)
    graph = build_network(
        focus,
        rows,
        list(cases.values()),
        _possible(db, rows),
        _scope_strings(scope),
        depth=settings.graph_depth,
        node_cap=_cap(limit, settings.graph_node_cap, settings.graph_node_step),
        widely_shared=settings.graph_widely_shared,
        expand=set(filter(None, (expand or "").split(","))),
    )
    if graph is None:
        raise APIError(404, "not_found", "That person was not found.")
    record(
        db,
        actor_user_id=user.id,
        action="people.network_open",
        entity_type="person",
        entity_id=person_id,
        detail={"person_id": focus, "depth": settings.graph_depth},
    )
    db.commit()
    graph["focus_id"] = f"person:{focus}"
    graph["depth"] = settings.graph_depth
    graph["history"] = build_history(_history_cases(db, rows, focus), _scope_strings(scope))
    return graph


def _cap(limit: int | None, default: int, step: int) -> int:
    if limit is None or limit <= default:
        return default
    ceiling = default + step * 20
    return min(limit, ceiling)


def _appearance_rows(db: Session) -> list[dict]:
    query = (
        db.query(Appearance, Document)
        .join(Document, Document.id == Appearance.document_id)
        .filter(Appearance.status == "active", Document.review_status == "reviewed")
    )
    rows = []
    for appearance, document in query.all():
        facts = appearance.facts or {}
        rows.append(
            {
                "id": str(appearance.id),
                "person_id": str(appearance.person_id),
                "document_id": str(document.id),
                "district_id": str(appearance.district_id),
                "phones": [str(value) for value in facts.get("phones") or []],
                "vehicles": [str(value) for value in facts.get("vehicles") or []],
                "names": [str(value) for value in facts.get("names") or []],
                "case_id": None if document.case_id is None else str(document.case_id),
                "filename": document.filename,
                "accused_path": appearance.accused_path,
            }
        )
    return rows


def _cases(db: Session, rows: list[dict]) -> dict[str, dict]:
    ids = {uuid.UUID(row["case_id"]) for row in rows if row.get("case_id")}
    if not ids:
        return {}
    districts = {item.id: item for item in db.query(District).all()}
    found = {}
    for case in db.query(Case).filter(Case.id.in_(ids)).all():
        district = districts.get(case.district_id)
        found[str(case.id)] = {
            "id": str(case.id),
            "district_id": str(case.district_id),
            "fir_number": case.fir_number,
            "status": case.status,
            "district_name_en": "" if district is None else district.name_en,
            "district_name_te": "" if district is None else district.name_te,
            "offence_on": None,
        }
    return found


def _history_cases(db: Session, rows: list[dict], person_id: str) -> list[dict]:
    cases = _cases(db, rows)
    dates: dict[str, str] = {}
    for row in rows:
        if row["person_id"] != person_id or not row.get("case_id"):
            continue
        document = db.get(Document, uuid.UUID(row["document_id"]))
        if document is None:
            continue
        found = _offence_on(db, document)
        if found and (row["case_id"] not in dates or found < dates[row["case_id"]]):
            dates[row["case_id"]] = found
    owned = []
    seen = set()
    for row in rows:
        if row["person_id"] != person_id or not row.get("case_id") or row["case_id"] in seen:
            continue
        case = cases.get(row["case_id"])
        if case is None:
            continue
        seen.add(row["case_id"])
        owned.append({**case, "offence_on": dates.get(row["case_id"])})
    return owned


def _offence_on(db: Session, document: Document) -> str | None:
    if document.review_status != "reviewed":
        return None
    try:
        record_body = reviewed_record(db, document)
    except APIError:
        return None
    for field in record_body["fields"]:
        if field["path"] not in _DATE_PATHS or field.get("origin") == "removed":
            continue
        value = str(field.get("current_value") or "")
        if len(value) >= 10 and value[4] == "-" and value[7] == "-":
            return value[:10]
    return None


def _possible(db: Session, rows: list[dict]) -> list[dict]:
    by_key = {f"{row['document_id']}:{row['accused_path']}": row for row in rows}
    closed = _closed_pairs(db)
    pairs = []
    seen = set()
    for decision in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").all():
        key = _pair_key(decision.pair)
        if key is None or key in closed or key in seen:
            continue
        seen.add(key)
        linked = [by_key.get(item) for item in key]
        if any(item is None for item in linked):
            continue
        left, right = linked
        if left["person_id"] == right["person_id"]:
            continue
        pairs.append(
            {
                "left": left["person_id"],
                "right": right["person_id"],
                "sources": _pair_sources(left, right),
            }
        )
    return pairs


def _pair_sources(left: dict, right: dict) -> list[dict]:
    sources = []
    for row in (left, right):
        sources.append(
            {
                "document_id": row["document_id"],
                "filename": row["filename"],
                "district_id": row["district_id"],
            }
        )
    return sources


def _pair_key(pair) -> frozenset[str] | None:
    keys = [f"{item.get('document_id')}:{item.get('accused_path')}" for item in pair or []]
    keys = [key for key in keys if ":" in key and not key.endswith(":")]
    if len(keys) < 2:
        return None
    return frozenset(keys[:2])


def _closed_pairs(db: Session) -> set[frozenset[str]]:
    undone = {
        row.reverses_id
        for row in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "undo").all()
        if row.reverses_id is not None
    }
    keys = set()
    rows = (
        db.query(ResolutionDecision)
        .filter(ResolutionDecision.kind.in_(("confirm", "reject")))
        .all()
    )
    for row in rows:
        if row.id in undone:
            continue
        key = _pair_key(row.pair)
        if key is not None:
            keys.add(key)
    return keys


def _focus_visible(rows: list[dict], person_id: str, scope: set[uuid.UUID] | None) -> bool:
    allowed = _scope_strings(scope)
    return any(row["person_id"] == person_id and (allowed is None or row["district_id"] in allowed) for row in rows)


def _scope(db: Session, user: User) -> set[uuid.UUID] | None:
    if user.role == "admin":
        return None
    if user.role == "officer":
        return {user.district_id} if user.district_id else set()
    return assigned_district_ids(db, user)


def _scope_strings(scope: set[uuid.UUID] | None) -> set[str] | None:
    if scope is None:
        return None
    return {str(item) for item in scope}
