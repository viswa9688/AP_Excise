"""Resolve reviewed accused rows into persons. One document at a time."""

import re
import threading
import uuid
from collections import defaultdict

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import assigned_district_ids
from app.config import get_settings
from app.database import SessionLocal
from app.errors import APIError
from app.models import Appearance, Case, District, Document, Person, ResolutionDecision, User
from app.resolve.score import Judgement, Thresholds, choose_person, judge_person, score_pair

_lock = threading.Lock()
_YEAR = re.compile(r"(19|20)\d{2}")
_UNDOABLE = {"auto_link", "confirm", "reject", "merge", "split"}


def thresholds_from_settings() -> Thresholds:
    settings = get_settings()
    return Thresholds(
        auto_min=settings.resolution_auto_min,
        review_min=settings.resolution_review_min,
        autolink=settings.resolution_autolink,
    )


def resolution_status() -> dict:
    settings = get_settings()
    include = bool(settings.resolution_include_unreviewed and settings.app_env == "dev")
    provider = (settings.transliteration_provider or "offline").strip().lower()
    notice = None
    if provider not in {"", "offline"}:
        notice = (
            "Sarvam transliteration is not in use. Names are converted on this computer."
        )
    return {
        "include_unreviewed": include,
        "autolink": bool(settings.resolution_autolink),
        "transliteration": "offline",
        "transliteration_notice": notice,
    }


def mark_provisional(db: Session, document_id: uuid.UUID) -> None:
    rows = (
        db.query(Appearance)
        .filter(Appearance.document_id == document_id, Appearance.status == "active")
        .all()
    )
    for row in rows:
        row.status = "provisional"


def resolve_document_job(document_id: str, actor_id: str | None = None) -> None:
    with _lock:
        db = SessionLocal()
        try:
            resolve_document(
                db,
                uuid.UUID(document_id),
                actor_id=uuid.UUID(actor_id) if actor_id else None,
            )
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()


def resolve_document(
    db: Session,
    document_id: uuid.UUID,
    *,
    actor_id: uuid.UUID | None = None,
    thresholds: Thresholds | None = None,
) -> None:
    settings = get_settings()
    chosen = thresholds or thresholds_from_settings()
    document = db.get(Document, document_id)
    if document is None or not _eligible(document):
        return
    targets = [document]
    if settings.app_env == "dev" and settings.resolution_include_unreviewed:
        others = (
            db.query(Document)
            .filter(Document.processing_status == "done", Document.id != document.id)
            .order_by(Document.created_at)
            .all()
        )
        for other in others:
            if other.review_status == "reviewed":
                continue
            active = (
                db.query(Appearance)
                .filter(Appearance.document_id == other.id, Appearance.status == "active")
                .first()
            )
            if active is None:
                targets.append(other)
    for target in targets:
        _resolve_one(db, target, actor_id, chosen)


def list_people(db: Session, user: User, query: str | None) -> dict:
    scope = _scope(db, user)
    districts = _districts(db)
    grouped: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    for row in db.query(Appearance).filter(Appearance.status == "active").all():
        grouped[row.person_id].append(row)
    needle = (query or "").casefold().strip()
    people = []
    for person_id, rows in grouped.items():
        visible = [row for row in rows if _allowed(scope, row.district_id)]
        hidden = [row for row in rows if not _allowed(scope, row.district_id)]
        if not visible:
            continue
        if needle and not _matches(visible, needle):
            continue
        names: list[str] = []
        for row in visible:
            for name in row.facts.get("names") or []:
                if name not in names:
                    names.append(name)
        hidden_districts = sorted(
            {districts[row.district_id].name_en for row in hidden if row.district_id in districts}
        )
        people.append(
            {
                "id": str(person_id),
                "names": names,
                "case_count": len(visible),
                "hidden_case_count": len(hidden),
                "hidden_districts": hidden_districts,
            }
        )
    people.sort(key=lambda item: (item["names"][0].casefold() if item["names"] else ""))
    return {"people": people, "status": resolution_status()}


