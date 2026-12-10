"""Give the register's placeholder accused fictional identities, and plant repeat offenders.

The test register names every accused "Test Accused-N". This module:

1. gives each distinct placeholder + village a fictional Telugu-style identity
   written the way FIRs do: name, S/o or W/o, age, occupation;
2. plants gangs and habitual offenders who come back across several cases at
   their station, sharing phone numbers and vehicles, so the People and
   Network pages have real links to show;
3. plants a few suppliers who are caught with more than one gang, which ties
   the gangs together in the network graph;
4. records some planted appearances under another spelling ("K. Venkata Ramana",
   "Venkata Ramana Kona", "Kona Venkata Ramanna") as a separate, unlinked
   person. The import's matcher has to find them.

Every name, phone number and vehicle number is made up. The result is fixed
for a given seed, so a reload gives the same people.
"""

import random
from collections import defaultdict
from dataclasses import dataclass, field

from app.register.parse import Accused, RegisterRow

SEED = 1968
GANGS = 55
HABITUAL = 30
SUPPLIERS = 12
# Habitual offenders who are booked at two or three stations, under a different
# spelling at each. A few cross into another district.
TRAVELLERS = 24
CROSS_DISTRICT_EVERY = 4
# The register reuses a few filler names ("Test Accused-4") for thousands of
# unrelated accused. Names used more often than this are one person per case.
FILLER_USES = 50

SURNAMES = (
    "Kona",
    "Gandi",
    "Bonu",
    "Pilla",
    "Kurasala",
    "Mutyala",
    "Chinta",
    "Gorle",
    "Yalla",
    "Neelapu",
    "Kandula",
    "Boddu",
    "Ganta",
    "Jakka",
    "Nalli",
    "Pothula",
    "Sirra",
    "Thota",
    "Uppala",
    "Vasamsetti",
    "Addala",
    "Bandaru",
    "Chikkala",
    "Dasari",
    "Eluri",
    "Gollapalli",
    "Indukuri",
    "Jampana",
    "Kakara",
    "Lanka",
    "Madasu",
    "Nakka",
    "Paidi",
    "Reddi",
    "Sadhu",
    "Tadi",
    "Veeramalla",
    "Yerra",
    "Allu",
    "Bethamsetti",
    "Chittiboina",
    "Dangeti",
    "Gubbala",
    "Kalidindi",
    "Koppisetti",
    "Malla",
    "Nalla",
    "Palla",
    "Rayudu",
    "Samireddy",
    "Tummalapalli",
    "Vadlamudi",
    "Akula",
    "Bhimavarapu",
    "Duvvuri",
    "Gedela",
    "Kotipalli",
    "Mandapati",
    "Nidadavolu",
    "Pandiri",
    "Ravada",
    "Sunkara",
    "Valluri",
    "Kancharla",
    "Mylapalli",
    "Bandi",
    "Goli",
    "Karri",
    "Medapati",
    "Pekkeri",
    "Sakhamuri",
    "Tamarapalli",
    "Undavalli",
)
MALE = (
    "Venkata Ramana",
    "Satyanarayana",
    "Appa Rao",
    "Srinivasa Rao",
    "Nagaraju",
    "Raju",
    "Durga Prasad",
    "Suribabu",
    "Ramakrishna",
    "Chinna Rao",
    "Lova Raju",
    "Veerababu",
    "Prasad",
    "Ganesh",
    "Naga Babu",
    "Simhachalam",
    "Yesu Babu",
    "Krishna",
    "Ravi Kumar",
    "Satish",
    "Srinu",
    "Venkatesh",
    "Ramesh",
    "Suresh",
    "Mahesh",
    "Bhaskar",
    "Kanaka Rao",
    "Narasimha Murthy",
    "Sambasiva Rao",
    "Koteswara Rao",
    "Subba Rao",
    "Rambabu",
    "Sivaji",
    "Anjaneyulu",
    "Gopal",
    "Chanti",
    "Bujji Babu",
    "Pydiraju",
    "Ammiraju",
    "Tataji",
    "Nookaraju",
    "Venkanna",
    "Apparao",
    "Peddiraju",
    "Murali",
    "Kiran Kumar",
    "Pavan Kumar",
    "Sai Kumar",
    "Dinesh",
    "Raghu",
    "Jagadeesh",
    "Eswara Rao",
    "Mohan Rao",
    "Seetharam",
)
FEMALE = (
    "Lakshmi",
    "Durga",
    "Satyavathi",
    "Mangamma",
    "Ramanamma",
    "Nookaratnam",
    "Kanaka Durga",
    "Venkata Lakshmi",
    "Padma",
    "Annapurna",
    "Rani",
    "Sujatha",
    "Bhavani",
    "Parvathi",
    "Ratnam",
    "Seetha",
    "Varalakshmi",
    "Nagamani",
    "Suseela",
    "Appalanarasamma",
)
OCCUPATIONS = {
    "toddy": ("Toddy tapper", "Toddy tapper", "Agricultural labourer"),
    "jaggery": ("Agricultural labourer", "Coolie", "Farmer", "Petty shop owner"),
    "id": ("Coolie", "Agricultural labourer", "Auto driver", "Farmer", "Daily wage worker"),
    "default": (
        "Coolie",
        "Auto driver",
        "Lorry driver",
        "Petty shop owner",
        "Agricultural labourer",
        "Daily wage worker",
        "Fisherman",
        "Mason",
        "Tractor driver",
        "Unemployed",
    ),
}
FEMALE_SHARE = 0.08
VEHICLE_SERIES = ("AP 05", "AP 37", "AP 39", "AP 35", "AP 31")


