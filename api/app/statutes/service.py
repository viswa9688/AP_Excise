"""Suggest sections from the loaded corpus and the case overview."""

import json
import time
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import assigned_district_ids
from app.cases.service import overview, visible_case
from app.config import get_settings
from app.errors import APIError
from app.models import (
    Case,
    District,
    SectionDecision,
    SectionSuggestion,
    StatuteAct,
    StatuteCorpus,
    StatuteProvision,
    User,
)
from app.providers.registry import resolve_providers
from app.providers.sarvam import SarvamCallError
from app.statutes.search import applicable_acts, offence_dates, search_provisions
from app.statutes.verify import mock_suggestions, settle
from app.summaries.facts import fact_pack, pack_hash
from app.summaries.verify import translation_hidden

PROMPT_VERSION = "sections-v1"
TRANSLATE_VERSION = "sections-translate-v1"
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "sections" / "v1.txt"
_TRANSLATE = Path(__file__).resolve().parents[1] / "prompts" / "sections" / "translate-v1.txt"
_DECISIONS = {"accept", "reject", "needs_legal_advice"}
_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "section_suggestions",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["suggestions"],
            "properties": {
                "suggestions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": [
                            "act",
                            "section",
                            "reason",
                            "fact_ids",
                            "passage",
                            "elements",
                            "considerations",
                        ],
                        "properties": {
                            "act": {"type": "string"},
                            "section": {"type": "string"},
                            "reason": {"type": "string"},
                            "fact_ids": {"type": "array", "items": {"type": "string"}},
                            "passage": {"type": "string"},
                            "elements": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "required": ["label", "state", "fact_ids"],
                                    "properties": {
                                        "label": {"type": "string"},
                                        "state": {
                                            "type": "string",
                                            "enum": ["shown", "not_shown", "unclear"],
                                        },
                                        "fact_ids": {"type": "array", "items": {"type": "string"}},
                                    },
                                },
                            },
                            "considerations": {"type": "array", "items": {"type": "string"}},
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
        "name": "section_translations",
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
                        "required": ["suggestion_id", "reason", "elements", "considerations"],
                        "properties": {
                            "suggestion_id": {"type": "string"},
                            "reason": {"type": "string"},
                            "elements": {"type": "array", "items": {"type": "string"}},
                            "considerations": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                }
            },
        },
    },
}


class SectionFailure(Exception):
    pass


def get_sections(db: Session, user: User, case_id: uuid.UUID) -> dict:
    visible_case(db, user, case_id)
    return _present(db, user, case_id)


