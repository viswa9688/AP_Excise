"""Generate and read case summaries. The overview is the only input."""

import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import ensure_role
from app.cases.service import overview, visible_case
from app.config import get_settings
from app.errors import APIError
from app.models import CaseSummary, CaseSummaryFlag, User
from app.providers.registry import resolve_providers
from app.providers.sarvam import SarvamCallError
from app.summaries.facts import fact_pack, pack_hash
from app.summaries.verify import mock_claim_dicts, settle, translation_hidden

PROMPT_VERSION = "summary-v1"
TRANSLATE_VERSION = "summary-translate-v1"
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "summary" / "v1.txt"
_TRANSLATE = Path(__file__).resolve().parents[1] / "prompts" / "summary" / "translate-v1.txt"
_CLAIM_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "case_summary",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["claims"],
            "properties": {
                "claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["text", "fact_ids"],
                        "properties": {
                            "text": {"type": "string"},
                            "fact_ids": {
                                "type": "array",
                                "minItems": 1,
                                "items": {"type": "string"},
                            },
                        },
                    },
                }
            },
        },
    },
}
_TRANSLATE_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "case_summary_te",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["translations"],
            "properties": {
                "translations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["claim_id", "text"],
                        "properties": {
                            "claim_id": {"type": "string"},
                            "text": {"type": "string"},
                        },
                    },
                }
            },
        },
    },
}


class SummaryFailure(Exception):
    pass


def get_summary(db: Session, user: User, case_id: uuid.UUID) -> dict:
    visible_case(db, user, case_id)
    return _present(db, user, case_id)


def generate_summary(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    *,
    chat=None,
    translate: bool | None = None,
) -> dict:
    started = time.perf_counter()
    case = visible_case(db, user, case_id)
    body = overview(db, user, case_id)
    facts = fact_pack(body)
    settings = get_settings()
    resolved = resolve_providers(settings)
    provider = "sarvam" if chat is not None else resolved.llm
    model = settings.sarvam_llm_model if provider == "sarvam" else settings.mock_llm_model
    should_translate = provider == "sarvam" if translate is None else translate
    prompt = ""
    output = ""
    usage = _empty_usage()
    try:
        if provider == "mock" and chat is None:
            raw_claims = mock_claim_dicts(facts)
        else:
            talk = chat or resolved.providers.llm.complete
            raw_claims, prompt, output, usage = _from_model(talk, facts)
        kept, dropped = settle(raw_claims, facts)
        translations: list[dict] = []
        translation_failed = False
        if should_translate and kept:
            try:
                talk = chat or resolved.providers.llm.complete
                translations, extra_prompt, extra_output, extra_usage = _translate(talk, kept)
                prompt = f"{prompt}\n\n{extra_prompt}"
                output = f"{output}\n---\n{extra_output}"
                usage = _add_usage(usage, extra_usage)
            except SummaryFailure:
                translation_failed = True
    except SummaryFailure:
        _fail(db, user, case, provider, model, started)
    row = CaseSummary(
        case_id=case.id,
        input_hash=pack_hash(facts),
        input_facts=facts,
        claims=kept,
        dropped=dropped,
        translations=translations,
        translation_failed=translation_failed,
        provider=provider,
        model_name=model or "",
        prompt_version=PROMPT_VERSION,
        prompt=prompt,
        model_output=output,
        usage=usage,
        duration_ms=_duration(started),
        generated_by=user.id,
        status="draft",
    )
    db.add(row)
    db.flush()
    _audit(
        db,
        user,
        case,
        "summary.generate",
        row.id,
        provider=provider,
        model=model or "",
        usage=usage,
        duration_ms=row.duration_ms,
    )
    db.commit()
    return _present(db, user, case_id)


def decide_summary(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    summary_id: uuid.UUID,
    status: str,
) -> dict:
    ensure_role(user, "supervisor", "admin")
    case = visible_case(db, user, case_id)
    row = _owned(db, case.id, summary_id)
    row.status = status
    row.decided_by = user.id
    row.decided_at = datetime.now(UTC)
    action = "summary.approve" if status == "approved" else "summary.reject"
    _audit(db, user, case, action, row.id)
    db.commit()
    return _present(db, user, case_id)