@dataclass
class Identity:
    key: str
    name: str
    relation: str
    father: str
    gender: str
    born: int
    occupation: str
    address: str
    village: str | None
    mandal: str | None
    phone: str | None = None
    variant: str | None = None
    vehicles: list[str] = field(default_factory=list)


def personify(rows: list[RegisterRow], seed: int = SEED) -> dict:
    """Rewrite the accused in place. Returns counts for the import summary."""
    rng = random.Random(seed)
    used_names: dict[str, set[str]] = defaultdict(set)
    planted = _plant(rows, rng, used_names)
    identities: dict[tuple[str, ...], Identity] = {}
    uses: dict[str, int] = defaultdict(int)
    for row in rows:
        for accused in row.accused:
            if not accused.person_key:
                uses[accused.name.lower()] += 1
    for row in rows:
        year = row.offence_on.year if row.offence_on else 2025
        for accused in row.accused:
            if accused.person_key:
                continue
            place = (accused.village or accused.address or "").lower()
            key: tuple[str, ...] = (accused.name.lower(), place)
            if uses[key[0]] > FILLER_USES:
                key = (*key, row.station, row.crime_number, accused.label)
            identity = identities.get(key)
            if identity is None:
                person_rng = random.Random(f"{seed}:{':'.join(key)}")
                identity = _identity(
                    person_rng, f"p{len(identities)}", accused, row.nature, used_names
                )
                identities[key] = identity
            _apply(accused, identity, year)
    return {"planted_people": planted, "people_named": len(identities) + planted}