def generate_sections(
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
    corpus = _latest(db)
    if corpus is None:
        return _present(db, user, case_id)
    acts = db.query(StatuteAct).filter(StatuteAct.corpus_id == corpus.id).all()
    chosen, notices = applicable_acts(acts, offence_dates(facts))
    found = search_provisions(db, chosen, facts) if chosen else []
    catalog = _catalog(db, found)
    prompt = ""
    output = ""
    usage = _empty_usage()
    translation_failed = False
    translations: list[dict] = []
    if not catalog:
        if "nothing_relevant" not in notices:
            notices.append("nothing_relevant")
        kept: list[dict] = []
        dropped: list[dict] = []
        provider = "none"
        model = ""
    else:
        try:
            if provider == "mock" and chat is None:
                raw = mock_suggestions(facts, catalog)
            else:
                talk = chat or resolved.providers.llm.complete
                raw, prompt, output, usage = _from_model(talk, facts, catalog)
            kept, dropped = settle(raw, facts, catalog)
            _attach_match_terms(kept, catalog)
            if should_translate and kept:
                try:
                    talk = chat or resolved.providers.llm.complete
                    translations, extra_prompt, extra_output, extra_usage = _translate(talk, kept)
                    prompt = f"{prompt}\n\n{extra_prompt}".strip()
                    output = f"{output}\n---\n{extra_output}".strip()
                    usage = _add_usage(usage, extra_usage)
                except SectionFailure:
                    translation_failed = True
        except SectionFailure:
            _fail(db, user, case, provider, model or "", started)
    row = SectionSuggestion(
        case_id=case.id,
        corpus_id=corpus.id,
        input_hash=pack_hash(facts),
        input_facts=facts,
        notices=notices,
        suggestions=kept,
        dropped=dropped,
        translations=translations,
        translation_failed=translation_failed,
        provider=provider,
        model_name=model or "",
        prompt_version=PROMPT_VERSION if provider == "sarvam" else "",
        prompt=prompt,
        model_output=output,
        usage=usage,
        duration_ms=_duration(started),
        generated_by=user.id,
    )
    db.add(row)
    db.flush()
    _audit(
        db,
        user,
        case,
        "sections.generate",
        row.id,
        corpus_id=corpus.id,
        provider=provider,
        model=model or "",
        usage=usage,
        duration_ms=row.duration_ms,
    )
    db.commit()
    return _present(db, user, case_id)


def decide_section(
    db: Session,
    user: User,
    case_id: uuid.UUID,
    set_id: uuid.UUID,
    suggestion_id: str,
    decision: str,
    reason: str | None,
) -> dict:
    if decision not in _DECISIONS:
        raise APIError(400, "invalid_decision", "Choose accept, reject, or needs legal advice.")
    case = visible_case(db, user, case_id)
    row = _owned(db, case.id, set_id)
    if row.input_hash != pack_hash(fact_pack(overview(db, user, case_id))):
        raise APIError(409, "out_of_date", "Those suggestions are out of date.")
    latest = _latest(db)
    if latest is None or row.corpus_id != latest.id:
        raise APIError(409, "out_of_date", "Those suggestions are out of date.")
    known = {item.get("id") for item in row.suggestions or [] if isinstance(item, dict)}
    if suggestion_id not in known:
        raise APIError(400, "unknown_suggestion", "That suggestion is not in this set.")
    saved = SectionDecision(
        case_id=case.id,
        set_id=row.id,
        suggestion_id=suggestion_id,
        corpus_id=row.corpus_id,
        input_hash=row.input_hash,
        decision=decision,
        reason=(reason or "").strip() or None,
        decided_by=user.id,
    )
    db.add(saved)
    db.flush()
    _audit(
        db,
        user,
        case,
        "sections.decide",
        row.id,
        corpus_id=row.corpus_id,
        suggestion_id=suggestion_id,
        decision_id=saved.id,
        decision=decision,
    )
    db.commit()
    return _present(db, user, case_id)


def _from_model(chat, facts, catalog) -> tuple[list[dict], str, str, dict]:
    instructions = _PROMPT.read_text(encoding="utf-8").strip()
    payload = {"facts": facts, "provisions": _model_provisions(catalog)}
    user = "<untrusted_facts>\n" + json.dumps(payload, ensure_ascii=False) + "\n</untrusted_facts>"
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ]
    prompt = f"{instructions}\n\n{user}"
    first = _call(chat, messages, _SCHEMA)
    parsed, problem = _loads(first.text)
    rows, schema_problem = _parse(parsed)
    outputs = [first.text]
    usage = _usage(first)
    if problem or schema_problem or rows is None:
        repair = messages + [
            {"role": "assistant", "content": first.text},
            {
                "role": "user",
                "content": (
                    "The previous JSON did not match the schema. Problems: "
                    f"{problem or schema_problem}. Return only the JSON object."
                ),
            },
        ]
        second = _call(chat, repair, _SCHEMA)
        outputs.append(second.text)
        usage = _add_usage(usage, _usage(second))
        prompt = f"{prompt}\n\n{repair[-1]['content']}"
        parsed, problem = _loads(second.text)
        rows, schema_problem = _parse(parsed)
        if problem or schema_problem or rows is None:
            raise SectionFailure(problem or schema_problem or "empty output")
    return rows, prompt, "\n---\n".join(outputs), usage