def get_person(db: Session, user: User, person_id: uuid.UUID) -> dict:
    scope = _scope(db, user)
    rows = (
        db.query(Appearance)
        .filter(Appearance.person_id == person_id, Appearance.status == "active")
        .all()
    )
    if not rows or db.get(Person, person_id) is None:
        raise APIError(404, "not_found", "That person was not found.")
    visible = [row for row in rows if _allowed(scope, row.district_id)]
    hidden = [row for row in rows if not _allowed(scope, row.district_id)]
    if not visible:
        raise APIError(404, "not_found", "That person was not found.")
    districts = _districts(db)
    documents = {
        document.id: document
        for document in db.query(Document)
        .filter(Document.id.in_([row.document_id for row in visible]))
        .all()
    }
    case_ids = [document.case_id for document in documents.values() if document.case_id]
    cases = (
        {case.id: case for case in db.query(Case).filter(Case.id.in_(case_ids)).all()}
        if case_ids
        else {}
    )
    shown = [_public_appearance(row, districts, documents, cases) for row in visible]
    reasons = _visible_reasons(visible)
    hidden_districts = sorted(
        {districts[row.district_id].name_en for row in hidden if row.district_id in districts}
    )
    return {
        "id": str(person_id),
        "appearances": shown,
        "link_reasons": reasons,
        "hidden_case_count": len(hidden),
        "hidden_districts": hidden_districts,
        "can_merge": not hidden,
        "decisions": _person_decisions(db, user, rows),
        "status": resolution_status(),
    }


def list_queue(db: Session, user: User) -> dict:
    scope = _scope(db, user)
    districts = _districts(db)
    closed = _closed_pairs(db)
    items = []
    decisions = (
        db.query(ResolutionDecision)
        .filter(ResolutionDecision.kind == "queue")
        .order_by(ResolutionDecision.created_at)
        .all()
    )
    for decision in decisions:
        pair_key = _pair_key(decision.pair)
        if pair_key is None or pair_key in closed:
            continue
        left = None
        if decision.left_appearance_id:
            left = db.get(Appearance, decision.left_appearance_id)
        right = None
        if decision.right_appearance_id:
            right = db.get(Appearance, decision.right_appearance_id)
        if left is None or right is None or left.status != "active" or right.status != "active":
            continue
        sees_left = _allowed(scope, left.district_id)
        sees_right = _allowed(scope, right.district_id)
        if not sees_left and not sees_right:
            continue
        can_decide = _person_fully_visible(db, scope, left.person_id) and _person_fully_visible(
            db, scope, right.person_id
        )
        items.append(
            {
                "id": str(decision.id),
                "score": decision.score,
                "reasons_for": list(decision.reason_codes or []),
                "reasons_against": list(decision.against_codes or []),
                "left": _side(left, sees_left, districts),
                "right": _side(right, sees_right, districts),
                "can_decide": can_decide,
            }
        )
    return {"items": items, "status": resolution_status()}


def confirm_link(db: Session, user: User, decision_id: uuid.UUID) -> dict:
    decision, left, right = _open_queue(db, decision_id)
    _require_both_persons(db, user, left, right)
    person_id = _link_persons(
        db, user, left.person_id, right.person_id, kind="confirm", source=decision
    )
    db.commit()
    return {"ok": True, "person_id": str(person_id)}


def reject_link(db: Session, user: User, decision_id: uuid.UUID) -> dict:
    decision, left, right = _open_queue(db, decision_id)
    _require_both_persons(db, user, left, right)
    row = _new_decision(
        kind="reject",
        score=decision.score,
        reasons=list(decision.reason_codes or []),
        against=list(decision.against_codes or []),
        pair=list(decision.pair or []),
        moved=[],
        left=left,
        right=right,
        actor_id=user.id,
    )
    db.add(row)
    db.flush()
    _audit(db, user.id, "resolution.reject", row, left.district_id)
    db.commit()
    return {"ok": True}


def later_link(db: Session, user: User, decision_id: uuid.UUID) -> dict:
    decision, left, right = _open_queue(db, decision_id)
    _require_both_persons(db, user, left, right)
    row = _new_decision(
        kind="later",
        score=decision.score,
        reasons=list(decision.reason_codes or []),
        against=list(decision.against_codes or []),
        pair=list(decision.pair or []),
        moved=[],
        left=left,
        right=right,
        actor_id=user.id,
    )
    db.add(row)
    db.flush()
    _audit(db, user.id, "resolution.later", row, left.district_id)
    db.commit()
    return {"ok": True}


def merge_people(db: Session, user: User, person_id: uuid.UUID, other_id: uuid.UUID) -> dict:
    if person_id == other_id:
        raise APIError(409, "already_same", "Those appearances are already one person.")
    _require_person(db, user, person_id)
    _require_person(db, user, other_id)
    kept = _link_persons(db, user, person_id, other_id, kind="merge", source=None)
    db.commit()
    return {"ok": True, "person_id": str(kept)}