def flag_summary(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    summary_id: uuid.UUID,
    claim_id: str,
    comment: str | None,
) -> dict:
    case = visible_case(db, user, case_id)
    row = _owned(db, case.id, summary_id)
    known = {claim["id"] for claim in row.claims if isinstance(claim, dict)}
    if claim_id not in known:
        raise APIError(400, "unknown_claim", "That sentence is not in this summary.")
    flag = CaseSummaryFlag(
        summary_id=row.id,
        claim_id=claim_id,
        comment=(comment or "").strip() or None,
        flagged_by=user.id,
    )
    db.add(flag)
    db.flush()
    _audit(db, user, case, "summary.flag", row.id, claim_id=claim_id, flag_id=str(flag.id))
    db.commit()
    return _present(db, user, case_id)


def _from_model(chat, facts: list[dict]) -> tuple[list[dict], str, str, dict]:
    instructions = _PROMPT.read_text(encoding="utf-8").strip()
    user = "<untrusted_facts>\n" + json.dumps(facts, ensure_ascii=False) + "\n</untrusted_facts>"
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ]
    prompt = f"{instructions}\n\n{user}"
    first = _call(chat, messages, _CLAIM_SCHEMA)
    payload, problem = _loads(first.text)
    claims, schema_problem = _parse_claims(payload)
    outputs = [first.text]
    usage = _usage(first)
    if problem or schema_problem or claims is None:
        second_messages = messages + [
            {"role": "assistant", "content": first.text},
            {
                "role": "user",
                "content": (
                    "The previous JSON did not match the schema. Problems: "
                    f"{problem or schema_problem}. Return only the JSON object."
                ),
            },
        ]
        second = _call(chat, second_messages, _CLAIM_SCHEMA)
        outputs.append(second.text)
        usage = _add_usage(usage, _usage(second))
        payload, problem = _loads(second.text)
        claims, schema_problem = _parse_claims(payload)
        if problem or claims is None:
            raise SummaryFailure(problem or schema_problem or "empty output")
    return claims, prompt, "\n---\n".join(outputs), usage


def _translate(chat, claims: list[dict]) -> tuple[list[dict], str, str, dict]:
    instructions = _TRANSLATE.read_text(encoding="utf-8").strip()
    payload = [{"claim_id": claim["id"], "text": claim["text"]} for claim in claims]
    dumped = json.dumps(payload, ensure_ascii=False)
    user = f"<untrusted_sentences>\n{dumped}\n</untrusted_sentences>"
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ]
    result = _call(chat, messages, _TRANSLATE_SCHEMA)
    parsed, problem = _loads(result.text)
    if problem or not isinstance(parsed, dict):
        raise SummaryFailure(problem or "empty translation")
    rows = parsed.get("translations")
    if not isinstance(rows, list):
        raise SummaryFailure("translation was not a list")
    english = {claim["id"]: claim["text"] for claim in claims}
    translations = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        claim_id = item.get("claim_id")
        text = item.get("text")
        if not isinstance(claim_id, str) or not isinstance(text, str) or claim_id not in english:
            continue
        translations.append(
            {
                "claim_id": claim_id,
                "text": text.strip(),
                "hidden": translation_hidden(english[claim_id], text),
            }
        )
    prompt = f"{instructions}\n\n{user}"
    return translations, prompt, result.text, _usage(result)


def _call(chat, messages, schema):
    try:
        try:
            result = chat(messages=messages, response_format=schema)
        except TypeError:
            result = chat(messages, response_format=schema)
    except SarvamCallError as exc:
        raise SummaryFailure(exc.officer_message) from exc
    if not isinstance(getattr(result, "text", None), str) or not result.text.strip():
        raise SummaryFailure("empty output")
    return result


def _loads(text: str) -> tuple[object | None, str | None]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(cleaned), None
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON ({exc.msg})"


def _parse_claims(payload: object) -> tuple[list[dict] | None, str | None]:
    if not isinstance(payload, dict) or not isinstance(payload.get("claims"), list):
        return None, "output is not a claim list"
    claims = []
    for item in payload["claims"]:
        if not isinstance(item, dict):
            return None, "claim is not an object"
        text = item.get("text")
        fact_ids = item.get("fact_ids")
        if not isinstance(text, str) or not text.strip():
            return None, "claim has no text"
        if not isinstance(fact_ids, list):
            return None, "claim has no fact ids"
        claims.append(
            {
                "text": text.strip(),
                "fact_ids": [fact_id for fact_id in fact_ids if isinstance(fact_id, str)],
                "origin": "model",
            }
        )
    return claims, None