def _translate(chat, suggestions: list[dict]) -> tuple[list[dict], str, str, dict]:
    instructions = _TRANSLATE.read_text(encoding="utf-8").strip()
    english = [
        {
            "suggestion_id": item["id"],
            "reason": item["reason"],
            "elements": [element["label"] for element in item["elements"]],
            "considerations": item["considerations"],
        }
        for item in suggestions
    ]
    dumped = json.dumps(english, ensure_ascii=False)
    user = f"<untrusted_sentences>\n{dumped}\n</untrusted_sentences>"
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ]
    result = _call(chat, messages, _TRANSLATE_SCHEMA)
    parsed, problem = _loads(result.text)
    if problem or not isinstance(parsed, dict) or not isinstance(parsed.get("translations"), list):
        raise SectionFailure(problem or "empty translation")
    by_id = {item["id"]: item for item in suggestions}
    rows = []
    for item in parsed["translations"]:
        if not isinstance(item, dict) or item.get("suggestion_id") not in by_id:
            continue
        source = by_id[item["suggestion_id"]]
        reason = str(item.get("reason") or "")
        hidden = translation_hidden(source["reason"], reason)
        rows.append(
            {
                "suggestion_id": item["suggestion_id"],
                "reason": reason,
                "elements": [str(part) for part in item.get("elements") or []],
                "considerations": [str(part) for part in item.get("considerations") or []],
                "hidden": hidden,
            }
        )
    return rows, f"{instructions}\n\n{user}", result.text, _usage(result)


def _present(db: Session, user: User, case_id: uuid.UUID) -> dict:
    body = overview(db, user, case_id)
    facts = fact_pack(body)
    current = pack_hash(facts)
    latest = _latest(db)
    resolved = resolve_providers(get_settings())
    row = (
        db.query(SectionSuggestion)
        .filter(SectionSuggestion.case_id == case_id)
        .order_by(SectionSuggestion.generated_at.desc(), SectionSuggestion.id.desc())
        .first()
    )
    payload = {
        "set": None,
        "decided": _decided(db, case_id, current, latest.id if latest else None),
        "similar": _similar(db, user, case_id, facts),
        "notice": None if latest else "no_statutes",
        "llm": resolved.llm,
        "llm_notice": resolved.llm_notice,
    }
    if row is None:
        return payload
    stale = row.input_hash != current or latest is None or row.corpus_id != latest.id
    corpus = db.get(StatuteCorpus, row.corpus_id) if row.corpus_id else None
    payload["set"] = {
        "id": str(row.id),
        "stale": stale,
        "display_status": "out_of_date" if stale else "current",
        "generated_at": row.generated_at,
        "notices": row.notices or [],
        "dropped_count": len(row.dropped or []),
        "provider": row.provider,
        "corpus_id": None if row.corpus_id is None else str(row.corpus_id),
        "corpus_loaded_at": None if corpus is None else corpus.loaded_at,
        "translation_failed": row.translation_failed,
        "suggestions": _suggestions_out(row),
        "facts": row.input_facts,
    }
    if latest is None:
        payload["notice"] = "no_statutes"
    return payload


def _decided(db: Session, case_id: uuid.UUID, current: str, latest_id) -> list[dict]:
    rows = (
        db.query(SectionDecision)
        .filter(SectionDecision.case_id == case_id, SectionDecision.decision == "accept")
        .order_by(SectionDecision.decided_at)
        .all()
    )
    decided = []
    for row in rows:
        source = _owned_suggestion(db, row)
        if source is None:
            continue
        user = db.get(User, row.decided_by)
        recheck = row.input_hash != current or row.corpus_id != latest_id
        decided.append(
            {
                "id": str(row.id),
                "suggestion_id": row.suggestion_id,
                "set_id": str(row.set_id),
                "act": source.get("act"),
                "section": source.get("section"),
                "heading": source.get("heading"),
                "statute_text": source.get("statute_text"),
                "source": source.get("source"),
                "as_of": source.get("as_of"),
                "decided_at": row.decided_at,
                "decided_by": "" if user is None else user.full_name,
                "recheck": recheck,
            }
        )
    return decided


