"""Stable fact ids for one case overview. Linked cases are left out."""

import hashlib
import json

PLAIN = {
    "offence_at": "offence date",
    "registered_at": "registration date",
    "seizure_at": "seizure date",
    "fir_number": "FIR number",
    "place_of_offence": "place of offence",
    "complainant_name": "complainant name",
    "complainant_designation": "complainant designation",
}


def plain_name(key: str) -> str:
    return PLAIN.get(key, str(key).replace("_", " "))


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
                    plain_name(str(field["key"])),
                    value,
                    document_id=item.get("document_id"),
                    needs_attention=bool(field.get("needs_attention")),
                )
            )
    for index, person in enumerate(overview.get("people") or []):
        names = [str(name) for name in person.get("names") or [] if name]
        if not names:
            continue
        facts.append(
            _fact(
                f"person:{index}",
                "person",
                "accused",
                " and ".join(names),
                person_id=person.get("person_id"),
                queue_waiting=bool(person.get("queue_waiting")),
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
        name = plain_name(str(key))
        facts.append(_fact(f"meta:missing:{key}", "meta", name, name))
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
    queue_waiting: bool = False,
) -> dict:
    row = {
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
    if queue_waiting:
        row["queue_waiting"] = True
    return row


def _join(*parts: object) -> str:
    return " ".join(str(part).strip() for part in parts if part)