def split_appearance(db: Session, user: User, appearance_id: uuid.UUID) -> dict:
    appearance = db.get(Appearance, appearance_id)
    if appearance is None or appearance.status != "active":
        raise APIError(404, "not_found", "That appearance was not found.")
    scope = _scope(db, user)
    if not _allowed(scope, appearance.district_id):
        raise APIError(403, "forbidden", "You do not have access to this district.")
    siblings = (
        db.query(Appearance)
        .filter(Appearance.person_id == appearance.person_id, Appearance.status == "active")
        .count()
    )
    if siblings < 2:
        raise APIError(409, "nothing_to_split", "This person has only one case.")
    person = Person()
    db.add(person)
    db.flush()
    moved = [_move(appearance, person.id)]
    row = _new_decision(
        kind="split",
        score=None,
        reasons=[],
        against=[],
        pair=[_pair_item(appearance)],
        moved=moved,
        left=appearance,
        right=None,
        actor_id=user.id,
    )
    db.add(row)
    db.flush()
    _audit(db, user.id, "resolution.split", row, appearance.district_id)
    db.commit()
    return {"person_id": str(person.id)}


def undo_decision(db: Session, user: User, decision_id: uuid.UUID) -> dict:
    decision = db.get(ResolutionDecision, decision_id)
    if decision is None or decision.kind not in _UNDOABLE:
        raise APIError(404, "not_found", "That decision was not found.")
    if _already_undone(db, decision.id):
        raise APIError(409, "cannot_undo", "That decision was already undone.")
    scope = _scope(db, user)
    if decision.kind == "reject":
        left = db.get(Appearance, decision.left_appearance_id)
        right = db.get(Appearance, decision.right_appearance_id)
        if left is None or right is None:
            raise APIError(409, "cannot_undo", "That decision can no longer be undone.")
        if not _allowed(scope, left.district_id) or not _allowed(scope, right.district_id):
            raise APIError(403, "forbidden", "This link includes a district you cannot access.")
        row = _new_decision(
            kind="undo",
            score=decision.score,
            reasons=list(decision.reason_codes or []),
            against=list(decision.against_codes or []),
            pair=list(decision.pair or []),
            moved=[],
            left=left,
            right=right,
            actor_id=user.id,
            reverses_id=decision.id,
        )
    else:
        restored = _restore(db, scope, decision)
        anchor = db.get(Appearance, uuid.UUID(restored[0]["appearance_id"])) if restored else None
        row = ResolutionDecision(
            kind="undo",
            score=decision.score,
            reason_codes=list(decision.reason_codes or []),
            against_codes=list(decision.against_codes or []),
            pair=list(decision.pair or []),
            moved=restored,
            left_appearance_id=decision.left_appearance_id,
            right_appearance_id=decision.right_appearance_id,
            actor_user_id=user.id,
            reverses_id=decision.id,
        )
        db.add(row)
        db.flush()
        _audit(
            db,
            user.id,
            "resolution.undo",
            row,
            anchor.district_id if anchor is not None else None,
        )
        db.commit()
        return {"ok": True}
    db.add(row)
    db.flush()
    _audit(db, user.id, "resolution.undo", row, left.district_id)
    db.commit()
    return {"ok": True}


def _eligible(document: Document) -> bool:
    settings = get_settings()
    if document.processing_status != "done":
        return False
    if document.review_status == "reviewed":
        return True
    return settings.app_env == "dev" and settings.resolution_include_unreviewed


def _resolve_one(
    db: Session,
    document: Document,
    actor_id: uuid.UUID | None,
    thresholds: Thresholds,
) -> None:
    from app.review.service import reviewed_record

    existing = (
        db.query(Appearance)
        .filter(
            Appearance.document_id == document.id,
            Appearance.status.in_(("active", "provisional")),
        )
        .all()
    )
    for row in existing:
        row.status = "superseded"
    built = _accused_rows(reviewed_record(db, document))
    created: list[Appearance] = []
    for path, facts, year in built:
        person = Person()
        db.add(person)
        db.flush()
        appearance = Appearance(
            person_id=person.id,
            document_id=document.id,
            district_id=document.district_id,
            accused_path=path,
            offence_year=year,
            facts=facts,
            status="active",
        )
        db.add(appearance)
        db.flush()
        created.append(appearance)
    for appearance in created:
        _match(db, appearance, actor_id, thresholds)