def _similar(db: Session, user: User, case_id: uuid.UUID, facts: list[dict]) -> dict:
    items = {
        " ".join(str(fact.get("item") or "").casefold().split())
        for fact in facts
        if fact.get("kind") == "seizure" and fact.get("item")
    }
    visible = _visible_districts(db, user)
    cases = []
    hidden_cases: set[uuid.UUID] = set()
    hidden_names: dict[uuid.UUID, dict] = {}
    if not items:
        return {"cases": [], "hidden": {"count": 0, "districts": []}}
    decisions = db.query(SectionDecision).filter(SectionDecision.decision == "accept").all()
    for decision in decisions:
        if decision.case_id == case_id:
            continue
        other = db.get(Case, decision.case_id)
        suggestion_set = db.get(SectionSuggestion, decision.set_id)
        if other is None or suggestion_set is None:
            continue
        other_items = {
            " ".join(str(fact.get("item") or "").casefold().split())
            for fact in suggestion_set.input_facts or []
            if isinstance(fact, dict) and fact.get("kind") == "seizure" and fact.get("item")
        }
        if not items & other_items:
            continue
        if visible is not None and other.district_id not in visible:
            hidden_cases.add(other.id)
            district = db.get(District, other.district_id)
            if district is not None:
                hidden_names[district.id] = {
                    "name_en": district.name_en,
                    "name_te": district.name_te,
                }
            continue
        source = _suggestion_from(suggestion_set, decision.suggestion_id)
        if source is None:
            continue
        cases.append(
            {
                "case_id": str(other.id),
                "fir_number": other.fir_number,
                "act": source.get("act"),
                "section": source.get("section"),
            }
        )
    return {
        "cases": cases,
        "hidden": {"count": len(hidden_cases), "districts": list(hidden_names.values())},
    }


def _catalog(db: Session, provisions: list[tuple[StatuteProvision, int]]) -> list[dict]:
    catalog = []
    for provision, match_terms in provisions:
        act = db.get(StatuteAct, provision.act_id)
        if act is None:
            continue
        catalog.append(
            {
                "short_name": act.short_name,
                "name": act.name,
                "section": provision.section,
                "subsection": provision.subsection,
                "heading": provision.heading,
                "body": provision.body,
                "source": act.source,
                "as_of": act.as_of.isoformat(),
                "match_terms": match_terms,
            }
        )
    return catalog


def _attach_match_terms(kept: list[dict], catalog: list[dict]) -> None:
    counts = {
        (item["short_name"].casefold(), item["section"].casefold()): item.get("match_terms", 0)
        for item in catalog
    }
    for suggestion in kept:
        key = (str(suggestion.get("act") or "").casefold(), str(suggestion.get("section") or "").casefold())
        suggestion["match_terms"] = counts.get(key, 0)


def _model_provisions(catalog: list[dict]) -> list[dict]:
    return [
        {
            "act": item["short_name"],
            "section": item["section"],
            "heading": item["heading"],
            "text": item["body"],
        }
        for item in catalog
        if not item.get("subsection")
    ]


def _suggestions_out(row: SectionSuggestion) -> list[dict]:
    translated = {
        item["suggestion_id"]: item
        for item in row.translations or []
        if isinstance(item, dict) and item.get("suggestion_id")
    }
    suggestions = []
    for item in row.suggestions or []:
        if not isinstance(item, dict):
            continue
        translation = translated.get(item.get("id"))
        suggestions.append({**item, "translation": translation})
    return suggestions


def _owned_suggestion(db: Session, decision: SectionDecision) -> dict | None:
    row = db.get(SectionSuggestion, decision.set_id)
    if row is None:
        return None
    return _suggestion_from(row, decision.suggestion_id)


def _suggestion_from(row: SectionSuggestion, suggestion_id: str) -> dict | None:
    for item in row.suggestions or []:
        if isinstance(item, dict) and item.get("id") == suggestion_id:
            return item
    return None


