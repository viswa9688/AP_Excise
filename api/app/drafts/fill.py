"""Fill a template from a case overview. No model calls and no invented values."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

from app.summaries.facts import fact_pack

ROOT = Path(__file__).resolve().parents[3] / "templates"
OFFICER_LINE = "edited by the officer, not machine-checked"
BLANK_INSTRUCTION = "To be completed by the investigating officer."
PARTICULARS = (
    ("father_name", "father"),
    ("age", "age"),
    ("address", "address"),
    ("phone", "phone"),
)


def load_template(kind: str) -> dict:
    folder = "chargesheet" if kind == "chargesheet" else "diary"
    path = ROOT / folder / "generic-v1.json"
    return json.loads(path.read_text(encoding="utf-8"))


def draft_facts(overview: dict) -> list[dict]:
    facts = fact_pack(overview)
    case = overview.get("case") or {}
    district = (case.get("district") or {}).get("name_en")
    if district:
        facts.append(
            {
                "id": "case:district",
                "kind": "particular",
                "label": "district",
                "value": str(district),
                "document_id": None,
                "needs_attention": False,
            }
        )
    for index, person in enumerate(overview.get("people") or []):
        names = [str(name) for name in person.get("names") or [] if name]
        if len(names) > 1:
            for name_index, name in enumerate(names):
                facts.append(
                    {
                        "id": f"person:{index}:name:{name_index}",
                        "kind": "particular",
                        "label": "name",
                        "value": name,
                        "document_id": None,
                        "needs_attention": True,
                    }
                )
        for leaf, label in PARTICULARS:
            value = person.get(leaf)
            if value is None or str(value).strip() == "":
                continue
            facts.append(
                {
                    "id": f"person:{index}:{label}",
                    "kind": "particular",
                    "label": label,
                    "value": str(value).strip(),
                    "document_id": None,
                    "needs_attention": False,
                }
            )
        for alias_index, alias in enumerate(person.get("aliases") or []):
            if not str(alias).strip():
                continue
            facts.append(
                {
                    "id": f"person:{index}:alias:{alias_index}",
                    "kind": "particular",
                    "label": "alias",
                    "value": str(alias).strip(),
                    "document_id": None,
                    "needs_attention": False,
                }
            )
    for document in overview.get("documents") or []:
        facts.append(
            {
                "id": f"document:{document.get('id')}",
                "kind": "document",
                "label": "document",
                "value": _document_value(document),
                "document_id": str(document.get("id") or ""),
                "needs_attention": False,
            }
        )
    for index, event in enumerate(overview.get("timeline") or []):
        moment = event.get("at")
        shown = moment.isoformat() if isinstance(moment, datetime) else str(moment or "").strip()
        if not shown:
            continue
        facts.append(
            {
                "id": f"timeline:{index}",
                "kind": "timeline",
                "label": str(event.get("kind") or ""),
                "value": shown,
                "document_id": event.get("document_id"),
                "needs_attention": False,
            }
        )
    return facts


def input_hash(facts: list[dict], decisions: list[dict], template: dict) -> str:
    payload = {
        "facts": facts,
        "decisions": [
            {
                "id": item.get("id"),
                "statute_text": item.get("statute_text"),
                "recheck": bool(item.get("recheck")),
            }
            for item in decisions
        ],
        "template": f"{template['id']}:{template['version']}",
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def build_blocks(
    overview: dict,
    decisions: list[dict],
    template: dict,
    narrative: list[dict],
) -> tuple[list[dict], list[dict]]:
    blocks = []
    for spec in template["blocks"]:
        source = spec["source"]
        if source == "fields":
            blocks.append(_fields_block(spec, overview))
        elif source == "people":
            blocks.append(_people_block(spec, overview))
        elif source == "vehicles":
            rows = overview.get("vehicles") or []
            blocks.append(_list_block(spec, rows, ("registration_number", "type")))
        elif source == "seizures":
            rows = overview.get("seizures") or []
            blocks.append(_list_block(spec, rows, ("item", "quantity", "unit"), prefix="seizure"))
        elif source == "sections":
            blocks.append(_sections_block(spec, decisions))
        elif source == "documents":
            blocks.append(_documents_block(spec, overview))
        elif source == "narrative":
            blocks.append(_narrative_block(spec, narrative, overview))
        elif source == "timeline":
            blocks.extend(_timeline_blocks(overview))
        elif source == "blank":
            blocks.append(_blank(spec["id"]))
    return blocks, checklist(overview, blocks, decisions)


def checklist(overview: dict, blocks: list[dict], decisions: list[dict]) -> list[dict]:
    items = []
    for key in overview.get("missing_dates") or []:
        items.append({"code": "missing_date", "key": key})
    for block in blocks:
        if block.get("unresolved"):
            items.append({"code": "unresolved", "block_id": block["id"]})
        if block.get("blank") and block.get("required"):
            items.append({"code": "blank", "block_id": block["id"]})
    excluded = int(overview.get("excluded_count") or 0)
    if excluded:
        items.append({"code": "excluded_documents", "count": excluded})
    if not decisions:
        items.append({"code": "no_accepted_sections"})
    if not any(block["id"] == "witnesses" and not block.get("blank") for block in blocks):
        if any(block["id"] == "witnesses" for block in blocks):
            items.append({"code": "no_witnesses"})
    seizures = next((block for block in blocks if block["id"] == "seizures"), None)
    if seizures is not None and not seizures.get("values"):
        items.append({"code": "no_seizures"})
    return items


def carry_officer_blocks(fresh: list[dict], previous: list[dict], facts: list[dict]) -> list[dict]:
    kept = {block["id"]: block for block in fresh}
    ordered = []
    seen = set()
    for block in previous:
        if block.get("origin") in {"officer-edited", "officer"}:
            copied = dict(block)
            copied["recheck"] = _facts_changed(block, facts)
            if copied["recheck"]:
                copied["previous_values"] = list(block.get("values") or [])
            fresh_block = kept.get(block["id"])
            copied["fresh_text"] = None if fresh_block is None else fresh_block.get("text")
            ordered.append(copied)
            seen.add(block["id"])
            continue
        if block["id"] in kept and block["id"] not in seen:
            ordered.append(kept[block["id"]])
            seen.add(block["id"])
    for block in fresh:
        if block["id"] not in seen:
            ordered.append(block)
    return ordered


def _facts_changed(block: dict, facts: list[dict]) -> bool:
    current = {fact["id"]: fact["value"] for fact in facts}
    for item in block.get("values") or []:
        fact_id = item.get("fact_id")
        if fact_id in current and current[fact_id] != item.get("value"):
            return True
    return False


def _fields_block(spec: dict, overview: dict) -> dict:
    by_key = {field["key"]: field for field in overview.get("fields") or []}
    values = []
    unresolved = False
    lines = []
    case = overview.get("case") or {}
    if "district" in spec.get("keys", []) and case.get("district"):
        district = case["district"]
        label = district.get("name_en") or ""
        if label:
            values.append({"fact_id": "case:district", "label": "district", "value": label})
            lines.append(f"District: {label}")
    for key in spec.get("keys") or []:
        if key == "district" and case.get("district"):
            continue
        field = by_key.get(key)
        if field is None:
            continue
        items = [item for item in field.get("values") or [] if str(item.get("value") or "").strip()]
        if not items:
            continue
        if field.get("needs_attention") and len(items) > 1:
            unresolved = True
        for index, item in enumerate(items):
            fact_id = f"field:{key}:{index}"
            value = str(item["value"]).strip()
            values.append({"fact_id": fact_id, "label": key, "value": value})
            lines.append(f"{key}: {value}")
    block = _filled(spec["id"], lines, values, required=spec.get("required", False))
    block["unresolved"] = unresolved
    if unresolved:
        block["text"] = (block["text"] + "\nUnresolved.").strip()
    return block


def _people_block(spec: dict, overview: dict) -> dict:
    values = []
    lines = []
    unresolved = False
    for index, person in enumerate(overview.get("people") or []):
        names = [str(name) for name in person.get("names") or [] if name]
        if person.get("needs_attention") and len(names) > 1:
            unresolved = True
            for name_index, name in enumerate(names):
                values.append(
                    {"fact_id": f"person:{index}:name:{name_index}", "label": "name", "value": name}
                )
                lines.append(f"Name: {name}")
        elif names:
            joined = " and ".join(names)
            values.append({"fact_id": f"person:{index}", "label": "name", "value": joined})
            lines.append(f"Name: {joined}")
        for alias_index, alias in enumerate(person.get("aliases") or []):
            if not str(alias).strip():
                continue
            alias_text = str(alias).strip()
            values.append(
                {
                    "fact_id": f"person:{index}:alias:{alias_index}",
                    "label": "alias",
                    "value": alias_text,
                }
            )
            lines.append(f"Alias: {alias}")
        for leaf, label in PARTICULARS:
            raw = person.get(leaf)
            if raw is None or str(raw).strip() == "":
                continue
            value = str(raw).strip()
            values.append({"fact_id": f"person:{index}:{label}", "label": label, "value": value})
            lines.append(f"{label}: {value}")
    block = _filled(spec["id"], lines, values, required=spec.get("required", False))
    block["unresolved"] = unresolved
    if unresolved:
        block["text"] = (block["text"] + "\nUnresolved.").strip()
    return block


def _list_block(spec: dict, rows: list[dict], leaves: tuple[str, ...], prefix: str | None = None):
    values = []
    lines = []
    for index, row in enumerate(rows):
        parts = [str(row.get(leaf) or "").strip() for leaf in leaves]
        shown = " ".join(part for part in parts if part)
        if not shown:
            continue
        fact_id = f"{prefix or spec['id'][:-1]}:{index}" if prefix else f"{spec['id']}:{index}"
        if prefix == "seizure":
            fact_id = f"seizure:{index}"
        elif spec["id"] == "vehicles":
            fact_id = f"vehicle:{index}"
        values.append({"fact_id": fact_id, "label": spec["id"], "value": shown})
        lines.append(shown)
    return _filled(spec["id"], lines, values, required=spec.get("required", False))


def _sections_block(spec: dict, decisions: list[dict]) -> dict:
    values = []
    lines = []
    for item in decisions:
        text = str(item.get("statute_text") or "")
        heading = " ".join(
            part for part in (str(item.get("act") or ""), str(item.get("section") or "")) if part
        )
        line = heading
        if text:
            line = f"{heading}\n{text}".strip()
        if item.get("recheck"):
            line = f"{line}\nDecided on earlier facts, re-check."
        source = str(item.get("source") or "")
        if source:
            line = f"{line}\nSource: {source}"
        values.append(
            {
                "fact_id": f"decision:{item.get('id')}",
                "label": "section",
                "value": text,
                "act": item.get("act"),
                "section": item.get("section"),
            }
        )
        lines.append(line)
    return _filled(spec["id"], lines, values, required=spec.get("required", False))


def _documents_block(spec: dict, overview: dict) -> dict:
    values = []
    lines = []
    for document in overview.get("documents") or []:
        filename = str(document.get("filename") or "")
        status = str(document.get("review_status") or "")
        relied = "relied on" if document.get("included") else "not relied on"
        line = f"{filename} — {status} — {relied}"
        values.append(
            {
                "fact_id": f"document:{document.get('id')}",
                "label": "document",
                "value": _document_value(document),
            }
        )
        lines.append(line)
    return _filled(spec["id"], lines, values, required=spec.get("required", False))


def _narrative_block(spec: dict, claims: list[dict], overview: dict) -> dict:
    lines = []
    for claim in claims:
        sentence = str(claim.get("text") or "").strip()
        if sentence:
            lines.append(sentence)
    fact_ids = []
    for claim in claims:
        for fact_id in claim.get("fact_ids") or []:
            if fact_id not in fact_ids:
                fact_ids.append(fact_id)
    known = {fact["id"]: fact["value"] for fact in draft_facts(overview)}
    values = [
        {"fact_id": fact_id, "label": "narrative", "value": known[fact_id]}
        for fact_id in fact_ids
        if fact_id in known
    ]
    text = "\n".join(lines)
    block = _filled(spec["id"], lines, values, required=True)
    block["origin"] = "model"
    block["fact_ids"] = fact_ids
    block["claims"] = claims
    block["generated_text"] = text
    if not text:
        block["blank"] = True
        block["instruction"] = BLANK_INSTRUCTION
    return block


def _timeline_blocks(overview: dict) -> list[dict]:
    blocks = []
    for index, event in enumerate(overview.get("timeline") or []):
        moment = event.get("at")
        if isinstance(moment, datetime):
            shown = moment.isoformat()
        else:
            shown = str(moment or "").strip()
        if not shown:
            continue
        kind = str(event.get("kind") or "")
        text = f"{shown} — {kind}"
        fact_id = f"timeline:{index}"
        blocks.append(
            {
                "id": f"timeline-{index}",
                "origin": "template",
                "required": True,
                "blank": False,
                "unresolved": False,
                "text": text,
                "generated_text": text,
                "values": [{"fact_id": fact_id, "label": kind, "value": shown}],
                "fact_ids": [fact_id],
                "recheck": False,
                "instruction": None,
            }
        )
    if not blocks:
        blocks.append(_blank("timeline"))
    return blocks


def _filled(block_id: str, lines: list[str], values: list[dict], *, required: bool) -> dict:
    text = "\n".join(lines).strip()
    if not text:
        block = _blank(block_id)
        block["required"] = required
        return block
    return {
        "id": block_id,
        "origin": "template",
        "required": required,
        "blank": False,
        "unresolved": False,
        "text": text,
        "generated_text": text,
        "values": values,
        "fact_ids": [item["fact_id"] for item in values],
        "recheck": False,
        "instruction": None,
    }


def _document_value(document: dict) -> str:
    name = document.get("filename")
    status = document.get("review_status")
    included = bool(document.get("included"))
    return f"{name}|{status}|{included}"


def _blank(block_id: str) -> dict:
    return {
        "id": block_id,
        "origin": "template",
        "required": True,
        "blank": True,
        "unresolved": False,
        "text": "",
        "generated_text": "",
        "values": [],
        "fact_ids": [],
        "recheck": False,
        "instruction": BLANK_INSTRUCTION,
    }
