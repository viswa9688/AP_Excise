"""Read the station crime register workbook (TESTDATA.xlsx). Standard library only.

The workbook has a title row, two header rows, one row per case, and a closing
"Total:-" row. Columns, left to right:

A S.No, B station and district, C crime number and date, D place of offence,
E nature of the crime, F section of law, G detected by, H arrested accused,
I accused to be arrested, J contraband description, K itemised seizures,
L litres, M kilograms, N count, O vehicles, P latitude, Q longitude.
"""

import re
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_COLUMN = re.compile(r"[A-Z]+")
_ACCUSED_SPLIT = re.compile(r"(A-\d+)\s*-\s*")
_DATE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")
_SEIZURE = re.compile(r"^\s*(.+?)\s*:\s*([\d.]+)\s*([A-Za-z.]+)?\s*$")
_ACT = re.compile(r"\bof\s+((?:AP|A\.P\.|NDPS)[A-Za-z.&\s]*Act,?\s*\d{4})", re.IGNORECASE)
_VEHICLE = re.compile(r"\b(AP|TS|TG)\s*-?\s*(\d{1,2})\s*-?\s*([A-Z]{1,3})?\s*-?\s*(\d{3,4})\b")
_UNITS = {
    "lts": "litres",
    "ltrs": "litres",
    "kgs": "kg",
    "kg": "kg",
    "no": "number",
    "nos": "number",
}


@dataclass
class Accused:
    label: str
    name: str
    address: str
    village: str | None
    mandal: str | None
    arrested: bool
    # Filled in by app.register.people with a fictional identity.
    person_key: str | None = None
    written_as: str | None = None
    relation: str | None = None
    father: str | None = None
    age: int | None = None
    gender: str | None = None
    occupation: str | None = None
    phone: str | None = None


@dataclass
class Seizure:
    item: str
    quantity: str
    unit: str | None


@dataclass
class RegisterRow:
    serial: int
    station: str
    district: str
    crime_number: str
    offence_on: date | None
    place: str
    nature: str
    section_text: str
    act: str | None
    section: str | None
    detected_by: str
    accused: list[Accused] = field(default_factory=list)
    description: str = ""
    seizures: list[Seizure] = field(default_factory=list)
    litres: float = 0.0
    kilograms: float = 0.0
    count: float = 0.0
    vehicle_count: int = 0
    vehicle_numbers: list[str] = field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None


def read_register(path: Path) -> list[RegisterRow]:
    rows = []
    for cells in _sheet_rows(path):
        row = parse_row(cells)
        if row is not None:
            rows.append(row)
    return rows


def parse_row(cells: dict[str, str]) -> RegisterRow | None:
    serial = _clean(cells.get("A"))
    if not serial.isdigit():
        return None
    station, district = _station(cells.get("B"))
    crime_number, offence_on = _crime(cells.get("C"))
    if not station or not crime_number:
        return None
    section_text = _one_line(cells.get("F"))
    act, section = split_section(section_text)
    description = _clean(cells.get("J"))
    return RegisterRow(
        serial=int(serial),
        station=station,
        district=district,
        crime_number=crime_number,
        offence_on=offence_on,
        place=_place(cells.get("D")),
        nature=_one_line(cells.get("E")),
        section_text=section_text,
        act=act,
        section=section,
        detected_by=_one_line(cells.get("G")),
        accused=[
            *parse_accused(cells.get("H"), arrested=True),
            *parse_accused(cells.get("I"), arrested=False),
        ],
        description=description,
        seizures=parse_seizures(cells.get("K")),
        litres=_number(cells.get("L")),
        kilograms=_number(cells.get("M")),
        count=_number(cells.get("N")),
        vehicle_count=int(_number(cells.get("O"))),
        vehicle_numbers=vehicle_numbers(description),
        latitude=_coordinate(cells.get("P"), -90, 90),
        longitude=_coordinate(cells.get("Q"), -180, 180),
    )


def parse_accused(text: str | None, *, arrested: bool) -> list[Accused]:
    body = _clean(text)
    if not body:
        return []
    parts = _ACCUSED_SPLIT.split(body)
    found = []
    for index in range(1, len(parts) - 1, 2):
        label = parts[index]
        entry = _one_line(parts[index + 1]).rstrip(" .,")
        if not entry:
            continue
        name, _, address = entry.partition(", R/o")
        name = name.strip(" ,")
        address = address.strip(" ,.")
        if not name:
            continue
        found.append(
            Accused(
                label=label,
                name=name,
                address=address,
                village=_marked(address, "V"),
                mandal=_marked(address, "M"),
                arrested=arrested,
            )
        )
    return found