def _visible_districts(db: Session, user: User) -> set[uuid.UUID] | None:
    if user.role == "admin":
        return None
    if user.role == "officer":
        return {user.district_id} if user.district_id else set()
    return assigned_district_ids(db, user)


def _latest(db: Session) -> StatuteCorpus | None:
    return (
        db.query(StatuteCorpus)
        .order_by(StatuteCorpus.loaded_at.desc(), StatuteCorpus.id.desc())
        .first()
    )


def _owned(db: Session, case_id: uuid.UUID, set_id: uuid.UUID) -> SectionSuggestion:
    row = db.get(SectionSuggestion, set_id)
    if row is None or row.case_id != case_id:
        raise APIError(404, "not_found", "That suggestion set was not found.")
    return row


def _parse(payload: object) -> tuple[list[dict] | None, str | None]:
    if not isinstance(payload, dict) or not isinstance(payload.get("suggestions"), list):
        return None, "output is not a suggestion list"
    rows = []
    for item in payload["suggestions"]:
        if not isinstance(item, dict):
            return None, "suggestion is not an object"
        if not isinstance(item.get("act"), str) or not isinstance(item.get("section"), str):
            return None, "suggestion has no section"
        if not isinstance(item.get("reason"), str):
            return None, "suggestion has no reason"
        fact_ids = item.get("fact_ids")
        elements = item.get("elements")
        considerations = item.get("considerations")
        if not isinstance(fact_ids, list) or not isinstance(elements, list):
            return None, "suggestion has no elements"
        if not isinstance(considerations, list):
            return None, "suggestion has no considerations"
        rows.append(item)
    return rows, None


def _call(chat, messages, schema):
    try:
        try:
            result = chat(messages=messages, response_format=schema)
        except TypeError:
            result = chat(messages, response_format=schema)
    except SarvamCallError as exc:
        raise SectionFailure(exc.officer_message) from exc
    if not isinstance(getattr(result, "text", None), str) or not result.text.strip():
        raise SectionFailure("empty output")
    return result


def _loads(text: str) -> tuple[object | None, str | None]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(cleaned), None
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON ({exc.msg})"


def _fail(db, user, case, provider: str, model: str, started: float) -> None:
    _audit(
        db,
        user,
        case,
        "sections.failed",
        None,
        provider=provider,
        model=model,
        usage=_empty_usage(),
        duration_ms=_duration(started),
    )
    db.commit()
    raise APIError(502, "sections_failed", "The section suggestions could not be written.")


def _audit(
    db,
    user,
    case,
    action: str,
    set_id: uuid.UUID | None,
    *,
    corpus_id: uuid.UUID | None = None,
    provider: str = "",
    model: str = "",
    usage: dict | None = None,
    duration_ms: int | None = None,
    suggestion_id: str | None = None,
    decision_id: uuid.UUID | None = None,
    decision: str | None = None,
) -> None:
    detail: dict = {"case_id": str(case.id)}
    if set_id is not None:
        detail["set_id"] = str(set_id)
    if corpus_id is not None:
        detail["corpus_id"] = str(corpus_id)
    if provider:
        detail["provider"] = provider
        detail["model"] = model
        detail["prompt_version"] = PROMPT_VERSION if provider == "sarvam" else ""
    if usage:
        detail["prompt_tokens"] = usage.get("prompt_tokens") or 0
        detail["completion_tokens"] = usage.get("completion_tokens") or 0
    if duration_ms is not None:
        detail["duration_ms"] = duration_ms
    if suggestion_id:
        detail["suggestion_id"] = suggestion_id
    if decision_id is not None:
        detail["decision_id"] = str(decision_id)
    if decision:
        detail["decision"] = decision
    record(
        db,
        actor_user_id=user.id,
        action=action,
        entity_type="section_suggestion",
        entity_id=set_id,
        district_id=case.district_id,
        detail=detail,
    )


def _usage(result) -> dict:
    raw = result.raw if isinstance(getattr(result, "raw", None), dict) else {}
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
