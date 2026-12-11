"""Law library: list documents, serve a PDF, and answer questions."""

import re
import time
import uuid
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit.service import record
from app.config import get_settings
from app.errors import APIError
from app.intel.ask_model import data_answer, is_law_question, subject_answer
from app.intel.case_brief import (
    CASE_TOPICS,
    case_brief,
    case_topic_of,
    find_cases,
    without_case_topic,
)
from app.intel.dossier import TOPICS, person_dossier, topic_of, without_topic
from app.library.answer import (
    NOT_FOUND,
    Source,
    check_citations,
    extractive_answer,
    group_sources,
    has_telugu,
    model_messages,
)
from app.library.load import library_folder
from app.library.people import Lookup, _norm, find_people, name_only, parse_lookup
from app.library.search import search
from app.models import LibraryDocument, LibraryPassage, User
from app.providers.registry import choose_provider
from app.providers.sarvam import SarvamLlm

QUESTION_MAX = 500
REWRITE_PROMPT = (
    "Translate the officer's question into 3 to 10 English search keywords for excise and "
    "prohibition law. Reply in English only, with the keywords only. Keep any section or "
    "rule number.\n"
    "Example: బార్ లైసెన్స్ ఫీజు ఎంత? -> bar licence fee\n"
    "Example: సెక్షన్ 8-బి కింద శిక్ష ఏమిటి? -> section 8-B punishment"
)


def list_library(db: Session) -> dict:
    counts = dict(
        db.query(LibraryPassage.document_id, func.count())
        .group_by(LibraryPassage.document_id)
        .all()
    )
    documents = (
        db.query(LibraryDocument).order_by(LibraryDocument.kind, LibraryDocument.dated).all()
    )
    return {
        "mode": "model" if library_model() is not None else "passages",
        "documents": [
            {
                "slug": row.slug,
                "kind": row.kind,
                "title": row.title,
                "short_name": row.short_name,
                "reference": row.reference,
                "dated": row.dated,
                "pages": row.pages,
                "passages": counts.get(row.id, 0),
            }
            for row in documents
        ],
    }


def library_model():
    """The model for written answers, or None for practice mode (quoted lines only)."""
    settings = get_settings()
    name, _ = choose_provider(settings.library_llm_provider or settings.llm_provider)
    if name != "sarvam" or not settings.sarvam_api_key:
        return None
    return SarvamLlm(settings)


def library_file(db: Session, slug: str) -> Path:
    document = db.query(LibraryDocument).filter_by(slug=slug).one_or_none()
    if document is None:
        raise APIError(404, "not_found", "That document was not found.")
    folder = library_folder().resolve()
    path = (folder / document.file).resolve()
    if folder not in path.parents or not path.is_file():
        raise APIError(404, "not_found", "That document was not found.")
    return path


def ask(
    db: Session,
    user: User,
    question: str,
    *,
    history: list[dict] | None = None,
    language: str = "en",
    person_id: uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
    focus: str | None = None,
) -> dict:
    cleaned = " ".join(question.split())
    if len(cleaned) < 3 or len(cleaned) > QUESTION_MAX:
        raise APIError(400, "validation", "Ask a question of 3 to 500 characters.")
    started = time.perf_counter()
    # Briefs and dossiers are built from the database alone. Open questions about them go to
    # the model with names, phones and vehicle numbers masked (see app.intel.ask_model).
    if case_id is not None and focus in CASE_TOPICS:
        return _brief_reply(db, user, case_id, focus, started)
    if person_id is not None and focus in TOPICS:
        return _dossier_reply(db, user, person_id, focus, started)
    telugu = has_telugu(cleaned)
    found_cases = find_cases(db, user, cleaned)
    if found_cases is not None and found_cases[1]:
        number, cases = found_cases
        topic = case_topic_of(cleaned.replace(number, " ")) or "summary"
        if len(cases) == 1:
            return _brief_reply(db, user, uuid.UUID(cases[0]["case_id"]), topic, started)
        return _cases_reply(db, user, number, cases, started)
    if case_id is not None and not telugu:
        topic = case_topic_of(cleaned)
        if topic is not None and not without_case_topic(cleaned):
            return _brief_reply(db, user, case_id, topic, started)
    topic = None if telugu else topic_of(cleaned)
    if topic is not None:
        rest = without_topic(cleaned)
        lookup = parse_lookup(db, rest) or name_only(rest) if rest else None
        if lookup is None and rest:
            lookup = _loose_name(rest)
        people = find_people(db, user, lookup) if lookup is not None else None
        chosen = _single(people, lookup) if people else None
        if chosen is not None:
            return _dossier_reply(db, user, uuid.UUID(chosen), topic, started)
        if people and people["people"]:
            return _people_reply(db, user, people, started)
        if person_id is not None and not rest:
            return _dossier_reply(db, user, person_id, topic, started)
    lookup = None if telugu else parse_lookup(db, cleaned) or name_only(cleaned)
    if lookup is not None:
        people = find_people(db, user, lookup)
        chosen = _single(people, lookup)
        if chosen is not None:
            return _dossier_reply(db, user, uuid.UUID(chosen), "summary", started)
        if people["people"] or lookup.place:
            return _people_reply(db, user, people, started)
    llm = library_model()
    refers = _REFERS.search(cleaned) is not None
    subject_open = (case_id is not None or person_id is not None) and (
        refers or not (is_law_question(cleaned) or _GENERAL.search(cleaned))
    )
    if llm is not None and (subject_open or not is_law_question(cleaned)):
        reply = _analysis_reply(
            db,
            user,
            llm,
            cleaned,
            history or [],
            language,
            case_id,
            person_id,
            subject_open,
            started,
        )
        if reply is not None:
            return reply
    if llm is None and subject_open:
        # Practice mode has no model: the brief or dossier is the best answer there is.
        if case_id is not None:
            return _brief_reply(db, user, case_id, "summary", started)
        return _dossier_reply(db, user, person_id, "summary", started)
    if db.query(LibraryPassage.id).first() is None:
        raise APIError(409, "library_empty", "The law library is not loaded yet.")
    notices: list[str] = []
    query = cleaned
    if has_telugu(cleaned):
        if llm is None:
            notices.append("telugu_needs_model")
        else:
            query = _english_query(llm, cleaned, notices) or cleaned
    sources = group_sources(search(db, query, limit=14))
    mode = "passages"
    answer, cited = "", []
    if sources and llm is not None:
        try:
            result = llm.complete(
                messages=model_messages(cleaned, sources, history or [], language)
            )
            text = result.text.strip()
            if text.startswith("NOT_FOUND"):
                answer, mode = "", "model"
            else:
                answer, cited = check_citations(text, sources)
                if cited:
                    mode = "model"
                else:
                    notices.append("model_uncited")
                    answer = ""
        except Exception:  # noqa: BLE001 - any model failure falls back to quoting passages
            notices.append("model_failed")
    if sources and mode == "passages":
        answer, cited = extractive_answer(query, sources)
    found = bool(answer)
    if not found and llm is not None:
        # The law has nothing on it: answer from the case records instead of giving up.
        reply = _analysis_reply(
            db, user, llm, cleaned, history or [], language, case_id, person_id, False, started
        )
        if reply is not None:
            return reply
    record(
        db,
        actor_user_id=user.id,
        action="library.ask",
        entity_type="library",
        detail={
            "mode": mode,
            "sources": len(sources),
            "found": found,
            "question_chars": len(cleaned),
            "notices": notices,
        },
    )
    db.commit()
    return {
        "kind": "law",
        "people": None,
        "answer": answer if found else NOT_FOUND,
        "found": found,
        "mode": mode,
        "notices": notices,
        "cited": cited,
        "sources": [_source(source) for source in sources],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


_REFERS = re.compile(
    r"\b(this|that|the) (case|fir|crime|person|man|woman|accused)\b|\b(he|him|his|she|her|they|"
    r"them|their|it|accused)\b",
    re.I,
)


_GENERAL = re.compile(
    r"\b(which|top|most|least|all|overall|total|across|every|statewide|district-wide|"
    r"stations|districts|trends?|month|year|compare)\b",
    re.I,
)


def _analysis_reply(
    db, user, llm, question, history, language, case_id, person_id, about_subject, started
) -> dict | None:
    """The model's answer from the case brief, person dossier, or figures across all cases."""
    try:
        if about_subject:
            result = subject_answer(
                db,
                user,
                llm,
                question,
                history=history,
                language=language,
                case_id=case_id,
                person_id=person_id if case_id is None else None,
            )
        else:
            result = data_answer(db, user, llm, question, history=history, language=language)
    except APIError:
        raise
    except Exception:  # noqa: BLE001 - the caller falls back to the law library
        return None
    subject = result["subject"]
    record(
        db,
        actor_user_id=user.id,
        action="assistant.analysis",
        entity_type=subject["kind"] if subject else "library",
        entity_id=uuid.UUID(subject["id"]) if subject else None,
        detail={"question_chars": len(question), "about": subject["kind"] if subject else "data"},
    )
    db.commit()
    return {
        "kind": "analysis",
        "people": None,
        "subject": subject,
        "answer": result["answer"],
        "found": True,
        "mode": "model",
        "notices": [],
        "cited": result["cited"],
        "sources": [_source(source) for source in result["sources"]],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _people_reply(db: Session, user: User, people: dict, started: float) -> dict:
    """Person search results. Built from the database only; no model sees them."""
    record(
        db,
        actor_user_id=user.id,
        action="assistant.person_lookup",
        entity_type="person",
        detail={"name": people["name"], "place": people["place"], "matches": people["total"]},
    )
    db.commit()
    return {
        "kind": "people",
        "people": people,
        "answer": "",
        "found": bool(people["people"]),
        "mode": "database",
        "notices": [],
        "cited": [],
        "sources": [],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _loose_name(rest: str) -> Lookup | None:
    """After topic words are taken out, what is left of a short question may be a name."""
    words = [word for word in rest.split() if word.isalpha() or "." in word]
    if not words or len(words) > 4:
        return None
    lookup = name_only(" ".join(words))
    return lookup


def _single(people: dict, lookup: Lookup | None) -> str | None:
    """The one person a search clearly means: the only match, or the only exact spelling."""
    found = people.get("people") or []
    if not found:
        return None
    if people.get("total") == 1:
        return found[0]["id"]
    if lookup is None or not lookup.name:
        return None
    wanted = _norm(lookup.name)
    exact = [item for item in found if any(_norm(name) == wanted for name in item["names"])]
    return exact[0]["id"] if len(exact) == 1 else None


def _dossier_reply(
    db: Session, user: User, person_id: uuid.UUID, focus: str, started: float
) -> dict:
    """A person's dossier, worked out from the database. No model sees it."""
    dossier = person_dossier(db, user, person_id)
    record(
        db,
        actor_user_id=user.id,
        action="assistant.person_dossier",
        entity_type="person",
        entity_id=person_id,
        detail={"person_id": str(person_id), "focus": focus},
    )
    db.commit()
    return {
        "kind": "dossier",
        "people": None,
        "dossier": dossier,
        "focus": focus,
        "answer": "",
        "found": True,
        "mode": "database",
        "notices": [],
        "cited": [],
        "sources": [],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _brief_reply(db: Session, user: User, case_id: uuid.UUID, focus: str, started: float) -> dict:
    """A case brief, worked out from the database. No model sees it."""
    brief = case_brief(db, user, case_id)
    record(
        db,
        actor_user_id=user.id,
        action="assistant.case_brief",
        entity_type="case",
        entity_id=case_id,
        detail={"case_id": str(case_id), "focus": focus},
    )
    db.commit()
    return {
        "kind": "case",
        "people": None,
        "brief": brief,
        "focus": focus,
        "answer": "",
        "found": True,
        "mode": "database",
        "notices": [],
        "cited": [],
        "sources": [],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _cases_reply(db: Session, user: User, number: str, cases: list[dict], started: float) -> dict:
    """Several cases share the FIR number asked about: let the officer pick one."""
    record(
        db,
        actor_user_id=user.id,
        action="assistant.case_lookup",
        entity_type="case",
        detail={"matches": len(cases)},
    )
    db.commit()
    return {
        "kind": "cases",
        "people": None,
        "cases": {"number": number, "cases": cases},
        "answer": "",
        "found": True,
        "mode": "database",
        "notices": [],
        "cited": [],
        "sources": [],
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _english_query(llm, question: str, notices: list[str]) -> str | None:
    try:
        result = llm.complete(
            messages=[
                {"role": "system", "content": REWRITE_PROMPT},
                {"role": "user", "content": question},
            ]
        )
    except Exception:  # noqa: BLE001
        notices.append("model_failed")
        return None
    english = "".join(" " if "\u0c00" <= char <= "\u0c7f" else char for char in result.text)
    words = " ".join(english.replace(",", " ").split())[:300]
    return words or None


def _source(source: Source) -> dict:
    hit = source.hit
    excerpt = " ".join(source.text.split())
    return {
        "number": source.number,
        "passage_id": hit.passage_id,
        "document": {
            "slug": hit.document_slug,
            "title": hit.document_title,
            "short_name": hit.short_name,
            "reference": hit.reference,
            "kind": hit.kind,
        },
        "label": hit.label,
        "heading": hit.heading,
        "page": hit.page,
        "excerpt": excerpt[:700] + ("..." if len(excerpt) > 700 else ""),
    }
