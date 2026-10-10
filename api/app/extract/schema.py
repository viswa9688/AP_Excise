from dataclasses import dataclass

_SCALAR_KEYS = (
    "fir_number",
    "offence_at",
    "registered_at",
    "station",
    "district",
    "place_of_offence",
)
_PERSON_KEYS = ("name", "father_name", "age", "address", "phone")
_LEGACY_STRING_KEYS = (
    "fir_number",
    "occurred_at",
    "offence_at",
    "registered_at",
    "station",
    "district",
    "place_of_offence",
    "complainant_or_officer",
)


@dataclass
class Candidate:
    path: str
    value: str
    confidence: float
    source: str
    transliteration: str | None


def response_format() -> dict:
    field = _field_schema()
    optional = {"anyOf": [field, {"type": "null"}]}
    person = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "name": optional,
            "aliases": {"type": "array", "items": field},
            "father_name": optional,
            "age": optional,
            "address": optional,
            "phone": optional,
        },
        "required": ["name", "aliases", "father_name", "age", "address", "phone"],
    }
    vehicle = _pair_schema(("registration_number", "type"))
    seizure = _pair_schema(("item", "quantity", "unit"))
    section = _pair_schema(("act", "section"))
    complainant = _pair_schema(("name", "designation"))
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "fir_number": optional,
            "offence_at": optional,
            "registered_at": optional,
            "station": optional,
            "district": optional,
            "place_of_offence": optional,
            "accused": {"type": "array", "items": person},
            "vehicles": {"type": "array", "items": vehicle},
            "seizures": {"type": "array", "items": seizure},
            "sections": {"type": "array", "items": section},
            "complainant": {"anyOf": [complainant, {"type": "null"}]},
        },
        "required": [
            "fir_number",
            "offence_at",
            "registered_at",
            "station",
            "district",
            "place_of_offence",
            "accused",
            "vehicles",
            "seizures",
            "sections",
            "complainant",
        ],
    }
    return {
        "type": "json_schema",
        "json_schema": {"name": "fir_extraction", "schema": schema, "strict": True},
    }


def parse_payload(payload: object) -> tuple[list[Candidate], list[str]]:
    if not isinstance(payload, dict):
        return [], ["output is not a JSON object"]
    data = _coerce_legacy(payload) if _is_legacy(payload) else payload
    errors: list[str] = []
    found: list[Candidate] = []
    for key in _SCALAR_KEYS:
        _take_field(data.get(key), key, found, errors)
    if data.get("offence_at") is None and data.get("occurred_at") is not None:
        _take_field(data.get("occurred_at"), "offence_at", found, errors)
    _take_people(data.get("accused", []), found, errors)
    _take_rows(data.get("vehicles", []), "vehicles", ("registration_number", "type"), found, errors)
    _take_rows(data.get("seizures", []), "seizures", ("item", "quantity", "unit"), found, errors)
    _take_rows(data.get("sections", []), "sections", ("act", "section"), found, errors)
    complainant = data.get("complainant")
    if complainant is not None:
        _take_rows([complainant], "complainant", ("name", "designation"), found, errors)
    return found, errors


def _field_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "value": {"type": "string"},
            "confidence": {"type": "number"},
            "source": {"type": "string"},
            "transliteration": {"type": ["string", "null"]},
        },
        "required": ["value", "confidence", "source", "transliteration"],
    }


def _pair_schema(keys: tuple[str, ...]) -> dict:
    optional = {"anyOf": [_field_schema(), {"type": "null"}]}
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {key: optional for key in keys},
        "required": list(keys),
    }


def _is_legacy(payload: dict) -> bool:
    if any(isinstance(payload.get(key), str) for key in _LEGACY_STRING_KEYS):
        return True
    accused = payload.get("accused")
    if isinstance(accused, list) and accused and isinstance(accused[0], dict):
        name = accused[0].get("name")
        if name is not None and not isinstance(name, dict):
            return True
    vehicles = payload.get("vehicles")
    if isinstance(vehicles, list) and vehicles and isinstance(vehicles[0], dict):
        if "number" in vehicles[0] and "registration_number" not in vehicles[0]:
            return True
    sections = payload.get("sections")
    if isinstance(sections, list) and sections and isinstance(sections[0], str):
        return True
    return False