def parse_seizures(text: str | None) -> list[Seizure]:
    found = []
    for piece in _clean(text).split(","):
        match = _SEIZURE.match(piece)
        if not match:
            continue
        item, quantity, unit = match.groups()
        amount = float(quantity)
        if amount <= 0:
            continue
        shown = f"{amount:g}"
        found.append(Seizure(item=item.strip(), quantity=shown, unit=_unit(unit)))
    return found


def split_section(text: str) -> tuple[str | None, str | None]:
    """Turn 'u/s 7-B r/w 8-B of AP Prohibition Act, 1995' into its act and section."""
    if not text:
        return None, None
    match = _ACT.search(text)
    act = " ".join(match.group(1).split()) if match else None
    body = text[: match.start()] if match else text
    body = re.sub(r"^\s*u/s\.?\s*", "", body, flags=re.IGNORECASE)
    body = re.sub(r"^[-\s]*r/w\s*", "", body, flags=re.IGNORECASE)
    section = " ".join(body.split()).strip(" ,-") or None
    return act, section


def vehicle_numbers(text: str) -> list[str]:
    found: list[str] = []
    for match in _VEHICLE.finditer(text.upper()):
        state, rto, series, number = match.groups()
        value = " ".join(part for part in (state, rto.zfill(2), series, number) if part)
        if value not in found:
            found.append(value)
    return found


def _sheet_rows(path: Path):
    with zipfile.ZipFile(path) as archive:
        shared = _shared_strings(archive)
        sheet = _first_sheet(archive)
        root = ElementTree.fromstring(archive.read(sheet))
    data = root.find(f"{_NS}sheetData")
    if data is None:
        return
    for row in data:
        cells: dict[str, str] = {}
        for cell in row:
            reference = cell.get("r") or ""
            column = _COLUMN.match(reference)
            if column is None:
                continue
            cells[column.group(0)] = _cell_value(cell, shared)
        yield cells


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
    return ["".join(node.text or "" for node in item.iter(f"{_NS}t")) for item in root]


def _first_sheet(archive: zipfile.ZipFile) -> str:
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {item.get("Id"): item.get("Target") or "" for item in rels}
    sheets = workbook.find(f"{_NS}sheets")
    if sheets is None or len(sheets) == 0:
        raise ValueError("The workbook has no sheets.")
    target = targets.get(sheets[0].get(_REL), "").lstrip("/")
    return target if target.startswith("xl/") else f"xl/{target}"


def _cell_value(cell, shared: list[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(node.text or "" for node in cell.iter(f"{_NS}t"))
    value = cell.find(f"{_NS}v")
    text = value.text if value is not None and value.text else ""
    if kind == "s" and text.isdigit():
        index = int(text)
        return shared[index] if index < len(shared) else ""
    return text


def _station(text: str | None) -> tuple[str, str]:
    lines = [line.strip() for line in _clean(text).splitlines() if line.strip()]
    if not lines:
        return "", ""
    station = lines[0]
    district = lines[-1] if len(lines) > 1 else ""
    district = re.sub(r"\s+District$", "", district, flags=re.IGNORECASE)
    return station, district


def _crime(text: str | None) -> tuple[str, date | None]:
    lines = [line.strip() for line in _clean(text).splitlines() if line.strip()]
    if not lines:
        return "", None
    number = lines[0]
    when = None
    match = _DATE.search(" ".join(lines[1:]))
    if match:
        day, month, year = (int(part) for part in match.groups())
        try:
            when = date(year, month, day)
        except ValueError:
            when = None
    return number, when


def _place(text: str | None) -> str:
    parts = [part.strip() for part in _one_line(text).split(",")]
    kept: list[str] = []
    for part in parts:
        if not part or part == "-" or part in kept:
            continue
        kept.append(part)
    return ", ".join(kept)


def _marked(address: str, mark: str) -> str | None:
    match = re.search(rf"([^,()]+?)\s*\({mark}\)", address)
    return match.group(1).strip() if match else None


def _unit(text: str | None) -> str | None:
    if not text:
        return None
    key = text.strip(" .").lower()
    return _UNITS.get(key, key)


def _number(text: str | None) -> float:
    try:
        return float(_clean(text) or 0)
    except ValueError:
        return 0.0


def _coordinate(text: str | None, low: float, high: float) -> float | None:
    try:
        value = float(_clean(text))
    except ValueError:
        return None
    if value == 0 or value < low or value > high:
        return None
    return round(value, 6)


def _clean(text: str | None) -> str:
    return (text or "").replace("\xa0", " ").strip()


def _one_line(text: str | None) -> str:
    return " ".join(_clean(text).split())
