"""Districts and Prohibition & Excise stations named in the test register."""

from sqlalchemy.orm import Session

from app.models import District, Station

DISTRICTS = (
    ("EGD", "East Godavari", "తూర్పు గోదావరి"),
    ("ELR", "Eluru", "ఏలూరు"),
)
_DISTRICT_CODES = {name.lower(): code for code, name, _ in DISTRICTS}

# Register spelling -> (code, English name, Telugu name)
STATIONS = {
    "DEVARAPALLI": ("EGD-DVP", "Devarapalli", "దేవరపల్లి"),
    "KORUKONDA": ("EGD-KRK", "Korukonda", "కోరుకొండ"),
    "KOVVURU": ("EGD-KVR", "Kovvuru", "కొవ్వూరు"),
    "NIDADAVOLU": ("EGD-NDV", "Nidadavolu", "నిడదవోలు"),
    "RAJAMAHENDRAVARAM (NORTH)": (
        "EGD-RJN",
        "Rajamahendravaram (North)",
        "రాజమహేంద్రవరం (ఉత్తరం)",
    ),
    "RAJAMAHENDRAVARAM (SOUTH)": (
        "EGD-RJS",
        "Rajamahendravaram (South)",
        "రాజమహేంద్రవరం (దక్షిణం)",
    ),
    "RANGAMPETA": ("EGD-RGP", "Rangampeta", "రంగంపేట"),
    "BHIMADOLE": ("ELR-BMD", "Bhimadole", "భీమడోలు"),
    "CHINTALAPUDI": ("ELR-CTP", "Chintalapudi", "చింతలపూడి"),
    "ELURU": ("ELR-ELR", "Eluru", "ఏలూరు"),
    "JANGAREDDY GUDEM": ("ELR-JRG", "Jangareddygudem", "జంగారెడ్డిగూడెం"),
    "KAIKALURU": ("ELR-KKL", "Kaikaluru", "కైకలూరు"),
    "NUZVID": ("ELR-NZD", "Nuzvid", "నూజివీడు"),
    "POLAVARAM": ("ELR-PLV", "Polavaram", "పోలవరం"),
}


def upsert_districts(db: Session) -> dict[str, District]:
    found = {}
    for code, name_en, name_te in DISTRICTS:
        district = db.query(District).filter(District.code == code).one_or_none()
        if district is None:
            district = District(code=code, name_en=name_en, name_te=name_te)
            db.add(district)
        else:
            district.name_en = name_en
            district.name_te = name_te
        found[code] = district
    db.flush()
    return found


def district_code(name: str) -> str | None:
    return _DISTRICT_CODES.get(name.strip().lower())


def station_for(db: Session, raw: str, district: District, cache: dict[str, Station]) -> Station:
    key = " ".join(raw.upper().split())
    if key in cache:
        return cache[key]
    code, name_en, name_te = STATIONS.get(key) or (
        _fallback_code(district, key),
        key.title(),
        key.title(),
    )
    station = db.query(Station).filter(Station.code == code).one_or_none()
    if station is None:
        station = Station(district_id=district.id, code=code, name_en=name_en, name_te=name_te)
        db.add(station)
        db.flush()
    cache[key] = station
    return station


def _fallback_code(district: District, key: str) -> str:
    letters = "".join(char for char in key if char.isalnum())[:6]
    return f"{district.code}-{letters}"