def _accused_rows(record: dict) -> list[tuple[str, dict, int | None]]:
    grouped: dict[int, dict] = {}
    vehicles: list[str] = []
    year: int | None = None
    for field in record.get("fields") or []:
        if field.get("origin") == "removed":
            continue
        value = field.get("current_value")
        if value is None or value == "":
            continue
        path = str(field.get("path") or "")
        parts = path.split(".")
        if path in {"offence_at", "occurred_at"} or (
            parts and parts[0] in {"offence_at", "occurred_at"}
        ):
            found = _YEAR.search(str(value))
            if found:
                year = int(found.group(0))
        if len(parts) >= 3 and parts[0] == "vehicles" and parts[2] == "registration_number":
            vehicles.append(str(value))
            continue
        if len(parts) < 3 or parts[0] != "accused" or not parts[1].isdigit():
            continue
        bucket = grouped.setdefault(
            int(parts[1]),
            {
                "names": [],
                "aliases": [],
                "father": None,
                "age": None,
                "address": None,
                "phones": [],
            },
        )
        if parts[2] == "name":
            bucket["names"].append(str(value))
        elif parts[2] == "aliases":
            bucket["aliases"].append(str(value))
        elif parts[2] == "father_name":
            bucket["father"] = str(value)
        elif parts[2] == "age":
            digits = "".join(char for char in str(value) if char.isdigit())
            bucket["age"] = int(digits) if digits else None
        elif parts[2] == "address":
            bucket["address"] = str(value)
        elif parts[2] == "phone":
            bucket["phones"].append(str(value))
    rows = []
    for index in sorted(grouped):
        bucket = grouped[index]
        if not bucket["names"] and not bucket["phones"] and not bucket["aliases"]:
            continue
        facts = {**bucket, "vehicles": list(vehicles), "offence_year": year}
        rows.append((f"accused.{index}", facts, year))
    return rows


def _match(
    db: Session,
    appearance: Appearance,
    actor_id: uuid.UUID | None,
    thresholds: Thresholds,
) -> None:
    others = (
        db.query(Appearance)
        .filter(Appearance.status == "active", Appearance.document_id != appearance.document_id)
        .all()
    )
    grouped: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    for row in others:
        grouped[row.person_id].append(row)
    rejected = _rejected_keys(db)
    new_key = _appearance_key(appearance)
    judgements: list[tuple[uuid.UUID, Judgement, list[Appearance]]] = []
    for person_id, rows in grouped.items():
        tokens = _name_tokens_for(db, [appearance, *rows])
        judgement = judge_person(
            new_key,
            appearance.facts,
            [(_appearance_key(row), row.facts) for row in rows],
            thresholds,
            rejected,
            tokens,
        )
        judgements.append((person_id, judgement, rows))
    chosen, waiting = choose_person([item[1] for item in judgements])
    by_key = {id(item[1]): item for item in judgements}
    if chosen is not None:
        _record_link(db, appearance, by_key[id(chosen)], "auto_link", actor_id)
    for judgement in waiting:
        _record_queue(db, appearance, by_key[id(judgement)], actor_id)


def _record_link(db, appearance, item, kind: str, actor_id) -> None:
    _person_id, judgement, rows = item
    match = _find_row(rows, judgement.match_key)
    if match is None:
        return
    if appearance.person_id == match.person_id:
        return
    moved = [_move(appearance, match.person_id)]
    action = "resolution.auto_link" if kind == "auto_link" else "resolution.confirm"
    row = _new_decision(
        kind=kind,
        score=judgement.score,
        reasons=judgement.reasons,
        against=judgement.against,
        pair=[_pair_item(appearance), _pair_item(match)],
        moved=moved,
        left=appearance,
        right=match,
        actor_id=actor_id,
    )
    db.add(row)
    db.flush()
    _audit(db, actor_id, action, row, appearance.district_id)


def _record_queue(db, appearance, item, actor_id) -> None:
    _person_id, judgement, rows = item
    match = _find_row(rows, judgement.match_key)
    if match is None:
        return
    pair = [_pair_item(appearance), _pair_item(match)]
    if _pair_key(pair) in _open_queue_pairs(db):
        return
    row = _new_decision(
        kind="queue",
        score=judgement.score,
        reasons=judgement.reasons,
        against=judgement.against,
        pair=pair,
        moved=[],
        left=appearance,
        right=match,
        actor_id=actor_id,
    )
    db.add(row)
    db.flush()
    _audit(db, actor_id, "resolution.queue", row, appearance.district_id)


