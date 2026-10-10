"""Stable fact ids for one case overview. Linked cases are left out."""

import hashlib
import json


def fact_pack(overview: dict) -> list[dict]:
    facts: list[dict] = []
    for field in overview.get("fields") or []:
        for index, item in enumerate(field.get("values") or []):
            value = str(item.get("value") or "").strip()
            if not value:
                continue
            facts.append(
                _fact(
                    f"field:{field['key']}:{index}",
                    "field",
                    field["key"],
                    value,
                    document_id=item.get("document_id"),
                    needs_attention=bool(field.get("needs_attention")),
                )
            )
    for index, person in enumerate(overview.get("people") or []):
        names = [str(name) for name in person.get("names") or [] if name]
        bits = list(names)
        for leaf in ("father_name", "age", "address", "phone"):
            if person.get(leaf):
                bits.append(str(person[leaf]))
        bits.extend(str(alias) for alias in person.get("aliases") or [] if alias)
        if not bits:
            continue
        attention = names if person.get("needs_attention") and len(names) > 1 else []
        facts.append(
            _fact(
                f"person:{index}",
                "person",
                "person",
                " ".join(bits),
                needs_attention=bool(attention),
                attention_values=attention,
                person_id=person.get("person_id"),
            )
        )
    for index, row in enumerate(overview.get("vehicles") or []):
        value = _join(row.get("registration_number"), row.get("type"))
        if value:
            facts.append(_fact(f"vehicle:{index}", "vehicle", "vehicle", value))
    for index, row in enumerate(overview.get("seizures") or []):
        value = _join(row.get("item"), row.get("quantity"), row.get("unit"))
        if not value:
            continue
        facts.append(
            _fact(
                f"seizure:{index}",
                "seizure",
                "seizure",
                value,
                possible_duplicate=list(row.get("possible_duplicate") or []),
                item=str(row.get("item") or ""),
                quantity=str(row.get("quantity") or ""),
            )
        )
    for index, row in enumerate(overview.get("sections") or []):
        value = _join(row.get("act"), row.get("section"))
        if value:
            facts.append(_fact(f"section:{index}", "section", "section", value))
    facts.append(
        _fact(
            "meta:excluded",
            "meta",
            "excluded_documents",
            str(overview.get("excluded_count") or 0),
        )
    )
    for key in overview.get("missing_dates") or []:
        facts.append(_fact(f"meta:missing:{key}", "meta", str(key), str(key)))
    return facts


def pack_hash(facts: list[dict]) -> str:
    payload = json.dumps(facts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _fact(
    fact_id: str,
    kind: str,
    label: str,
    value: str,
    *,
    document_id: str | None = None,
    needs_attention: bool = False,
    possible_duplicate: list | None = None,
    attention_values: list | None = None,
    person_id: str | None = None,
    item: str = "",
    quantity: str = "",
) -> dict:
    return {
        "id": fact_id,
        "kind": kind,
        "label": label,
        "value": value,
        "document_id": document_id,
        "needs_attention": needs_attention,
        "possible_duplicate": possible_duplicate or [],
        "attention_values": attention_values or [],
        "person_id": person_id,
        "item": item,
        "quantity": quantity,
    }


def _join(*parts: object) -> str:
    return " ".join(str(part).strip() for part in parts if part)