def _plant(rows: list[RegisterRow], rng: random.Random, used_names) -> int:
    by_station: dict[str, list[RegisterRow]] = defaultdict(list)
    for row in rows:
        if row.accused and row.offence_on:
            by_station[row.station].append(row)
    stations = sorted(name for name, items in by_station.items() if len(items) >= 40)
    if not stations:
        return 0
    taken: set[int] = set()
    planted = 0
    groups: list[tuple[str, list[Identity]]] = []
    for number in range(GANGS + HABITUAL):
        station = stations[number % len(stations)]
        pool = [row for row in by_station[station] if id(row) not in taken]
        if len(pool) < 10:
            continue
        home = rng.choice(pool).accused[0]
        size = 1 if number >= GANGS else rng.choice((2, 2, 3, 3, 4))
        members = []
        for index in range(size):
            identity = _identity(rng, f"g{number}m{index}", home, "", used_names)
            roll = rng.random()
            if index == 0 or roll < 0.35:
                identity.phone = _phone(rng)
            elif roll < 0.7:
                # Gang members often give the leader's number.
                identity.phone = members[0].phone

            if rng.random() < 0.3:
                identity.variant = _variant(identity.name, rng)
            members.append(identity)
        vehicle = _vehicle(rng) if rng.random() < 0.6 else None
        cases = rng.sample(pool, k=min(len(pool), rng.randint(3, 8)))
        for row in cases:
            taken.add(id(row))
            crew = [members[0], *[m for m in members[1:] if rng.random() < 0.65]]
            row.accused = [
                _planted_accused(row, member, index, rng) for index, member in enumerate(crew)
            ]
            if vehicle and rng.random() < 0.45:
                row.vehicle_numbers = [vehicle]
                row.vehicle_count = max(row.vehicle_count, 1)
        groups.append((station, members))
        planted += len(members)
    # Suppliers: one person caught with two or three different gangs at the same station.
    gangs_by_station: dict[str, list[list[Identity]]] = defaultdict(list)
    for station, members in groups:
        if len(members) > 1:
            gangs_by_station[station].append(members)
    candidates = [station for station, items in gangs_by_station.items() if len(items) >= 2]
    for number in range(SUPPLIERS):
        if not candidates:
            break
        station = candidates[number % len(candidates)]
        gangs = gangs_by_station[station]
        source = rng.choice(gangs)[0]
        supplier = _identity(rng, f"s{number}", _as_accused(source), "", used_names)
        supplier.phone = _phone(rng)
        supplier.occupation = rng.choice(("Lorry driver", "Petty shop owner", "Auto driver"))
        for gang in rng.sample(gangs, k=min(len(gangs), rng.choice((2, 3)))):
            leader = gang[0].key
            gang_rows = [
                row
                for row in by_station[station]
                if any(item.person_key == leader for item in row.accused)
            ]
            for row in rng.sample(gang_rows, k=min(len(gang_rows), rng.choice((1, 2)))):
                row.accused.append(_planted_accused(row, supplier, len(row.accused), rng))
        planted += 1
    planted += _plant_travellers(rows, by_station, taken, rng, used_names)
    return planted


def _plant_travellers(rows, by_station, taken: set[int], rng, used_names) -> int:
    """Offenders booked at several stations. Each station wrote the name its own way."""
    stations_by_district: dict[str, list[str]] = defaultdict(list)
    for station, items in sorted(by_station.items()):
        if len(items) >= 40:
            stations_by_district[items[0].district].append(station)
    districts = sorted(name for name, items in stations_by_district.items() if len(items) >= 2)
    if not districts:
        return 0
    planted = 0
    for number in range(TRAVELLERS):
        district = districts[number % len(districts)]
        route = rng.sample(stations_by_district[district], k=min(3, rng.choice((2, 3))))
        others = [name for name in districts if name != district]
        if number % CROSS_DISTRICT_EVERY == 0 and others:
            route[-1] = rng.choice(stations_by_district[rng.choice(others)])
        pool = [row for row in by_station[route[0]] if id(row) not in taken]
        if not pool:
            continue
        identity = _identity(rng, f"t{number}", rng.choice(pool).accused[0], "", used_names)
        identity.phone = _phone(rng)
        spellings = _spellings(identity.name, rng, len(route))
        for stop, station in enumerate(route):
            free = [row for row in by_station[station] if id(row) not in taken]
            for row in rng.sample(free, k=min(len(free), rng.randint(1, 3))):
                taken.add(id(row))
                accused = _planted_accused(row, identity, 0, rng, variant=False)
                if stop:
                    accused.written_as = spellings[stop]
                    if rng.random() < 0.5:
                        accused.address = _respell_place(accused.address)
                    if rng.random() < 0.5:
                        # A new number at the new place. Name and father still match.
                        accused.phone = None
                # One person per station: each station kept its own record of him.
                accused.person_key = f"{identity.key}~{station}"
                row.accused = [accused, *row.accused[1:]]
        planted += 1
    return planted


def _spellings(name: str, rng, count: int) -> list[str]:
    found = [name]
    for _ in range(20):
        if len(found) >= count:
            break
        variant = _variant(name, rng)
        if variant not in found:
            found.append(variant)
    while len(found) < count:
        found.append(found[-1])
    return found


def _respell_place(address: str | None) -> str | None:
    """'Thupakulagudem (V)' -> 'Tupakulagudem (V)': drop an h, or double a letter."""
    if not address:
        return address
    village, _, rest = address.partition(" ")
    if "h" in village[1:]:
        changed = village[0] + village[1:].replace("h", "", 1)
    elif "ee" in village:
        changed = village.replace("ee", "i", 1)
    else:
        changed = village[:2] + village[1] + village[2:]
    return f"{changed} {rest}".strip()