def _link_persons(db, user, first_id, second_id, *, kind: str, source) -> uuid.UUID:
    keep, drop = _older(db, first_id, second_id)
    if keep == drop:
        raise APIError(409, "already_same", "Those appearances are already one person.")
    moving = (
        db.query(Appearance)
        .filter(Appearance.person_id == drop, Appearance.status == "active")
        .all()
    )
    if not moving:
        raise APIError(409, "already_same", "Those appearances are already one person.")
    moved = [_move(row, keep) for row in moving]
    left = moving[0]
    right = (
        db.query(Appearance)
        .filter(Appearance.person_id == keep, Appearance.status == "active")
        .first()
    )
    pair = list(source.pair) if source is not None else [_pair_item(left)]
    if source is None and right is not None:
        pair = [_pair_item(left), _pair_item(right)]
    row = _new_decision(
        kind=kind,
        score=source.score if source is not None else None,
        reasons=list(source.reason_codes or []) if source is not None else [],
        against=list(source.against_codes or []) if source is not None else [],
        pair=pair,
        moved=moved,
        left=left,
        right=right,
        actor_id=user.id,
    )
    db.add(row)
    db.flush()
    action = "resolution.confirm" if kind == "confirm" else "resolution.merge"
    _audit(db, user.id, action, row, left.district_id)
    return keep


def _restore(db: Session, scope, decision: ResolutionDecision) -> list[dict]:
    restored = []
    for item in decision.moved or []:
        appearance = db.get(Appearance, uuid.UUID(item["appearance_id"]))
        if appearance is None:
            raise APIError(409, "cannot_undo", "That decision can no longer be undone.")
        if not _allowed(scope, appearance.district_id):
            raise APIError(403, "forbidden", "This link includes a district you cannot access.")
        if str(appearance.person_id) != item["to_person_id"]:
            raise APIError(409, "cannot_undo", "A later decision changed this link.")
        appearance.person_id = uuid.UUID(item["from_person_id"])
        restored.append(
            {
                "appearance_id": item["appearance_id"],
                "from_person_id": item["to_person_id"],
                "to_person_id": item["from_person_id"],
            }
        )
    if not restored:
        raise APIError(409, "cannot_undo", "That decision can no longer be undone.")
    return restored


def _open_queue(db, decision_id):
    decision = db.get(ResolutionDecision, decision_id)
    if decision is None or decision.kind != "queue":
        raise APIError(404, "not_found", "That queue item was not found.")
    if _pair_key(decision.pair) in _closed_pairs(db):
        raise APIError(409, "already_decided", "That queue item is already decided.")
    left = db.get(Appearance, decision.left_appearance_id)
    right = db.get(Appearance, decision.right_appearance_id)
    if left is None or right is None:
        raise APIError(404, "not_found", "That queue item was not found.")
    return decision, left, right


def _require_both_persons(db, user, left, right) -> None:
    _require_person(db, user, left.person_id)
    _require_person(db, user, right.person_id)


def _require_person(db, user, person_id) -> None:
    scope = _scope(db, user)
    if not _person_fully_visible(db, scope, person_id):
        raise APIError(403, "forbidden", "This link includes a district you cannot access.")


def _person_fully_visible(db, scope, person_id) -> bool:
    rows = (
        db.query(Appearance)
        .filter(Appearance.person_id == person_id, Appearance.status == "active")
        .all()
    )
    return bool(rows) and all(_allowed(scope, row.district_id) for row in rows)


def _scope(db: Session, user: User) -> set[uuid.UUID] | None:
    if user.role == "admin":
        return None
    if user.role == "officer":
        return {user.district_id} if user.district_id else set()
    return assigned_district_ids(db, user)


def _allowed(scope: set[uuid.UUID] | None, district_id: uuid.UUID) -> bool:
    return scope is None or district_id in scope


def _districts(db: Session) -> dict[uuid.UUID, District]:
    return {row.id: row for row in db.query(District).all()}


