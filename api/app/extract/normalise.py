import re
from datetime import datetime

_VEHICLE = re.compile(r"^[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{4}$")
_PHONE = re.compile(r"^[6-9]\d{9}$")
_SECTION_DIGIT = re.compile(r"\d")
_DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d.%m.%Y",
)

_UNITS = {
    "l": "litre",
    "ltr": "litre",
    "litre": "litre",
    "litres": "litre",
    "liter": "litre",
    "liters": "litre",
    "లీటరు": "litre",
    "లీటర్లు": "litre",
    "లీటర్ల": "litre",
    "bottle": "bottle",
    "bottles": "bottle",
    "btl": "bottle",
    "సీసా": "bottle",
    "సీసాలు": "bottle",
    "kg": "kilogram",
    "kgs": "kilogram",
    "kilogram": "kilogram",
    "kilograms": "kilogram",
    "కిలో": "kilogram",
    "కిలోలు": "kilogram",
    "box": "box",
    "boxes": "box",
    "బాక్సు": "box",
    "బాక్సులు": "box",
}


def check_value(path: str, value: str) -> tuple[str, str | None]:
    leaf = path.rsplit(".", 1)[-1]
    if leaf == "registration_number":
        return _vehicle(value)
    if leaf == "phone":
        return _phone(value)
    if leaf in {"offence_at", "registered_at"}:
        return _when(value)
    if leaf == "unit":
        return _unit(value)
    if leaf == "quantity":
        return _quantity(value)
    if leaf == "age":
        return _age(value)
    if leaf == "section":
        return _section(value)
    return value, None


def _vehicle(value: str) -> tuple[str, str | None]:
    compact = re.sub(r"[\s-]", "", value).upper()
    if _VEHICLE.match(compact):
        return compact, None
    return value, "vehicle registration was not recognised"


def _phone(value: str) -> tuple[str, str | None]:
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if _PHONE.match(digits):
        return digits, None
    return value, "phone number was not recognised"


def _when(value: str) -> tuple[str, str | None]:
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        parsed = None
    if parsed is not None:
        return parsed.isoformat(timespec="minutes"), None
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return parsed.isoformat(timespec="minutes"), None
    return value, "date was not recognised"


def _unit(value: str) -> tuple[str, str | None]:
    key = value.strip().casefold()
    if key in _UNITS:
        return _UNITS[key], None
    return value, "unit was not recognised"


def _quantity(value: str) -> tuple[str, str | None]:
    text = value.strip().replace(",", "")
    try:
        number = float(text)
    except ValueError:
        return value, "quantity was not recognised"
    if number < 0:
        return value, "quantity was not recognised"
    if number.is_integer():
        return str(int(number)), None
    return str(number), None


def _age(value: str) -> tuple[str, str | None]:
    text = value.strip()
    if text.isdigit() and 1 <= int(text) <= 120:
        return str(int(text)), None
    return value, "age was not recognised"


def _section(value: str) -> tuple[str, str | None]:
    text = re.sub(r"\s+", " ", value).strip()
    if _SECTION_DIGIT.search(text):
        return text, None
    return value, "section has no number"
