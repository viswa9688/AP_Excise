"""Law library: list documents, serve a PDF, and answer questions."""

import time
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit.service import record
from app.config import get_settings
from app.errors import APIError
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
from app.library.people import find_people, name_only, parse_lookup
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
) -> dict:
    cleaned = " ".join(question.split())
    if len(cleaned) < 3 or len(cleaned) > QUESTION_MAX:
        raise APIError(400, "validation", "Ask a question of 3 to 500 characters.")
    started = time.perf_counter()
    # Person searches never reach the model: names stay in the app.
    lookup = None if has_telugu(cleaned) else parse_lookup(db, cleaned) or name_only(cleaned)
    if lookup is not None:
        people = find_people(db, user, lookup)
        if people["people"] or lookup.place:
            return _people_reply(db, user, people, started)
    if db.query(LibraryPassage.id).first() is None:
        raise APIError(409, "library_empty", "The law library is not loaded yet.")
    llm = library_model()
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