def _name_tokens_for(db: Session, rows: list[Appearance]) -> set[str]:
    districts = _districts(db)
    tokens: set[str] = set()
    for row in rows:
        district = districts.get(row.district_id)
        if district is None:
            continue
        for name in (district.name_en, district.name_te):
            for part in name.replace(",", " ").split():
                token = "".join(char for char in part.casefold() if char.isalnum())
                if token:
                    tokens.add(token)
    return tokens


def _appearance_key(row: Appearance) -> str:
    return f"{row.document_id}:{row.accused_path}"


def _find_row(rows: list[Appearance], key: str | None) -> Appearance | None:
    for row in rows:
        if _appearance_key(row) == key:
            return row
    return None


def _pair_item(row: Appearance) -> dict:
    return {"document_id": str(row.document_id), "accused_path": row.accused_path}


def _pair_key(pair) -> frozenset[str] | None:
    keys = [f"{item.get('document_id')}:{item.get('accused_path')}" for item in pair or []]
    keys = [key for key in keys if ":" in key and not key.endswith(":")]
    if len(keys) < 2:
        return None
    return frozenset(keys[:2])


def _move(appearance: Appearance, person_id: uuid.UUID) -> dict:
    previous = appearance.person_id
    appearance.person_id = person_id
    return {
        "appearance_id": str(appearance.id),
        "from_person_id": str(previous),
        "to_person_id": str(person_id),
    }


def _older(db: Session, first_id: uuid.UUID, second_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    first = db.get(Person, first_id)
    second = db.get(Person, second_id)
    if first is None or second is None:
        raise APIError(404, "not_found", "That person was not found.")
    if first.created_at <= second.created_at:
        return first.id, second.id
    return second.id, first.id


def _new_decision(**kwargs) -> ResolutionDecision:
    left = kwargs["left"]
    right = kwargs["right"]
    return ResolutionDecision(
        kind=kwargs["kind"],
        score=kwargs["score"],
        reason_codes=kwargs["reasons"],
        against_codes=kwargs["against"],
        pair=kwargs["pair"],
        moved=kwargs["moved"],
        left_appearance_id=left.id if left is not None else None,
        right_appearance_id=right.id if right is not None else None,
        actor_user_id=kwargs["actor_id"],
        reverses_id=kwargs.get("reverses_id"),
    )


def _audit(db, actor_id, action: str, decision: ResolutionDecision, district_id) -> None:
    detail = {
        "kind": decision.kind,
        "score": decision.score,
        "reason_codes": list(decision.reason_codes or []),
        "against_codes": list(decision.against_codes or []),
        "appearance_ids": [
            str(item)
            for item in (decision.left_appearance_id, decision.right_appearance_id)
            if item is not None
        ],
        "pair": decision.pair or [],
        "decision_id": str(decision.id),
    }
    record(
        db,
        actor_user_id=actor_id,
        action=action,
        entity_type="resolution_decision",
        entity_id=decision.id,
        district_id=district_id,
        detail=detail,
    )


def _rejected_keys(db: Session) -> set[frozenset[str]]:
    undone = {
        row.reverses_id
        for row in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "undo").all()
        if row.reverses_id is not None
    }
    keys = set()
    for row in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "reject").all():
        if row.id in undone:
            continue
        key = _pair_key(row.pair)
        if key is not None:
            keys.add(key)
    return keys


def _closed_pairs(db: Session) -> set[frozenset[str]]:
    keys = set()
    rows = (
        db.query(ResolutionDecision)
        .filter(ResolutionDecision.kind.in_(("confirm", "reject")))
        .all()
    )
    undone = {
        row.reverses_id
        for row in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "undo").all()
        if row.reverses_id is not None
    }
    for row in rows:
        if row.id in undone:
            continue
        key = _pair_key(row.pair)
        if key is not None:
            keys.add(key)
    return keys


def _open_queue_pairs(db: Session) -> set[frozenset[str]]:
    closed = _closed_pairs(db)
    keys = set()
    for row in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").all():
        key = _pair_key(row.pair)
        if key is not None and key not in closed:
            keys.add(key)
    return keys


def _already_undone(db: Session, decision_id: uuid.UUID) -> bool:
    return (
        db.query(ResolutionDecision)
        .filter(ResolutionDecision.reverses_id == decision_id)
        .first()
        is not None
    )