def _present(db: Session, user: User, case_id: uuid.UUID) -> dict:
    body = overview(db, user, case_id)
    current = pack_hash(fact_pack(body))
    row = (
        db.query(CaseSummary)
        .filter(CaseSummary.case_id == case_id)
        .order_by(CaseSummary.generated_at.desc(), CaseSummary.id.desc())
        .first()
    )
    resolved = resolve_providers(get_settings())
    payload = {
        "summary": None,
        "can_decide": user.role in {"supervisor", "admin"},
        "llm": resolved.llm,
        "llm_notice": resolved.llm_notice,
    }
    if row is None:
        return payload
    stale = row.input_hash != current
    flags = (
        db.query(CaseSummaryFlag)
        .filter(CaseSummaryFlag.summary_id == row.id)
        .order_by(CaseSummaryFlag.flagged_at)
        .all()
    )
    payload["summary"] = {
        "id": str(row.id),
        "status": row.status,
        "display_status": "out_of_date" if stale else row.status,
        "stale": stale,
        "generated_at": row.generated_at,
        "dropped_count": len(row.dropped or []),
        "excluded_count": body.get("excluded_count") or 0,
        "provider": row.provider,
        "model_name": row.model_name,
        "prompt_version": row.prompt_version,
        "translation_failed": row.translation_failed,
        "claims": _claims_out(row),
        "facts": row.input_facts,
        "flags": [
            {"id": str(flag.id), "claim_id": flag.claim_id, "comment": flag.comment}
            for flag in flags
        ],
    }
    return payload


def _claims_out(row: CaseSummary) -> list[dict]:
    translated = {
        item["claim_id"]: item
        for item in row.translations or []
        if isinstance(item, dict) and item.get("claim_id")
    }
    claims = []
    for claim in row.claims or []:
        if not isinstance(claim, dict):
            continue
        item = translated.get(claim.get("id"))
        claims.append(
            {
                "id": claim.get("id"),
                "text": claim.get("text"),
                "fact_ids": claim.get("fact_ids") or [],
                "origin": claim.get("origin") or "model",
                "translation": None if item is None else item.get("text"),
                "translation_hidden": bool(item and item.get("hidden")),
            }
        )
    return claims


def _owned(db: Session, case_id: uuid.UUID, summary_id: uuid.UUID) -> CaseSummary:
    row = db.get(CaseSummary, summary_id)
    if row is None or row.case_id != case_id:
        raise APIError(404, "not_found", "That summary was not found.")
    return row


def _fail(db: Session, user: User, case, provider: str, model: str, started: float) -> None:
    _audit(
        db,
        user,
        case,
        "summary.failed",
        None,
        provider=provider,
        model=model or "",
        usage=_empty_usage(),
        duration_ms=_duration(started),
    )
    db.commit()
    raise APIError(502, "summary_failed", "The summary could not be written.")


def _audit(
    db: Session,
    user: User,
    case,
    action: str,
    summary_id: uuid.UUID | None,
    *,
    provider: str = "",
    model: str = "",
    usage: dict | None = None,
    duration_ms: int | None = None,
    claim_id: str | None = None,
    flag_id: str | None = None,
) -> None:
    detail: dict = {"case_id": str(case.id)}
    if summary_id is not None:
        detail["summary_id"] = str(summary_id)
    if provider:
        detail["provider"] = provider
        detail["model"] = model
        detail["prompt_version"] = PROMPT_VERSION
    if usage:
        detail["prompt_tokens"] = usage.get("prompt_tokens") or 0
        detail["completion_tokens"] = usage.get("completion_tokens") or 0
    if duration_ms is not None:
        detail["duration_ms"] = duration_ms
    if claim_id:
        detail["claim_id"] = claim_id
    if flag_id:
        detail["flag_id"] = flag_id
    record(
        db,
        actor_user_id=user.id,
        action=action,
        entity_type="case_summary",
        entity_id=summary_id,
        district_id=case.district_id,
        detail=detail,
    )


def _usage(result) -> dict:
    raw = result.raw if isinstance(result.raw, dict) else {}
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}
    return {
        "prompt_tokens": usage.get("prompt_tokens") or 0,
        "completion_tokens": usage.get("completion_tokens") or 0,
        "total_tokens": usage.get("total_tokens") or 0,
    }


def _add_usage(left: dict, right: dict) -> dict:
    return {key: (left.get(key) or 0) + (right.get(key) or 0) for key in _empty_usage()}


def _empty_usage() -> dict:
    return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def _duration(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
