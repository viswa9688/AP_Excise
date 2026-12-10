"""Merge the append-only correction log onto the latest extract step.

The extract step's raw output is never written.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.audit.service import record
from app.errors import APIError
from app.models import Document, DocumentStep, FieldCorrection, User

_ROW_LEAVES = {
    "accused": (
        "name",
        "father_name",
        "age",
        "address",
        "phone",
        "gender",
        "caste",
        "occupation",
        "arrest_status",
    ),
    "vehicles": ("registration_number", "type"),
    "seizures": ("item", "quantity", "unit"),
}
_LIST_GROUPS = frozenset(_ROW_LEAVES)
_AUDIT_ACTIONS = {
    "correct": "review.correct",
    "confirm": "review.confirm",
    "revert": "review.revert",
    "add": "review.add",
    "remove": "review.remove",
}


def review_view(db: Session, document: Document) -> dict:
    built = _build(db, document)
    return built


def reviewed_record(db: Session, document: Document) -> dict:
    built = _build(db, document)
    return {
        "document_id": built["document_id"],
        "review_status": built["review_status"],
        "review_revision": built["review_revision"],
        "reviewed_by": built["reviewed_by"],
        "reviewed_at": built["reviewed_at"],
        "fields": [
            {
                "path": field["path"],
                "current_value": field["current_value"],
                "origin": field["origin"],
                "ai_value": field["ai_value"],
                "source": {
                    "quote": field["source_quote"],
                    "start_offset": field["start_offset"],
                    "end_offset": field["end_offset"],
                    "page": field["page"],
                    "box": field["box"],
                },
            }
            for field in built["fields"]
        ],
        "dropped": built["dropped"],
    }


def correct_field(
    db: Session,
    user: User,
    document: Document,
    *,
    path: str,
    value: str,
    reason: str | None,
    expected_revision: int,
) -> dict:
    _begin_edit(document, expected_revision)
    built = _build(db, document)
    if not _can_correct(path, built):
        raise APIError(400, "unknown_field", "That field is not on this document.")
    if _is_removed(path, built["fields"]):
        raise APIError(400, "unknown_field", "Restore the row before changing it.")
    cleaned = value.strip()
    if not cleaned:
        raise APIError(400, "unknown_field", "Enter a value.")
    ai_value = _ai_value(path, built)
    row = _append(
        db,
        document,
        user,
        path=path,
        kind="correct",
        original_value=ai_value,
        corrected_value=cleaned,
        reason=_clean_reason(reason),
    )
    _finish(db, user, document, row, "correct")
    return review_view(db, document)


def confirm_field(
    db: Session,
    user: User,
    document: Document,
    *,
    path: str,
    expected_revision: int,
) -> dict:
    _begin_edit(document, expected_revision)
    built = _build(db, document)
    field = _active_field(path, built["fields"])
    if field is None:
        raise APIError(400, "unknown_field", "That field is not on this document.")
    row = _append(
        db,
        document,
        user,
        path=path,
        kind="confirm",
        original_value=field["ai_value"],
        corrected_value=field["current_value"],
    )
    _finish(db, user, document, row, "confirm")
    return review_view(db, document)


def revert_field(
    db: Session,
    user: User,
    document: Document,
    *,
    path: str,
    expected_revision: int,
) -> dict:
    _begin_edit(document, expected_revision)
    if _latest_effect(db, document.id, path) is None:
        raise APIError(409, "nothing_to_revert", "There is nothing to revert.")
    row = _append(db, document, user, path=path, kind="revert")
    _finish(db, user, document, row, "revert")
    return review_view(db, document)


def add_row(
    db: Session,
    user: User,
    document: Document,
    *,
    group: str,
    values: dict[str, str],
    aliases: list[str],
    sources: dict,
    reason: str | None,
    expected_revision: int,
) -> dict:
    _begin_edit(document, expected_revision)
    if group not in _ROW_LEAVES:
        raise APIError(400, "invalid_row", "Choose accused, a vehicle, or a seizure.")
    leaves = _ROW_LEAVES[group]
    cleaned = {key: values.get(key, "").strip() for key in leaves if values.get(key, "").strip()}
    alias_values = [item.strip() for item in aliases if item and item.strip()]
    if not cleaned and not alias_values:
        raise APIError(400, "invalid_row", "Enter at least one value.")
    unknown = [key for key in values if key not in leaves and values.get(key, "").strip()]
    if unknown:
        raise APIError(400, "invalid_row", "That value does not belong on this row.")
    built = _build(db, document)
    text = built["ocr_text"]
    index = _next_index(group, built, _log(db, document.id))
    prefix = f"{group}.{index}"
    note = _clean_reason(reason)
    created: list[FieldCorrection] = []
    for leaf, item in cleaned.items():
        start, end, quote = _source_for(text, sources.get(leaf))
        created.append(
            _append(
                db,
                document,
                user,
                path=f"{prefix}.{leaf}",
                kind="add",
                corrected_value=item,
                reason=note,
                source_start=start,
                source_end=end,
                source_text=quote,
            )
        )
    for alias_index, alias in enumerate(alias_values):
        start, end, quote = _source_for(text, sources.get(f"aliases.{alias_index}"))
        created.append(
            _append(
                db,
                document,
                user,
                path=f"{prefix}.aliases.{alias_index}",
                kind="add",
                corrected_value=alias,
                reason=note,
                source_start=start,
                source_end=end,
                source_text=quote,
            )
        )
    _finish(db, user, document, created[0], "add", path=prefix)
    return review_view(db, document)


def remove_row(
    db: Session,
    user: User,
    document: Document,
    *,
    path: str,
    reason: str | None,
    expected_revision: int,
) -> dict:
    _begin_edit(document, expected_revision)
    prefix = _row_prefix(path)
    if prefix is None or prefix.split(".", 1)[0] not in _LIST_GROUPS:
        raise APIError(400, "invalid_row", "Choose a row to remove.")
    built = _build(db, document)
    if not any(_under(field["path"], prefix) for field in built["fields"]):
        raise APIError(400, "unknown_field", "That row is not on this document.")
    if all(
        field["review_state"] == "removed"
        for field in built["fields"]
        if _under(field["path"], prefix)
    ):
        raise APIError(409, "nothing_to_revert", "That row is already removed.")
    row = _append(
        db,
        document,
        user,
        path=prefix,
        kind="remove",
        reason=_clean_reason(reason),
    )
    _finish(db, user, document, row, "remove")
    return review_view(db, document)


def complete_review(
    db: Session,
    user: User,
    document: Document,
    *,
    expected_revision: int,
) -> dict:
    _require_done(document)
    if document.review_status == "reviewed":
        raise APIError(409, "review_closed", "This document is already reviewed.")
    _check_revision(document, expected_revision)
    document.review_status = "reviewed"
    document.reviewed_by = user.id
    document.reviewed_at = datetime.now(UTC)
    document.review_revision += 1
    _audit(db, user, document, "review.complete", path=None, correction_id=None, kind=None)
    db.commit()
    return review_view(db, document)


def reopen_review(
    db: Session,
    user: User,
    document: Document,
    *,
    expected_revision: int,
) -> dict:
    _require_done(document)
    if document.review_status != "reviewed":
        raise APIError(409, "not_reviewed", "This document is not marked reviewed.")
    _check_revision(document, expected_revision)
    document.review_status = "in_review"
    document.reviewed_by = None
    document.reviewed_at = None
    document.review_revision += 1
    _audit(db, user, document, "review.reopen", path=None, correction_id=None, kind=None)
    from app.resolve.service import mark_provisional

    mark_provisional(db, document.id)
    db.commit()
    return review_view(db, document)


def _build(db: Session, document: Document) -> dict:
    extract = _latest_step(db, document.id, "extract")
    if extract is None or not isinstance(extract.raw_output, dict):
        raise APIError(409, "not_ready", "This document is not ready to review.")
    ocr = _latest_step(db, document.id, "ocr")
    ocr_raw = ocr.raw_output if ocr is not None and isinstance(ocr.raw_output, dict) else {}
    ocr_text = ocr.plain_text or "" if ocr is not None else ""
    states = _ai_states(extract.raw_output)
    for effect in _active_effects(_log(db, document.id)):
        _apply(states, effect)
    fields = [_present(path, state) for path, state in sorted(states.items())]
    pages = ocr_raw.get("pages") if isinstance(ocr_raw.get("pages"), list) else []
    dropped = extract.raw_output.get("dropped")
    return {
        "document_id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "review_status": document.review_status,
        "review_revision": document.review_revision,
        "reviewed_by": document.reviewed_by,
        "reviewed_at": document.reviewed_at,
        "highlight_mode": _highlight_mode(ocr_raw, fields),
        "ocr_text": ocr_text,
        "pages": pages,
        "fields": fields,
        "dropped": dropped if isinstance(dropped, list) else [],
    }


def _ai_states(raw: dict) -> dict[str, dict]:
    states: dict[str, dict] = {}
    fields = raw.get("fields")
    if not isinstance(fields, list):
        return states
    for item in fields:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            continue
        value = item.get("value")
        text = value if isinstance(value, str) else None
        states[item["path"]] = {
            "ai_value": text,
            "current_value": text,
            "origin": "ai",
            "review_state": "not_reviewed",
            "confidence": _number(item.get("confidence")),
            "validation": _text(item.get("validation")),
            "validation_note": _text(item.get("validation_note")),
            "source_quote": _text(item.get("source")),
            "start_offset": _int_or_none(item.get("start_offset")),
            "end_offset": _int_or_none(item.get("end_offset")),
            "page": _int_or_none(item.get("page")),
            "box": item.get("box"),
        }
    return states


def _apply(states: dict[str, dict], effect: FieldCorrection) -> None:
    if effect.kind == "remove":
        for path, state in states.items():
            if _under(path, effect.path):
                state["current_value"] = None
                state["origin"] = "removed"
                state["review_state"] = "removed"
        return
    state = states.get(effect.path)
    if state is None:
        state = _blank(effect.path)
        states[effect.path] = state
    if effect.kind == "confirm":
        state["review_state"] = "confirmed"
        return
    state["current_value"] = effect.corrected_value
    if effect.kind == "add":
        state["origin"] = "manual"
        state["review_state"] = "added"
    else:
        state["origin"] = "correction"
        state["review_state"] = "corrected"
    if effect.source_text:
        state["source_quote"] = effect.source_text
        state["start_offset"] = effect.source_start
        state["end_offset"] = effect.source_end
        state["page"] = None
        state["box"] = None


def _blank(path: str) -> dict:
    return {
        "ai_value": None,
        "current_value": None,
        "origin": "manual",
        "review_state": "added",
        "confidence": None,
        "validation": None,
        "validation_note": None,
        "source_quote": None,
        "start_offset": None,
        "end_offset": None,
        "page": None,
        "box": None,
        "path_hint": path,
    }


def _present(path: str, state: dict) -> dict:
    low = isinstance(state["confidence"], int | float) and state["confidence"] < 0.5
    flagged = state["validation"] == "flagged"
    return {
        "path": path,
        "group": _group(path),
        "row_path": _row_prefix(path),
        "current_value": state["current_value"],
        "ai_value": state["ai_value"],
        "origin": state["origin"],
        "review_state": state["review_state"],
        "confidence": state["confidence"],
        "validation": state["validation"],
        "validation_note": state["validation_note"],
        "source_quote": state["source_quote"],
        "start_offset": state["start_offset"],
        "end_offset": state["end_offset"],
        "page": state["page"],
        "box": state["box"],
        "low_confidence": low,
        "flagged": flagged,
        "needs_attention": state["review_state"] == "not_reviewed",
    }


def _active_effects(rows: list[FieldCorrection]) -> list[FieldCorrection]:
    stacks: dict[str, list[FieldCorrection]] = {}
    for row in rows:
        if row.kind == "revert":
            stack = stacks.get(row.path)
            if stack:
                stack.pop()
            continue
        stacks.setdefault(row.path, []).append(row)
    chosen = [item for stack in stacks.values() for item in stack]
    chosen.sort(key=lambda item: (item.created_at, str(item.id)))
    return chosen


def _log(db: Session, document_id: uuid.UUID) -> list[FieldCorrection]:
    return (
        db.query(FieldCorrection)
        .filter(FieldCorrection.document_id == document_id)
        .order_by(FieldCorrection.created_at, FieldCorrection.id)
        .all()
    )


def _latest_effect(db: Session, document_id: uuid.UUID, path: str) -> FieldCorrection | None:
    stack: list[FieldCorrection] = []
    for row in _log(db, document_id):
        if row.path != path:
            continue
        if row.kind == "revert":
            if stack:
                stack.pop()
            continue
        stack.append(row)
    return stack[-1] if stack else None


def _latest_step(db: Session, document_id: uuid.UUID, step: str) -> DocumentStep | None:
    return (
        db.query(DocumentStep)
        .filter(
            DocumentStep.document_id == document_id,
            DocumentStep.step == step,
            DocumentStep.status == "done",
        )
        .order_by(DocumentStep.attempt_number.desc())
        .first()
    )


def _highlight_mode(ocr_raw: dict, fields: list[dict]) -> str:
    drawable = any(_four(field.get("box")) for field in fields)
    if ocr_raw.get("positions") == "boxes" and drawable:
        return "boxes"
    pages = ocr_raw.get("pages")
    if isinstance(pages, list) and pages:
        return "page_text"
    return "text"


def _four(box: object) -> bool:
    return (
        isinstance(box, list)
        and len(box) == 4
        and all(isinstance(item, int | float) for item in box)
    )


def _can_correct(path: str, built: dict) -> bool:
    if any(field["path"] == path for field in built["fields"]):
        return True
    if any(isinstance(item, dict) and item.get("path") == path for item in built["dropped"]):
        return True
    return _missing_leaf(path, built["fields"])


def _missing_leaf(path: str, fields: list[dict]) -> bool:
    parts = path.split(".")
    if len(parts) != 3 or parts[0] not in _ROW_LEAVES or not parts[1].isdigit():
        return False
    if parts[2] not in _ROW_LEAVES[parts[0]]:
        return False
    prefix = f"{parts[0]}.{parts[1]}"
    return any(
        _under(field["path"], prefix) and field["review_state"] != "removed" for field in fields
    )


def _is_removed(path: str, fields: list[dict]) -> bool:
    for field in fields:
        if field["path"] == path:
            return field["review_state"] == "removed"
    return False


def _active_field(path: str, fields: list[dict]) -> dict | None:
    for field in fields:
        if field["path"] == path and field["review_state"] != "removed":
            return field
    return None


def _ai_value(path: str, built: dict) -> str | None:
    for field in built["fields"]:
        if field["path"] == path:
            return field["ai_value"]
    return None


def _next_index(group: str, built: dict, rows: list[FieldCorrection]) -> int:
    found: list[int] = []
    paths = [field["path"] for field in built["fields"]]
    paths.extend(row.path for row in rows if row.kind == "add")
    for path in paths:
        parts = path.split(".")
        if len(parts) >= 2 and parts[0] == group and parts[1].isdigit():
            found.append(int(parts[1]))
    return max(found) + 1 if found else 0


def _group(path: str) -> str:
    head = path.split(".", 1)[0]
    if head in _LIST_GROUPS or head == "sections":
        return head
    if head == "complainant":
        return "officer"
    return "case"


def _row_prefix(path: str) -> str | None:
    parts = path.split(".")
    if len(parts) >= 2 and parts[0] in {*_LIST_GROUPS, "sections"} and parts[1].isdigit():
        return f"{parts[0]}.{parts[1]}"
    return None


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}.")


def _source_for(text: str, source: object) -> tuple[int | None, int | None, str | None]:
    if source is None:
        return None, None, None
    start = getattr(source, "start", None)
    end = getattr(source, "end", None)
    if not isinstance(start, int) or not isinstance(end, int):
        raise APIError(400, "invalid_source", "Select words from the document text.")
    if start < 0 or end < start or end > len(text):
        raise APIError(400, "invalid_source", "Select words from the document text.")
    quote = text[start:end]
    if not quote.strip():
        raise APIError(400, "invalid_source", "Select words from the document text.")
    return start, end, quote


def _append(
    db: Session,
    document: Document,
    user: User,
    *,
    path: str,
    kind: str,
    original_value: str | None = None,
    corrected_value: str | None = None,
    reason: str | None = None,
    source_start: int | None = None,
    source_end: int | None = None,
    source_text: str | None = None,
) -> FieldCorrection:
    row = FieldCorrection(
        document_id=document.id,
        path=path,
        kind=kind,
        original_value=original_value,
        corrected_value=corrected_value,
        reason=reason,
        source_start=source_start,
        source_end=source_end,
        source_text=source_text,
        actor_user_id=user.id,
    )
    db.add(row)
    db.flush()
    return row


def _finish(
    db: Session,
    user: User,
    document: Document,
    row: FieldCorrection,
    kind: str,
    path: str | None = None,
) -> None:
    _audit(
        db,
        user,
        document,
        _AUDIT_ACTIONS[kind],
        path=path if path is not None else row.path,
        correction_id=row.id,
        kind=kind,
    )
    db.commit()


def _begin_edit(document: Document, expected_revision: int) -> None:
    _require_done(document)
    if document.review_status == "reviewed":
        raise APIError(409, "review_closed", "Reopen the document before changing it.")
    _check_revision(document, expected_revision)
    if document.review_status == "open":
        document.review_status = "in_review"
    document.review_revision += 1


def _require_done(document: Document) -> None:
    if document.processing_status != "done":
        raise APIError(409, "not_ready", "This document is not ready to review.")


def _check_revision(document: Document, expected_revision: int) -> None:
    if document.review_revision != expected_revision:
        raise APIError(
            409,
            "review_conflict",
            "Someone else saved this document. Reload it and try again.",
        )


def _audit(
    db: Session,
    user: User,
    document: Document,
    action: str,
    *,
    path: str | None,
    correction_id: uuid.UUID | None,
    kind: str | None,
) -> None:
    detail: dict = {
        "review_revision": document.review_revision,
        "review_status": document.review_status,
    }
    if path is not None:
        detail["path"] = path
    if correction_id is not None:
        detail["correction_id"] = str(correction_id)
    if kind is not None:
        detail["kind"] = kind
    record(
        db,
        actor_user_id=user.id,
        action=action,
        entity_type="document",
        entity_id=document.id,
        district_id=document.district_id,
        detail=detail,
    )


def _clean_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    cleaned = reason.strip()
    return cleaned or None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value
