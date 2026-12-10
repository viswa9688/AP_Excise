"""Case list, edits, and the reviewed-record overview. No model calls."""

import re
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import false, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import assert_district_access, assigned_district_ids
from app.errors import APIError
from app.models import (
    Appearance,
    AuditLog,
    Case,
    District,
    Document,
    ResolutionDecision,
    Station,
    User,
)
from app.resolve.service import _closed_pairs, _pair_key
from app.review.service import reviewed_record

STATUSES = ("open", "under_investigation", "chargesheet_filed", "closed")
_SCALAR = (
    "fir_number",
    "offence_at",
    "registered_at",
    "station",
    "district",
    "place_of_offence",
    "nature_of_crime",
    "detected_by",
    "gd_entry",
    "information_type",
    "distance_from_station",
    "property_value",
    "action_taken",
    "complainant.name",
    "complainant.designation",
)
_PERSON_LEAVES = (
    "father_name",
    "age",
    "address",
    "phone",
    "gender",
    "caste",
    "occupation",
    "arrest_status",
)
PAGE_SIZE = 60
MAX_PAGE = 200
_ACCUSED = re.compile(r"^accused\.(\d+)\.")
_ROW = re.compile(r"^(vehicles|seizures|sections)\.(\d+)\.(.+)$")


def list_cases(
    db: Session,
    user: User,
    *,
    district_id: uuid.UUID | None,
    status: str | None,
    query: str | None,
    station_id: uuid.UUID | None = None,
    nature: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """One page of visible cases, newest activity first, and the total that match."""
    if district_id is not None:
        _require_visible_district(db, user, district_id)
    if status is not None and status not in STATUSES:
        raise APIError(400, "invalid_status", "Choose a case status.")
    rows = _visible_cases(db, user)
    if district_id is not None:
        rows = rows.filter(Case.district_id == district_id)
    if station_id is not None:
        rows = rows.filter(Case.station_id == station_id)
    if status:
        rows = rows.filter(Case.status == status)
    if nature:
        rows = rows.filter(Case.nature_of_crime == nature)
    needle = (query or "").strip()
    if needle:
        like = f"%{needle}%"
        rows = rows.filter((Case.fir_number.ilike(like)) | (Case.title.ilike(like)))
    total = rows.order_by(None).count()
    size = PAGE_SIZE if limit is None else max(1, min(limit, MAX_PAGE))
    cases = (
        rows.order_by(Case.updated_at.desc(), Case.fir_number)
        .offset(max(offset, 0))
        .limit(size)
        .all()
    )
    return _list_rows(db, cases), total


def case_filters(db: Session, user: User) -> dict:
    """Stations and kinds of crime the user can filter by."""
    visible = _visible_cases(db, user).subquery()
    stations = (
        db.query(Station)
        .filter(
            Station.id.in_(db.query(visible.c.station_id).filter(visible.c.station_id.isnot(None)))
        )
        .order_by(Station.name_en)
        .all()
    )
    natures = (
        db.query(visible.c.nature_of_crime, func.count())
        .filter(visible.c.nature_of_crime.isnot(None))
        .group_by(visible.c.nature_of_crime)
        .order_by(func.count().desc())
        .all()
    )
    return {
        "stations": [_station_names(station) for station in stations],
        "natures": [{"value": value, "count": count} for value, count in natures],
    }


def create_case(
    db: Session,
    user: User,
    *,
    district_id: uuid.UUID,
    fir_number: str,
    title: str | None,
    offence_on: date | None = None,
    nature_of_crime: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    district = db.get(District, district_id)
    if district is None:
        raise APIError(404, "not_found", "That district was not found.")
    assert_district_access(db, user, district_id)
    number = _fir(fir_number)
    _location(latitude, longitude)
    case = Case(
        district_id=district_id,
        fir_number=number,
        title=_title(title),
        offence_on=_offence_on(offence_on),
        nature_of_crime=_title(nature_of_crime),
        latitude=latitude,
        longitude=longitude,
        status="open",
        created_by=user.id,
    )
    db.add(case)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise APIError(
            409, "duplicate_fir", "That FIR number is already used in this district."
        ) from exc
    record(
        db,
        actor_user_id=user.id,
        action="case.create",
        entity_type="case",
        entity_id=case.id,
        district_id=district_id,
        detail={"case_id": str(case.id), "district_id": str(district_id)},
    )
    db.commit()
    return overview(db, user, case.id)


def update_case(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    *,
    fir_number: str | None,
    title: str | None,
    status: str | None,
    offence_on: date | None = None,
    nature_of_crime: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    fields_set: set[str],
) -> dict:
    case = visible_case(db, user, case_id)
    changed = False
    if "offence_on" in fields_set:
        case.offence_on = _offence_on(offence_on)
        changed = True
    if "nature_of_crime" in fields_set:
        case.nature_of_crime = _title(nature_of_crime)
        changed = True
    if "latitude" in fields_set or "longitude" in fields_set:
        lat = latitude if "latitude" in fields_set else case.latitude
        lng = longitude if "longitude" in fields_set else case.longitude
        _location(lat, lng)
        case.latitude, case.longitude = lat, lng
        changed = True
    if "fir_number" in fields_set and fir_number is not None:
        case.fir_number = _fir(fir_number)
        changed = True
    if "title" in fields_set:
        case.title = _title(title)
        changed = True
    before = case.status
    if "status" in fields_set and status is not None:
        _set_status(db, user, case, status)
    status_changed = case.status != before
    if changed:
        if not status_changed:
            case.updated_at = datetime.now(UTC)
        record(
            db,
            actor_user_id=user.id,
            action="case.update",
            entity_type="case",
            entity_id=case.id,
            district_id=case.district_id,
            detail={"case_id": str(case.id)},
        )
    if not changed and not status_changed:
        raise APIError(400, "invalid_status", "Choose what to change.")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise APIError(
            409, "duplicate_fir", "That FIR number is already used in this district."
        ) from exc
    return overview(db, user, case.id)


def attach_document(
    db: Session,
    user: User,
    *,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    confirm: bool,
) -> dict:
    case = visible_case(db, user, case_id)
    document = _visible_document(db, user, document_id)
    if document.district_id != case.district_id:
        raise APIError(
            400, "district_mismatch", "The document and the case are in different districts."
        )
    _review_guard(document, confirm)
    document.case_id = case.id
    case.updated_at = datetime.now(UTC)
    record(
        db,
        actor_user_id=user.id,
        action="document.attach",
        entity_type="document",
        entity_id=document.id,
        district_id=case.district_id,
        detail={"case_id": str(case.id), "document_id": str(document.id)},
    )
    db.commit()
    return overview(db, user, case.id)


def detach_document(
    db: Session,
    user: User,
    *,
    case_id: uuid.UUID | None,
    document_id: uuid.UUID,
    confirm: bool,
) -> dict:
    document = _visible_document(db, user, document_id)
    if document.case_id is None:
        raise APIError(400, "invalid_case", "This document is not attached to a case.")
    case = visible_case(db, user, document.case_id)
    if case_id is not None and case.id != case_id:
        raise APIError(400, "invalid_case", "This document is attached to a different case.")
    _review_guard(document, confirm)
    document.case_id = None
    case.updated_at = datetime.now(UTC)
    record(
        db,
        actor_user_id=user.id,
        action="document.detach",
        entity_type="document",
        entity_id=document.id,
        district_id=case.district_id,
        detail={"case_id": str(case.id), "document_id": str(document.id)},
    )
    db.commit()
    return overview(db, user, case.id)


def overview(db: Session, user: User, case_id: uuid.UUID) -> dict:
    case = visible_case(db, user, case_id)
    district = db.get(District, case.district_id)
    documents = (
        db.query(Document).filter(Document.case_id == case.id).order_by(Document.created_at).all()
    )
    included = []
    listed = []
    for document in documents:
        facts = _facts(db, document)
        listed.append(
            {
                "id": str(document.id),
                "filename": document.filename,
                "review_status": document.review_status,
                "included": facts is not None,
            }
        )
        if facts is not None:
            included.append((document, facts))
    fields = _scalars(case, included)
    people = _people(db, included)
    return {
        "case": {
            "id": str(case.id),
            "fir_number": case.fir_number,
            "title": case.title,
            "status": case.status,
            "district": _district_names(district),
            "station": _station_names(
                db.get(Station, case.station_id) if case.station_id else None
            ),
            "offence_on": case.offence_on,
            "nature_of_crime": case.nature_of_crime,
            "detected_by": case.detected_by,
            "latitude": case.latitude,
            "longitude": case.longitude,
            "source": case.source,
            "created_at": case.created_at,
            "updated_at": case.updated_at,
            "can_close": user.role in {"supervisor", "admin"},
        },
        "included_count": len(included),
        "excluded_count": len(documents) - len(included),
        "fields": fields,
        "people": people,
        "vehicles": _keyed_rows(
            included, "vehicles", ("registration_number", "type"), _vehicle_identity
        ),
        "seizures": _seizures(included),
        "sections": _keyed_rows(included, "sections", ("act", "section"), _section_identity),
        "documents": listed,
        "timeline": _timeline(db, case, documents, included),
        "missing_dates": _missing(included),
        "linked_cases": _linked(db, user, case, people),
    }


def visible_case(db: Session, user: User, case_id: uuid.UUID) -> Case:
    case = db.get(Case, case_id)
    if case is None or not _can_see(db, user, case.district_id):
        raise APIError(404, "not_found", "That case was not found.")
    return case


def _visible_cases(db: Session, user: User):
    query = db.query(Case)
    if user.role == "admin":
        return query
    if user.role == "officer" and user.district_id is not None:
        return query.filter(Case.district_id == user.district_id)
    ids = assigned_district_ids(db, user)
    if not ids:
        return query.filter(false())
    return query.filter(Case.district_id.in_(ids))


def _can_see(db: Session, user: User, district_id: uuid.UUID) -> bool:
    if user.role == "admin":
        return True
    if user.role == "officer":
        return user.district_id == district_id
    return district_id in assigned_district_ids(db, user)


def _require_visible_district(db: Session, user: User, district_id: uuid.UUID) -> None:
    district = db.get(District, district_id)
    if district is None or not _can_see(db, user, district_id):
        raise APIError(404, "not_found", "That case was not found.")


def _visible_document(db: Session, user: User, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if document is None or not _can_see(db, user, document.district_id):
        raise APIError(404, "not_found", "Document not found.")
    return document


def _review_guard(document: Document, confirm: bool) -> None:
    if document.review_status == "in_review" and not confirm:
        raise APIError(
            409,
            "review_in_progress",
            "Review is in progress. Confirm before moving this document.",
        )


def _set_status(db: Session, user: User, case: Case, status: str) -> None:
    if status not in STATUSES:
        raise APIError(400, "invalid_status", "Choose a case status.")
    if status == "closed" and user.role == "officer":
        raise APIError(403, "forbidden", "A supervisor closes a case.")
    if status == case.status:
        return
    previous = case.status
    case.status = status
    case.updated_at = datetime.now(UTC)
    record(
        db,
        actor_user_id=user.id,
        action="case.status",
        entity_type="case",
        entity_id=case.id,
        district_id=case.district_id,
        detail={"from": previous, "to": status},
    )


def _list_rows(db: Session, cases: list[Case]) -> list[dict]:
    """List rows for a page of cases, with a fixed number of queries."""
    if not cases:
        return []
    ids = [case.id for case in cases]
    documents: dict[uuid.UUID, list[Document]] = {case_id: [] for case_id in ids}
    for document in db.query(Document).filter(Document.case_id.in_(ids)).all():
        documents[document.case_id].append(document)
    district_ids = {case.district_id for case in cases}
    districts = {
        row.id: row for row in db.query(District).filter(District.id.in_(district_ids)).all()
    }
    station_ids = {case.station_id for case in cases if case.station_id}
    stations = (
        {row.id: row for row in db.query(Station).filter(Station.id.in_(station_ids)).all()}
        if station_ids
        else {}
    )
    rows = []
    for case in cases:
        attached = documents[case.id]
        reviewed = sum(1 for document in attached if document.review_status == "reviewed")
        activity = case.updated_at
        for document in attached:
            for moment in (document.created_at, document.reviewed_at):
                if moment is not None and (activity is None or moment > activity):
                    activity = moment
        rows.append(
            {
                "id": case.id,
                "district_id": case.district_id,
                "fir_number": case.fir_number,
                "title": case.title,
                "status": case.status,
                "district": _district_names(districts.get(case.district_id)),
                "station": _station_names(stations.get(case.station_id)),
                "offence_on": case.offence_on,
                "nature_of_crime": case.nature_of_crime,
                "document_count": len(attached),
                "reviewed_count": reviewed,
                "last_activity": activity,
            }
        )
    return rows


def _facts(db: Session, document: Document) -> dict[str, str] | None:
    if document.review_status != "reviewed":
        return None
    try:
        record_body = reviewed_record(db, document)
    except APIError:
        return None
    values = {}
    for field in record_body["fields"]:
        if field.get("review_state") == "removed":
            continue
        value = field.get("current_value")
        if isinstance(value, str) and value.strip():
            values[field["path"]] = value.strip()
    return values


def _scalars(case: Case, included: list[tuple[Document, dict]]) -> list[dict]:
    grouped: dict[str, list[dict]] = {key: [] for key in _SCALAR}
    for document, facts in included:
        for key in _SCALAR:
            value = facts.get(key)
            if value:
                grouped[key].append(_source(document, value))
    rows = []
    for key in _SCALAR:
        values = _unique(grouped[key])
        if key == "fir_number":
            values = _fir_attention(case, values)
        distinct = {_norm(item["value"]) for item in values}
        rows.append(
            {
                "key": key,
                "needs_attention": len(distinct) > 1,
                "values": values,
            }
        )
    return rows


def _fir_attention(case: Case, values: list[dict]) -> list[dict]:
    present = [item for item in values if _norm(item["value"]) != _norm(case.fir_number)]
    if not present:
        return values
    case_value = {
        "value": case.fir_number,
        "document_id": None,
        "filename": None,
        "source": "case",
    }
    return [case_value, *values]


def _people(db: Session, included: list[tuple[Document, dict]]) -> list[dict]:
    waiting = _queue_people(db)
    buckets: dict[str, dict] = {}
    for document, facts in included:
        indexes = sorted({match.group(1) for path in facts if (match := _ACCUSED.match(path))})
        for index in indexes:
            prefix = f"accused.{index}"
            appearance = (
                db.query(Appearance)
                .filter(
                    Appearance.document_id == document.id,
                    Appearance.accused_path == prefix,
                    Appearance.status == "active",
                )
                .one_or_none()
            )
            person_id = appearance.person_id if appearance is not None else None
            key = str(person_id) if person_id else f"{document.id}:{prefix}"
            row = buckets.setdefault(
                key,
                {
                    "name": None,
                    "names": [],
                    **{leaf: None for leaf in _PERSON_LEAVES},
                    "aliases": [],
                    "person_id": str(person_id) if person_id else None,
                    "queue_waiting": person_id in waiting if person_id else False,
                    "sources": [],
                    "needs_attention": False,
                },
            )
            name = facts.get(f"{prefix}.name")
            if name and name not in row["names"]:
                row["names"].append(name)
                row["name"] = row["name"] or name
            for leaf in _PERSON_LEAVES:
                value = facts.get(f"{prefix}.{leaf}")
                if value and row[leaf] is None:
                    row[leaf] = value
            aliases = [
                facts[path]
                for path in sorted(facts)
                if path.startswith(f"{prefix}.aliases.") and facts[path] not in row["aliases"]
            ]
            row["aliases"].extend(aliases)
            source = _source(document, name or "")
            if source["document_id"] not in {item["document_id"] for item in row["sources"]}:
                row["sources"].append(source)
    people = []
    for row in buckets.values():
        row["needs_attention"] = len({_norm(name) for name in row["names"]}) > 1
        people.append(row)
    return people


def _keyed_rows(included, group: str, leaves: tuple[str, ...], key_of) -> list[dict]:
    rows: list[dict] = []
    index: dict[str, dict] = {}
    for document, facts in included:
        grouped = _row_groups(facts, group)
        for values in grouped.values():
            key = key_of(values)
            source = _source(document, values.get(leaves[0]) or "")
            if key and key in index:
                known = {item["document_id"] for item in index[key]["sources"]}
                if source["document_id"] not in known:
                    index[key]["sources"].append(source)
                continue
            row = {leaf: values.get(leaf) for leaf in leaves}
            row["sources"] = [source]
            row["possible_duplicate"] = []
            if key:
                index[key] = row
            rows.append(row)
    return rows


def _seizures(included: list[tuple[Document, dict]]) -> list[dict]:
    rows = _keyed_rows(included, "seizures", ("item", "quantity", "unit"), _seizure_identity)
    by_item: dict[str, list[dict]] = {}
    for row in rows:
        item = _norm(row.get("item") or "")
        if item:
            by_item.setdefault(item, []).append(row)
    for group in by_item.values():
        quantities = {_norm(row.get("quantity") or "") for row in group}
        if len(group) < 2 or len(quantities) < 2:
            continue
        for row in group:
            others = [
                source["document_id"]
                for other in group
                if other is not row
                for source in other["sources"]
                if source["document_id"]
            ]
            row["possible_duplicate"] = others
    return rows


def _row_groups(facts: dict, group: str) -> dict[str, dict]:
    grouped: dict[str, dict] = {}
    for path, value in facts.items():
        match = _ROW.match(path)
        if match is None or match.group(1) != group:
            continue
        grouped.setdefault(match.group(2), {})[match.group(3)] = value
    return grouped


def _timeline(db: Session, case: Case, documents: list[Document], included) -> list[dict]:
    events = []
    for document, facts in included:
        for key in ("offence_at", "registered_at"):
            moment = _parse_when(facts.get(key))
            if moment is None:
                continue
            events.append(_event(moment, key, document.id, None))
        for path, value in facts.items():
            if path.startswith("seizures.") and path.endswith(".date"):
                moment = _parse_when(value)
                if moment is not None:
                    events.append(_event(moment, "seizure_at", document.id, None))
    for document in documents:
        events.append(_event(document.created_at, "uploaded", document.id, None))
        if document.reviewed_at is not None:
            events.append(_event(document.reviewed_at, "review_completed", document.id, None))
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.entity_id == case.id, AuditLog.action == "case.status")
        .all()
    )
    for entry in audits:
        events.append(_event(entry.occurred_at, "status_changed", None, entry.id))
    document_ids = [document.id for document in documents]
    if document_ids:
        appearances = (
            db.query(Appearance)
            .filter(Appearance.document_id.in_(document_ids), Appearance.status == "active")
            .all()
        )
        for appearance in appearances:
            events.append(
                _event(appearance.created_at, "person_linked", appearance.document_id, None)
            )
    events.sort(
        key=lambda item: (item["at"] is None, item["at"] or datetime.min.replace(tzinfo=UTC))
    )
    return events


def _missing(included: list[tuple[Document, dict]]) -> list[str]:
    present = set()
    for _document, facts in included:
        if facts.get("offence_at"):
            present.add("offence_at")
        if facts.get("registered_at"):
            present.add("registered_at")
    return [key for key in ("offence_at", "registered_at") if key not in present]


def _linked(db: Session, user: User, case: Case, people: list[dict]) -> dict:
    person_ids = [uuid.UUID(row["person_id"]) for row in people if row.get("person_id")]
    visible = []
    hidden_ids: set[uuid.UUID] = set()
    hidden_names: dict[uuid.UUID, dict] = {}
    if not person_ids:
        return {"cases": visible, "hidden": {"count": 0, "districts": []}}
    appearances = (
        db.query(Appearance)
        .filter(Appearance.person_id.in_(person_ids), Appearance.status == "active")
        .all()
    )
    documents = {
        document.id: document
        for document in db.query(Document)
        .filter(Document.id.in_({row.document_id for row in appearances}))
        .all()
    }
    seen: set[uuid.UUID] = set()
    for appearance in appearances:
        document = documents.get(appearance.document_id)
        if document is None or document.case_id is None or document.case_id == case.id:
            continue
        if document.case_id in seen:
            continue
        other = db.get(Case, document.case_id)
        if other is None:
            continue
        seen.add(other.id)
        district = db.get(District, other.district_id)
        if _can_see(db, user, other.district_id):
            visible.append(
                {
                    "case_id": str(other.id),
                    "fir_number": other.fir_number,
                    "district": _district_names(district),
                    "person_id": str(appearance.person_id),
                }
            )
        else:
            hidden_ids.add(other.id)
            if district is not None:
                hidden_names[district.id] = _district_names(district)
    return {
        "cases": visible,
        "hidden": {"count": len(hidden_ids), "districts": list(hidden_names.values())},
    }


def _queue_people(db: Session) -> set[uuid.UUID]:
    closed = _closed_pairs(db)
    appearances = {
        f"{row.document_id}:{row.accused_path}": row
        for row in db.query(Appearance).filter(Appearance.status == "active").all()
    }
    waiting: set[uuid.UUID] = set()
    for decision in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").all():
        pair = _pair_key(decision.pair)
        if pair is None or pair in closed:
            continue
        for key in pair:
            appearance = appearances.get(key)
            if appearance is not None:
                waiting.add(appearance.person_id)
    return waiting


def _event(moment, kind: str, document_id, audit_id) -> dict:
    return {
        "at": moment,
        "kind": kind,
        "document_id": str(document_id) if document_id else None,
        "audit_id": audit_id,
    }


def _source(document: Document, value: str) -> dict:
    return {
        "value": value,
        "document_id": str(document.id),
        "filename": document.filename,
        "source": "document",
    }


def _unique(values: list[dict]) -> list[dict]:
    seen = set()
    rows = []
    for item in values:
        key = (_norm(item["value"]), item["document_id"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(item)
    return rows


def _district_names(district: District | None) -> dict | None:
    if district is None:
        return None
    return {
        "id": str(district.id),
        "code": district.code,
        "name_en": district.name_en,
        "name_te": district.name_te,
    }


def _station_names(station: Station | None) -> dict | None:
    if station is None:
        return None
    return {
        "id": str(station.id),
        "code": station.code,
        "name_en": station.name_en,
        "name_te": station.name_te,
    }


def _fir(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise APIError(400, "invalid_case", "Enter an FIR number.")
    return cleaned


def _offence_on(value: date | None) -> date | None:
    if value is not None and value > date.today():
        raise APIError(400, "invalid_offence_date", "The offence date cannot be in the future.")
    return value


def _location(latitude: float | None, longitude: float | None) -> None:
    if (latitude is None) != (longitude is None):
        raise APIError(400, "invalid_location", "Enter both latitude and longitude, or neither.")
    if latitude is None or longitude is None:
        return
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise APIError(400, "invalid_location", "That latitude or longitude is out of range.")


def _title(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def _norm(value: str) -> str:
    return " ".join(value.split()).casefold()


def _vehicle_identity(values: dict) -> str:
    raw = (values.get("registration_number") or "").upper()
    return "".join(char for char in raw if char.isalnum())


def _seizure_identity(values: dict) -> str:
    item = _norm(values.get("item") or "")
    if not item:
        return ""
    quantity = _norm(values.get("quantity") or "")
    unit = _norm(values.get("unit") or "")
    return f"{item}|{quantity}|{unit}"


def _section_identity(values: dict) -> str:
    act = _norm(values.get("act") or "")
    section = _norm(values.get("section") or "")
    if not act and not section:
        return ""
    return f"{act}|{section}"


def _parse_when(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed
