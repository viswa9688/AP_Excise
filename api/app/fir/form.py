"""Lay out a case's reviewed facts as the Prohibition & Excise u-FIR form.

The items follow the department's blank "FIRST INFORMATION REPORT (Under
Section 173 BNSS-2023)". Values come only from the case overview: reviewed
document fields and the register details on the case. Anything not recorded
stays blank for the officer to fill in. No model calls.
"""

from datetime import date

TITLE = "FIRST INFORMATION REPORT"
SUBTITLE = "(Under Section 173 BNSS-2023)"
FORMAT_ID = "ufir-bnss173-v1"
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def fir_form(overview: dict) -> dict:
    case = overview.get("case") or {}
    values = _field_values(overview)
    station = _station(case, values)
    district = ((case.get("district") or {}).get("name_en")) or _value(values, "district")
    offence = _value(values, "offence_at") or _iso(case.get("offence_on"))
    items = [
        _item(
            "1",
            "Station and FIR",
            [
                _line("District", district),
                _line("P&E Station", station),
                _line("FIR No. & Year", case.get("fir_number") or _value(values, "fir_number")),
                _line("Date & Time of FIR", _value(values, "registered_at")),
            ],
        ),
        _item("2", "Acts & Sections", _sections(overview)),
        _item(
            "3",
            "Occurrence of offence",
            [
                _line("Day", _weekday(offence)),
                _line("Date & Time", offence),
                _line("Information received at P&E Station", _value(values, "registered_at")),
                _line("GD Entry Ref. No.", _value(values, "gd_entry")),
            ],
        ),
        _item(
            "4",
            "Type of information",
            [_line("Type of information", _value(values, "information_type"))],
        ),
        _item(
            "5",
            "Place of occurrence",
            [
                _line(
                    "Direction and distance from P&E Station",
                    _value(values, "distance_from_station"),
                ),
                _line("Address", _value(values, "place_of_offence")),
                _line("Map position", _position(case)),
            ],
        ),
        _item(
            "6",
            "Complainant / Informant / Detecting Officer",
            [
                _line("Name", _value(values, "complainant.name")),
                _line("Designation", _value(values, "complainant.designation")),
                _line(
                    "Detected by",
                    _value(values, "detected_by") or case.get("detected_by"),
                ),
            ],
        ),
        _item(
            "7",
            "Details of known / suspected / unknown accused with full particulars",
            _accused(overview),
        ),
        _item("8", "Reasons for delay in reporting, if any", [_line("Reasons", None)]),
        _item("9", "Particulars of properties involved", _properties(overview)),
        _item(
            "10",
            "Total value of the properties involved",
            [_line("Total value (₹)", _value(values, "property_value"))],
        ),
        _item(
            "11",
            "Inquest Report / U.D. Case No., if any",
            [_line("Inquest Report / U.D. Case No.", None)],
        ),
        _item(
            "12",
            "First Information contents",
            [_line("Contents", _contents(case, values))],
        ),
        _item(
            "13",
            "Action taken",
            [
                _line(
                    "Action taken",
                    _value(values, "action_taken"),
                    hint=(
                        "Since the above information reveals commission of offence(s) u/s as "
                        "mentioned at item No. 2: registered the case and took up the "
                        "investigation / directed the I.O. / refused / transferred."
                    ),
                ),
            ],
        ),
    ]
    filled = sum(1 for item in items for line in item["lines"] if line["value"])
    total = sum(len(item["lines"]) for item in items)
    return {
        "format": FORMAT_ID,
        "title": TITLE,
        "subtitle": SUBTITLE,
        "case_id": case.get("id"),
        "fir_number": case.get("fir_number"),
        "items": items,
        "filled": filled,
        "total": total,
        "attention": [
            line["label"] for item in items for line in item["lines"] if line.get("needs_attention")
        ],
        "closing": [
            "F.I.R. read over to the complainant / informant, admitted to be correctly "
            "recorded and a copy given to the complainant / informant, free of cost.",
        ],
        "signatures": [
            "Signature of the Officer in charge, Proh. & Excise Station",
            "Signature / Thumb impression of the complainant / informant",
            "Date and time of dispatch to the court",
        ],
    }


def _field_values(overview: dict) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for field in overview.get("fields") or []:
        key = str(field.get("key") or "")
        values = [
            str(item.get("value")).strip()
            for item in field.get("values") or []
            if item.get("source") != "case" and str(item.get("value") or "").strip()
        ]
        if key and values:
            found[key] = list(dict.fromkeys(values))
    return found


def _value(values: dict[str, list[str]], key: str) -> str | None:
    found = values.get(key) or []
    return found[0] if found else None


def _line(label: str, value: object, *, hint: str | None = None, attention=False) -> dict:
    text = str(value).strip() if value not in (None, "") else None
    return {"label": label, "value": text or None, "hint": hint, "needs_attention": attention}


def _item(number: str, heading: str, lines: list[dict]) -> dict:
    return {"number": number, "heading": heading, "lines": lines}


def _station(case: dict, values: dict[str, list[str]]) -> str | None:
    station = case.get("station") or {}
    return station.get("name_en") or _value(values, "station")


def _sections(overview: dict) -> list[dict]:
    lines = []
    for row in overview.get("sections") or []:
        act = _row_value(row, "act")
        section = _row_value(row, "section")
        if not act and not section:
            continue
        text = f"u/s {section}" if section else ""
        if act:
            text = f"{text} of {act}".strip()
        lines.append(_line("Sections", text))
    return lines or [_line("Sections", None)]


def _accused(overview: dict) -> list[dict]:
    lines = []
    for index, person in enumerate(overview.get("people") or [], start=1):
        status = person.get("arrest_status")
        label = f"A-{index}" + (f" ({status})" if status else "")
        names = [name for name in person.get("names") or [] if name]
        lines.append(
            _line(
                label,
                " / ".join(names) or person.get("name"),
                attention=bool(person.get("needs_attention")),
            )
        )
        for key, text in (
            ("aliases", "Aliases"),
            ("father_name", "Guardian name"),
            ("gender", "Gender"),
            ("age", "Age"),
            ("caste", "Caste"),
            ("occupation", "Occupation"),
            ("address", "Address"),
            ("phone", "Mobile"),
        ):
            value = person.get(key)
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value if item)
            if value:
                lines.append(_line(f"{label} {text}", value))
    return lines or [_line("Accused", None)]


def _properties(overview: dict) -> list[dict]:
    lines = []
    for index, row in enumerate(overview.get("seizures") or [], start=1):
        item = _row_value(row, "item")
        quantity = _row_value(row, "quantity")
        unit = _row_value(row, "unit")
        amount = " ".join(part for part in (quantity, unit) if part)
        text = f"{item}: {amount}" if item and amount else item or amount
        if text:
            lines.append(_line(f"Property {index}", text))
    for index, row in enumerate(overview.get("vehicles") or [], start=1):
        number = _row_value(row, "registration_number")
        kind = _row_value(row, "type")
        text = " ".join(part for part in (kind, number) if part)
        if text:
            lines.append(_line(f"Vehicle {index}", text))
    lines.append(
        _line(
            "Sample",
            None,
            hint="One bottle of ___ ml of ___ taken as sample from ___ capacity bottle.",
        )
    )
    return lines


def _row_value(row: dict, leaf: str) -> str | None:
    value = row.get(leaf)
    return str(value).strip() or None if value else None


def _contents(case: dict, values: dict[str, list[str]]) -> str | None:
    parts = []
    if case.get("nature_of_crime"):
        parts.append(f"Nature of the crime: {case['nature_of_crime']}.")
    if case.get("source") == "register" and case.get("title"):
        parts.append(f"Contraband seized: {case['title']}")
    return " ".join(parts) or None


def _position(case: dict) -> str | None:
    lat, lng = case.get("latitude"), case.get("longitude")
    if lat is None or lng is None:
        return None
    return f"{lat}, {lng}"


def _iso(value: object) -> str | None:
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if value else None


def _weekday(value: str | None) -> str | None:
    if not value or len(value) < 10:
        return None
    try:
        return _DAYS[date.fromisoformat(value[:10]).weekday()]
    except ValueError:
        return None