def _identity(rng, key: str, accused: Accused, nature: str, used_names) -> Identity:
    place = (accused.village or accused.address or "").lower()
    female = rng.random() < FEMALE_SHARE
    for _ in range(20):
        surname = rng.choice(SURNAMES)
        given = rng.choice(FEMALE if female else MALE)
        name = f"{surname} {given}"
        if name not in used_names[place]:
            break
    used_names[place].add(name)
    if female:
        relation = rng.choice(("W/o", "W/o", "D/o"))
        father = f"{surname} {rng.choice(MALE)}"
    else:
        relation = "S/o"
        father = f"{surname} {rng.choice(MALE)}"
    lowered = nature.lower()
    kind = (
        "toddy"
        if "toddy" in lowered
        else "jaggery"
        if "jaggery" in lowered
        else ("id" if "distilled" in lowered else "default")
    )
    return Identity(
        key=key,
        name=name,
        relation=relation,
        father=father,
        gender="Female" if female else "Male",
        born=2025 - rng.randint(21, 64),
        occupation=rng.choice(OCCUPATIONS[kind]),
        address=accused.address,
        village=accused.village,
        mandal=accused.mandal,
    )


def _planted_accused(
    row: RegisterRow, identity: Identity, index: int, rng, *, variant: bool = True
) -> Accused:
    year = row.offence_on.year if row.offence_on else 2025
    accused = Accused(
        label=f"A-{index + 1}",
        name=identity.name,
        address=identity.address,
        village=identity.village,
        mandal=identity.mandal,
        arrested=rng.random() < 0.7,
    )
    _apply(accused, identity, year)
    if variant and identity.variant and rng.random() < 0.4:
        # The station wrote another spelling. Nothing links it yet: the matcher
        # has to find it, and an officer has to confirm it.
        accused.written_as = identity.variant
        accused.person_key = f"{identity.key}~{row.station}~{row.crime_number}"
    return accused


def _apply(accused: Accused, identity: Identity, year: int) -> None:
    accused.person_key = identity.key
    accused.name = identity.name
    accused.relation = identity.relation
    accused.father = identity.father
    accused.age = year - identity.born
    accused.gender = identity.gender
    accused.occupation = identity.occupation
    accused.phone = identity.phone


def _as_accused(identity: Identity) -> Accused:
    return Accused(
        label="A-1",
        name=identity.name,
        address=identity.address,
        village=identity.village,
        mandal=identity.mandal,
        arrested=True,
    )


# Spellings stations commonly use for the same given name.
SPELLINGS = {
    "Srinivasa": "Sreenivasa",
    "Lakshmi": "Laxmi",
    "Ramana": "Ramanna",
    "Satyanarayana": "Sathyanarayana",
    "Venkateswara": "Venkateshwara",
    "Suri": "Soori",
    "Krishna": "Krishnaa",
    "Prasad": "Prasadh",
    "Ramulu": "Raamulu",
    "Babu": "Baabu",
    "Durga": "Dhurga",
    "Lova": "Lovaa",
    "Koteswara": "Koteshwara",
    "Eswara": "Easwara",
    "Seetharam": "Sitaram",
    "Jagadeesh": "Jagadish",
    "Nagaraju": "Nagaraaju",
    "Subba": "Suba",
}


def _variant(name: str, rng) -> str:
    """Another way a station might write the same name.

    'Kona Venkata Ramana' -> 'K. Venkata Ramana', 'Venkata Ramana Kona' or
    'Kona Venkata Ramanna'.
    """
    surname, _, given = name.partition(" ")
    respelled = " ".join(SPELLINGS.get(part, part) for part in given.split())
    styles = [f"{surname[0]}. {given}", f"{given} {surname}"]
    if respelled != given:
        styles += [f"{surname} {respelled}"] * 2
    else:
        styles.append(f"{surname} {given.replace('i', 'ee', 1)}" if "i" in given else styles[0])
    return rng.choice(styles)


def _phone(rng) -> str:
    return f"9{rng.randint(100000000, 999999999)}"


def _vehicle(rng) -> str:
    letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(2))
    return f"{rng.choice(VEHICLE_SERIES)} {letters} {rng.randint(1000, 9999)}"
