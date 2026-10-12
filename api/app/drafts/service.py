"""Create, version, approve, and export chargesheet and diary drafts."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import ensure_role
from app.cases.service import overview, visible_case
from app.config import get_settings
from app.drafts.export import export_bytes
from app.drafts.fill import (
    build_blocks,
    carry_officer_blocks,
    draft_facts,
    input_hash,
    load_template,
)
from app.drafts.narrative import PROMPT_VERSION, narrative_claims
from app.errors import APIError
from app.models import CaseDraft, User
from app.providers.registry import resolve_providers
from app.statutes.service import get_sections

KINDS = ("chargesheet", "diary")


def list_drafts(db: Session, user: User, case_id: uuid.UUID, kind: str) -> dict:
    _kind(kind)
    case = visible_case(db, user, case_id)
    current = _current_hash(db, user, case_id, kind)
    rows = (
        db.query(CaseDraft)
        .filter(CaseDraft.case_id == case.id, CaseDraft.kind == kind)
        .order_by(CaseDraft.version.desc())
        .all()
    )
    return {
        "kind": kind,
        "current_hash": current,
        "can_approve": user.role in {"supervisor", "admin"},
        "versions": [_present(db, row, current) for row in rows],
    }


def create_draft(db: Session, user: User, case_id: uuid.UUID, kind: str, *, chat=None) -> dict:
    _kind(kind)
    case = visible_case(db, user, case_id)
    template = load_template(kind)
    body = overview(db, user, case_id)
    decisions = _accepted(db, user, case_id) if kind == "chargesheet" else []
    facts = draft_facts(body)
    previous = _latest(db, case.id, kind)
    provider, model, complete = _provider(chat)
    narrative: list[dict] = []
    dropped: list[dict] = []
    if kind == "chargesheet":
        narrative, dropped, _prompt, _output = narrative_claims(
            facts, provider=provider, chat=None if provider == "mock" and chat is None else complete
        )
    blocks, checks = build_blocks(body, decisions, template, narrative)
    action = "drafts.create"
    if previous is not None:
        blocks = carry_officer_blocks(blocks, previous.blocks, facts)
        action = "drafts.regenerate"
    row = _insert(
        db,
        case_id=case.id,
        kind=kind,
        template=template,
        facts=facts,
        decisions=decisions,
        blocks=blocks,
        checks=checks,
        dropped=dropped,
        provider=provider,
        model=model,
        author=user,
        supersedes=None if previous is None else previous.id,
    )
    _audit(db, user, case, action, row)
    db.commit()
    return list_drafts(db, user, case_id, kind)


def edit_block(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    block_id: str,
    text: str,
) -> dict:
    case = visible_case(db, user, case_id)
    source = _owned(db, case.id, draft_id)
    blocks = [dict(block) for block in source.blocks]
    found = False
    for block in blocks:
        if block["id"] != block_id:
            continue
        found = True
        if block.get("origin") not in {"officer-edited", "officer"}:
            block["generated_text"] = block.get("text") or ""
        block["text"] = text.strip()
        block["origin"] = "officer-edited"
        block["blank"] = not block["text"]
        block["edited_by"] = str(user.id)
        block["edited_at"] = datetime.now(UTC).isoformat()
        break
    if not found:
        raise APIError(404, "not_found", "That block was not found.")
    row = _copy(db, source, blocks, user)
    _audit(db, user, case, "drafts.edit", row)
    db.commit()
    return list_drafts(db, user, case_id, source.kind)


def add_diary_entry(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    entry_date: str,
    text: str,
) -> dict:
    case = visible_case(db, user, case_id)
    source = _owned(db, case.id, draft_id)
    if source.kind != "diary":
        raise APIError(400, "validation", "Entries belong on the case diary.")
    when = entry_date.strip()
    body = text.strip()
    if not when or not body:
        raise APIError(400, "validation", "An entry needs a date and text.")
    blocks = [dict(block) for block in source.blocks]
    blocks.append(
        {
            "id": f"officer-{uuid.uuid4()}",
            "origin": "officer",
            "required": False,
            "blank": False,
            "unresolved": False,
            "text": f"{when}\n{body}",
            "generated_text": "",
            "values": [],
            "fact_ids": [],
            "recheck": False,
            "instruction": None,
            "edited_by": str(user.id),
            "edited_at": datetime.now(UTC).isoformat(),
        }
    )
    row = _copy(db, source, blocks, user)
    _audit(db, user, case, "drafts.edit", row)
    db.commit()
    return list_drafts(db, user, case_id, "diary")


def approve_draft(db: Session, user: User, case_id: uuid.UUID, draft_id: uuid.UUID) -> dict:
    ensure_role(user, "supervisor", "admin")
    case = visible_case(db, user, case_id)
    row = _owned(db, case.id, draft_id)
    current = _current_hash(db, user, case_id, row.kind)
    if row.input_hash != current:
        raise APIError(409, "out_of_date", "Regenerate this version before approval.")
    if row.status == "approved":
        raise APIError(409, "already_approved", "That version is already approved.")
    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.now(UTC)
    _audit(db, user, case, "drafts.approve", row)
    db.commit()
    return list_drafts(db, user, case_id, row.kind)


def reopen_draft(db: Session, user: User, case_id: uuid.UUID, draft_id: uuid.UUID) -> dict:
    case = visible_case(db, user, case_id)
    source = _owned(db, case.id, draft_id)
    if source.status != "approved":
        raise APIError(409, "not_approved", "Only an approved version can be reopened.")
    row = _copy(db, source, [dict(block) for block in source.blocks], user)
    _audit(db, user, case, "drafts.reopen", row)
    db.commit()
    return list_drafts(db, user, case_id, source.kind)


def export_draft(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    draft_id: uuid.UUID,
    file_format: str,
) -> tuple[bytes, str, str]:
    if file_format not in {"docx", "pdf"}:
        raise APIError(400, "validation", "Choose a Word or PDF export.")
    case = visible_case(db, user, case_id)
    row = _owned(db, case.id, draft_id)
    current = _current_hash(db, user, case_id, row.kind)
    presented = _present(db, row, current)
    payload, media, filename = export_bytes(presented, file_format)
    _audit(db, user, case, "drafts.export", row, file_format=file_format)
    db.commit()
    return payload, media, filename


def _accepted(db: Session, user: User, case_id: uuid.UUID) -> list[dict]:
    return list(get_sections(db, user, case_id).get("decided") or [])


def _current_hash(db: Session, user: User, case_id: uuid.UUID, kind: str) -> str:
    body = overview(db, user, case_id)
    decisions = _accepted(db, user, case_id) if kind == "chargesheet" else []
    return input_hash(draft_facts(body), decisions, load_template(kind))


def _provider(chat):
    settings = get_settings()
    resolved = resolve_providers(settings)
    if chat is not None:
        provider = "sarvam" if resolved.llm == "sarvam" else resolved.llm
        model = settings.sarvam_llm_model if provider == "sarvam" else settings.mock_llm_model
        return provider, model or "", chat
    provider = resolved.llm
    model = settings.sarvam_llm_model if provider == "sarvam" else settings.mock_llm_model
    complete = None if provider == "mock" else resolved.providers.llm.complete
    return provider, model or "", complete


def _insert(
    db,
    *,
    case_id,
    kind,
    template,
    facts,
    decisions,
    blocks,
    checks,
    dropped,
    provider,
    model,
    author,
    supersedes,
):
    version = _next_version(db, case_id, kind)
    row = CaseDraft(
        case_id=case_id,
        kind=kind,
        version=version,
        template_id=template["id"],
        template_version=template["version"],
        input_hash=input_hash(facts, decisions, template),
        input_facts=facts,
        blocks=blocks,
        checklist=checks,
        dropped=dropped,
        provider=provider,
        model_name=model,
        prompt_version=PROMPT_VERSION if kind == "chargesheet" else "",
        status="draft",
        created_by=author.id,
        supersedes_id=supersedes,
    )
    db.add(row)
    db.flush()
    return row


def _copy(db: Session, source: CaseDraft, blocks: list[dict], author: User) -> CaseDraft:
    version = _next_version(db, source.case_id, source.kind)
    row = CaseDraft(
        case_id=source.case_id,
        kind=source.kind,
        version=version,
        template_id=source.template_id,
        template_version=source.template_version,
        input_hash=source.input_hash,
        input_facts=source.input_facts,
        blocks=blocks,
        checklist=source.checklist,
        dropped=source.dropped,
        provider=source.provider,
        model_name=source.model_name,
        prompt_version=source.prompt_version,
        status="draft",
        created_by=author.id,
        supersedes_id=source.id,
    )
    db.add(row)
    db.flush()
    return row


def _present(db: Session, row: CaseDraft, current: str) -> dict:
    stale = row.input_hash != current
    if stale:
        display = "out_of_date"
    elif row.status == "approved":
        display = "approved"
    else:
        display = "draft"
    approver = db.get(User, row.approved_by) if row.approved_by else None
    author = db.get(User, row.created_by)
    return {
        "id": str(row.id),
        "kind": row.kind,
        "version": row.version,
        "template_id": row.template_id,
        "template_version": row.template_version,
        "status": row.status,
        "display_status": display,
        "stale": stale,
        "blocks": row.blocks,
        "checklist": row.checklist,
        "dropped": row.dropped,
        "provider": row.provider,
        "created_by": "" if author is None else author.full_name,
        "created_at": row.created_at,
        "approved_by": None if approver is None else approver.full_name,
        "approved_at": row.approved_at,
        "supersedes_id": None if row.supersedes_id is None else str(row.supersedes_id),
    }


def _latest(db: Session, case_id, kind: str) -> CaseDraft | None:
    return (
        db.query(CaseDraft)
        .filter(CaseDraft.case_id == case_id, CaseDraft.kind == kind)
        .order_by(CaseDraft.version.desc())
        .first()
    )


def _owned(db: Session, case_id, draft_id: uuid.UUID) -> CaseDraft:
    row = db.get(CaseDraft, draft_id)
    if row is None or row.case_id != case_id:
        raise APIError(404, "not_found", "That draft was not found.")
    return row


def _next_version(db: Session, case_id, kind: str) -> int:
    latest = _latest(db, case_id, kind)
    return 1 if latest is None else latest.version + 1


def _kind(kind: str) -> None:
    if kind not in KINDS:
        raise APIError(400, "validation", "Choose a chargesheet or a diary.")


def _audit(db, user: User, case, action: str, row: CaseDraft, file_format: str | None = None):
    detail = {
        "case_id": str(case.id),
        "draft_id": str(row.id),
        "version": row.version,
        "kind": row.kind,
    }
    if file_format:
        detail["format"] = file_format
    record(
        db,
        actor_user_id=user.id,
        action=action,
        entity_type="case_draft",
        entity_id=row.id,
        district_id=case.district_id,
        detail=detail,
    )
