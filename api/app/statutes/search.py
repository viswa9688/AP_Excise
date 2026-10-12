"""Rank statute provisions against case terms. Synonyms are admin keywords, not statute text."""

import re
from datetime import date

from sqlalchemy.orm import Session

from app.models import StatuteAct, StatuteProvision

_WORD = re.compile(r"[A-Za-z0-9]{3,}")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
OFFER_LIMIT = 3
MIN_CASE_TERMS = 2


def offence_dates(facts: list[dict]) -> list[date]:
    found = []
    for fact in facts:
        if fact.get("label") != "offence date":
            continue
        match = _DATE.search(str(fact.get("value") or ""))
        if match is None:
            continue
        try:
            found.append(date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
        except ValueError:
            continue
    return found


def applicable_acts(acts: list[StatuteAct], days: list[date]) -> tuple[list[StatuteAct], list[str]]:
    if not days:
        return list(acts), ["act_undetermined"]
    kept = []
    for act in acts:
        if any(_covers(act, day) for day in days):
            kept.append(act)
    notices = ["act_choice"] if len(kept) > 1 else []
    return kept, notices


def search_provisions(
    db: Session,
    acts: list[StatuteAct],
    facts: list[dict],
    *,
    limit: int = OFFER_LIMIT,
) -> list[StatuteProvision]:
    act_ids = [act.id for act in acts]
    if not act_ids:
        return []
    synonyms = {act.id: act.synonyms or [] for act in acts}
    rows = (
        db.query(StatuteProvision)
        .filter(StatuteProvision.act_id.in_(act_ids), StatuteProvision.subsection == "")
        .all()
    )
    candidates = [
        {
            "id": str(row.id),
            "section": row.section,
            "heading": row.heading or "",
            "body": row.body or "",
            "synonyms": synonyms.get(row.act_id, []),
        }
        for row in rows
    ]
    ranked = rank_provisions(candidates, facts, limit=limit)
    by_id = {str(row.id): row for row in rows}
    return [by_id[item["id"]] for item, _hits in ranked if item["id"] in by_id]


def rank_provisions(
    candidates: list[dict],
    facts: list[dict],
    *,
    limit: int = OFFER_LIMIT,
) -> list[tuple[dict, list[dict]]]:
    scored = []
    for item in candidates:
        if item.get("subsection"):
            continue
        text = f"{item.get('heading') or ''} {item.get('body') or ''}"
        hits = term_hits(text, facts, item.get("synonyms") or [])
        if not _offered(hits, str(item.get("section") or ""), facts):
            continue
        scored.append((len(hits), str(item.get("section") or ""), item, hits))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [(item, hits) for _count, _section, item, hits in scored[:limit]]


def term_hits(text: str, facts: list[dict], synonyms: list) -> list[dict]:
    tokens = set(_WORD.findall(text.casefold()))
    hits = []
    seen: set[str] = set()
    for word in _case_words(facts):
        token = _token(word)
        if token is None or token in seen:
            continue
        seen.add(token)
        found: list[str] = []
        if token in tokens:
            found.append(token)
        for row in synonyms:
            if not isinstance(row, dict):
                continue
            if str(row.get("case_word") or "").casefold() != token:
                continue
            for statute_word in row.get("statute_words") or []:
                needle = _token(str(statute_word))
                if needle and needle in tokens and needle not in found:
                    found.append(needle)
        if found:
            hits.append({"case_term": token, "statute_terms": found})
    return hits


def _offered(hits: list[dict], section: str, facts: list[dict]) -> bool:
    if len(hits) >= MIN_CASE_TERMS:
        return True
    return len(hits) >= 1 and section_mentioned(section, facts)


def _covers(act: StatuteAct, day: date) -> bool:
    if day < act.commencement:
        return False
    return act.repeal is None or day < act.repeal


def _case_words(facts: list[dict]) -> list[str]:
    words: list[str] = []
    for fact in facts:
        kind = fact.get("kind")
        if kind == "seizure":
            words.extend(_WORD.findall(str(fact.get("value") or "")))
            words.extend(_WORD.findall(str(fact.get("item") or "")))
        elif kind == "field" and fact.get("label") == "place of offence":
            words.extend(_WORD.findall(str(fact.get("value") or "")))
        elif kind == "section":
            words.extend(_WORD.findall(str(fact.get("value") or "")))
    return words


def section_mentioned(section: str, facts: list[dict]) -> bool:
    pattern = re.compile(rf"(?<![a-z0-9]){re.escape(section.casefold())}(?![a-z0-9])")
    for fact in facts:
        if fact.get("kind") != "section" or not fact.get("value"):
            continue
        if pattern.search(str(fact.get("value")).casefold()):
            return True
    return False


def _token(word: str) -> str | None:
    token = "".join(char for char in word.casefold() if char.isalnum())
    if len(token) < 3:
        return None
    return token