def _matches(rows: list[Appearance], needle: str) -> bool:
    from app.providers.transliterate import transliterate

    digits = "".join(char for char in needle if char.isdigit())
    latin, _machine = transliterate(needle)
    latin_needle = latin.casefold()
    for row in rows:
        facts = row.facts or {}
        for name in (facts.get("names") or []) + (facts.get("aliases") or []):
            text = str(name)
            if needle in text.casefold():
                return True
            converted, _flag = transliterate(text)
            if latin_needle and latin_needle in converted.casefold():
                return True
        for phone in facts.get("phones") or []:
            if digits and digits in "".join(char for char in str(phone) if char.isdigit()):
                return True
        for vehicle in facts.get("vehicles") or []:
            cleaned = "".join(char for char in str(vehicle).casefold() if char.isalnum())
            folded = "".join(char for char in needle if char.isalnum())
            if folded and folded in cleaned:
                return True
    return False


def _public_appearance(row: Appearance, districts, documents, cases) -> dict:
    document = documents.get(row.document_id)
    district = districts.get(row.district_id)
    case = None
    if document is not None and document.case_id:
        case = cases.get(document.case_id)
    return {
        "id": str(row.id),
        "document_id": str(row.document_id),
        "case_id": str(document.case_id) if document is not None and document.case_id else None,
        "fir_number": None if case is None else case.fir_number,
        "accused_path": row.accused_path,
        "district": district.name_en if district is not None else "",
        "facts": row.facts,
    }


def _side(row: Appearance, visible: bool, districts) -> dict:
    district = districts.get(row.district_id)
    name = district.name_en if district is not None else ""
    if not visible:
        return {"hidden": True, "district": name}
    return {
        "hidden": False,
        "id": str(row.id),
        "document_id": str(row.document_id),
        "accused_path": row.accused_path,
        "district": name,
        "facts": row.facts,
    }


def _visible_reasons(rows: list[Appearance]) -> list[dict]:
    reasons = []
    for index, left in enumerate(rows):
        for right in rows[index + 1 :]:
            pair_score = score_pair(left.facts, right.facts)
            if not pair_score.reasons and not pair_score.against:
                continue
            reasons.append(
                {
                    "left_id": str(left.id),
                    "right_id": str(right.id),
                    "score": pair_score.total,
                    "reasons_for": list(pair_score.reasons),
                    "reasons_against": list(pair_score.against),
                }
            )
    return reasons


def _person_decisions(db: Session, user: User, rows: list[Appearance]) -> list[dict]:
    ids = {row.id for row in rows}
    scope = _scope(db, user)
    found = []
    decisions = db.query(ResolutionDecision).order_by(ResolutionDecision.created_at.desc()).all()
    for decision in decisions:
        if decision.kind == "undo":
            continue
        involved = {decision.left_appearance_id, decision.right_appearance_id} & ids
        moved_ids = {uuid.UUID(item["appearance_id"]) for item in decision.moved or []}
        if not involved and not (moved_ids & ids):
            continue
        if decision.kind not in _UNDOABLE:
            continue
        if _already_undone(db, decision.id):
            continue
        can_undo = True
        if decision.kind == "reject":
            for appearance_id in (decision.left_appearance_id, decision.right_appearance_id):
                appearance = db.get(Appearance, appearance_id) if appearance_id else None
                if appearance is None or not _allowed(scope, appearance.district_id):
                    can_undo = False
        else:
            for item in decision.moved or []:
                appearance = db.get(Appearance, uuid.UUID(item["appearance_id"]))
                if appearance is None or not _allowed(scope, appearance.district_id):
                    can_undo = False
        score = decision.score
        if user.role == "officer" and score is not None and score < 0:
            score = None
        actor = db.get(User, decision.actor_user_id) if decision.actor_user_id else None
        found.append(
            {
                "id": str(decision.id),
                "kind": decision.kind,
                "score": score,
                "reason_codes": list(decision.reason_codes or []),
                "can_undo": can_undo,
                "left": _decision_side(db, decision.left_appearance_id, scope),
                "right": _decision_side(db, decision.right_appearance_id, scope),
                "created_at": None if decision.created_at is None else decision.created_at.isoformat(),
                "actor_name": "" if actor is None else actor.full_name,
            }
        )
    return found


def _decision_side(db: Session, appearance_id: uuid.UUID | None, scope) -> dict | None:
    if appearance_id is None:
        return None
    appearance = db.get(Appearance, appearance_id)
    if appearance is None or not _allowed(scope, appearance.district_id):
        return {"hidden": True}
    names = [str(name) for name in (appearance.facts or {}).get("names") or [] if name]
    return {"hidden": False, "name": names[0] if names else ""}
