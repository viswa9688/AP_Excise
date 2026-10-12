"""Check section suggestions against the loaded text and the fact pack."""

import re

from app.summaries.verify import _reason

_ORDER = re.compile(
    r"\b(arrest|arrested|charge|charged|charging)\b",
    re.IGNORECASE,
)


def settle(
    raw: list[dict],
    facts: list[dict],
    provisions: list[dict],
) -> tuple[list[dict], list[dict]]:
    by_id = {fact["id"]: fact for fact in facts}
    parents = [row for row in provisions if not row.get("subsection")]
    kept: list[dict] = []
    dropped: list[dict] = []
    for item in raw:
        reason = _drop_reason(item, by_id, parents)
        if reason:
            dropped.append({**_public(item, parents), "reason": reason})
            continue
        kept.append(_public(item, parents))
    for index, suggestion in enumerate(kept, start=1):
        suggestion["id"] = f"s{index}"
    return kept, dropped


def mock_suggestions(facts: list[dict], provisions: list[dict]) -> list[dict]:
    cited = [fact["id"] for fact in facts if fact.get("kind") != "meta"]
    rows = []
    for provision in provisions:
        if provision.get("subsection"):
            continue
        rows.append(
            {
                "act": provision["short_name"],
                "section": provision["section"],
                "reason": "The recorded facts appear to relate to this practice provision.",
                "fact_ids": cited[:3],
                "passage": "not the stored text",
                "elements": [
                    {
                        "label": "practice element",
                        "state": "shown" if cited else "not_shown",
                        "fact_ids": cited[:1],
                    },
                    {"label": "practice permit", "state": "not_shown", "fact_ids": []},
                ],
                "considerations": [],
            }
        )
    return rows


def confidence(elements: list[dict]) -> str:
    states = [item.get("state") for item in elements]
    shown = states.count("shown")
    hidden = states.count("not_shown")
    if elements and shown == len(elements):
        return "strong"
    if shown and hidden:
        return "partial"
    return "weak"


def _drop_reason(item: dict, by_id: dict[str, dict], parents: list[dict]) -> str | None:
    parent = _parent(item, parents)
    if parent is None:
        return "unknown_section"
    fact_ids = item.get("fact_ids") or []
    claim = {"text": str(item.get("reason") or ""), "fact_ids": fact_ids}
    reason = _reason(claim, by_id)
    if reason:
        return reason
    considerations = " ".join(str(part) for part in item.get("considerations") or [])
    if _ORDER.search(claim["text"]) or _ORDER.search(considerations):
        return "prohibited_language"
    if _reason({"text": considerations or "The", "fact_ids": fact_ids}, by_id) == (
        "prohibited_language"
    ):
        return "prohibited_language"
    for element in item.get("elements") or []:
        if not isinstance(element, dict) or element.get("state") != "shown":
            continue
        element_ids = element.get("fact_ids") or []
        problem = _reason(
            {"text": str(element.get("label") or "The"), "fact_ids": element_ids or fact_ids},
            by_id,
        )
        if problem in {"unknown_fact", "unsupported_value", "unknown_name", "prohibited_language"}:
            return problem
    return None


def _public(item: dict, parents: list[dict]) -> dict:
    parent = _parent(item, parents)
    elements = []
    for element in item.get("elements") or []:
        if not isinstance(element, dict):
            continue
        state = element.get("state")
        raw_ids = element.get("fact_ids") or []
        fact_ids = [fact_id for fact_id in raw_ids if isinstance(fact_id, str)]
        if state not in {"shown", "not_shown", "unclear"}:
            state = "unclear"
        if state == "shown" and not fact_ids:
            state = "unclear"
        elements.append(
            {"label": str(element.get("label") or "").strip(), "state": state, "fact_ids": fact_ids}
        )
    stored = "" if parent is None else parent["body"]
    return {
        "act": "" if parent is None else parent["short_name"],
        "act_name": "" if parent is None else parent["name"],
        "section": "" if parent is None else parent["section"],
        "heading": "" if parent is None else parent["heading"],
        "statute_text": stored,
        "source": "" if parent is None else parent["source"],
        "as_of": "" if parent is None else parent["as_of"],
        "reason": str(item.get("reason") or "").strip(),
        "fact_ids": [fact_id for fact_id in item.get("fact_ids") or [] if isinstance(fact_id, str)],
        "elements": elements,
        "considerations": [
            str(part).strip() for part in item.get("considerations") or [] if str(part).strip()
        ],
        "confidence": confidence(elements),
    }


def _parent(item: dict, parents: list[dict]) -> dict | None:
    act = str(item.get("act") or "").casefold()
    section = str(item.get("section") or "").casefold()
    for parent in parents:
        names = {parent["short_name"].casefold(), parent["name"].casefold()}
        if act in names and parent["section"].casefold() == section:
            return parent
    return None