def _coerce_legacy(payload: dict) -> dict:
    data = {
        "fir_number": _legacy_field(payload.get("fir_number")),
        "offence_at": _legacy_field(payload.get("offence_at") or payload.get("occurred_at")),
        "registered_at": _legacy_field(payload.get("registered_at")),
        "station": _legacy_field(payload.get("station")),
        "district": _legacy_field(payload.get("district")),
        "place_of_offence": _legacy_field(payload.get("place_of_offence")),
        "accused": [_legacy_person(item) for item in _as_list(payload.get("accused"))],
        "vehicles": [_legacy_vehicle(item) for item in _as_list(payload.get("vehicles"))],
        "seizures": [_legacy_seizure(item) for item in _as_list(payload.get("seizures"))],
        "sections": [_legacy_section(item) for item in _as_list(payload.get("sections"))],
        "complainant": _legacy_complainant(payload),
    }
    return data


def _legacy_field(value: object) -> dict | None:
    if value is None or isinstance(value, (list, dict)):
        return None
    if isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    return {"value": text, "confidence": 0.8, "source": text, "transliteration": None}


def _legacy_person(item: object) -> dict:
    source = item if isinstance(item, dict) else {}
    person = {key: _legacy_field(source.get(key)) for key in _PERSON_KEYS}
    aliases = []
    for alias in _as_list(source.get("aliases")):
        field = _legacy_field(alias)
        if field is not None:
            aliases.append(field)
    person["aliases"] = aliases
    return person


def _legacy_vehicle(item: object) -> dict:
    source = item if isinstance(item, dict) else {}
    number = source.get("registration_number", source.get("number"))
    kind = source.get("type", source.get("description"))
    return {"registration_number": _legacy_field(number), "type": _legacy_field(kind)}


def _legacy_seizure(item: object) -> dict:
    source = item if isinstance(item, dict) else {}
    return {
        "item": _legacy_field(source.get("item")),
        "quantity": _legacy_field(source.get("quantity")),
        "unit": _legacy_field(source.get("unit")),
    }


def _legacy_section(item: object) -> dict:
    if isinstance(item, str):
        return {"act": None, "section": _legacy_field(item)}
    source = item if isinstance(item, dict) else {}
    return {
        "act": _legacy_field(source.get("act")),
        "section": _legacy_field(source.get("section")),
    }


def _legacy_complainant(payload: dict) -> dict | None:
    current = payload.get("complainant")
    if isinstance(current, dict) and "name" in current and isinstance(current.get("name"), dict):
        return current
    text = payload.get("complainant_or_officer")
    field = _legacy_field(text)
    if field is None:
        return None
    return {"name": field, "designation": None}


def _as_list(value: object) -> list:
    if isinstance(value, list):
        return value
    return []


def _take_people(value: object, found: list[Candidate], errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, list):
        errors.append("accused must be a list")
        return
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"accused.{index} must be an object")
            continue
        for key in _PERSON_KEYS:
            _take_field(item.get(key), f"accused.{index}.{key}", found, errors)
        aliases = item.get("aliases", [])
        if aliases is None:
            continue
        if not isinstance(aliases, list):
            errors.append(f"accused.{index}.aliases must be a list")
            continue
        for alias_index, alias in enumerate(aliases):
            _take_field(alias, f"accused.{index}.aliases.{alias_index}", found, errors)


def _take_rows(
    value: object,
    group: str,
    keys: tuple[str, ...],
    found: list[Candidate],
    errors: list[str],
) -> None:
    if value is None:
        return
    if not isinstance(value, list):
        errors.append(f"{group} must be a list")
        return
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"{group}.{index} must be an object")
            continue
        prefix = group if group == "complainant" else f"{group}.{index}"
        for key in keys:
            _take_field(item.get(key), f"{prefix}.{key}", found, errors)


def _take_field(value: object, path: str, found: list[Candidate], errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, dict):
        errors.append(f"{path} must be an object or null")
        return
    raw_value = value.get("value")
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        return
    if isinstance(raw_value, bool) or not isinstance(raw_value, (str, int, float)):
        errors.append(f"{path} value must be text")
        return
    text = str(raw_value).strip()
    if isinstance(raw_value, float) and raw_value.is_integer():
        text = str(int(raw_value))
    source = value.get("source")
    if not isinstance(source, str) or not source.strip():
        errors.append(f"{path} is missing a source quote")
        return
    confidence = value.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        errors.append(f"{path} confidence must be a number")
        return
    score = float(confidence)
    if score < 0 or score > 1:
        errors.append(f"{path} confidence must be between 0 and 1")
        return
    transliteration = value.get("transliteration")
    if transliteration is not None and not isinstance(transliteration, str):
        errors.append(f"{path} transliteration must be text or null")
        return
    latin = transliteration.strip() if isinstance(transliteration, str) else ""
    found.append(
        Candidate(
            path=path,
            value=text,
            confidence=score,
            source=source.strip(),
            transliteration=latin or None,
        )
    )
