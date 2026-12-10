"""Load the station crime register (fictional test data) as reviewed cases.

Runs only when APP_ENV=dev:

    python -m app.register.load                    # sample_data/register/TESTDATA.xlsx
    python -m app.register.load path/to/file.xlsx --limit 500

Each register row becomes a case, a reviewed register document whose text is
the row written out, and one appearance per accused. The register names every
accused "Test Accused-N", so app.register.people first gives them fictional
identities and plants repeat offenders, gangs and suppliers who link cases.
Matching every accused against every other one would take hours for 5,000
rows, so the loader groups appearances by those identities instead.

A second run stops when register cases already exist. --replace deletes the
register cases (and their documents, people and drafts) and loads them again.
"""

import argparse
import uuid
import zlib
from datetime import UTC, datetime, time
from pathlib import Path

from sqlalchemy import text

from app.audit.service import record
from app.config import get_settings
from app.database import SessionLocal
from app.models import Appearance, Case, Document, DocumentStep, Person, ResolutionDecision, User
from app.register.parse import RegisterRow, read_register
from app.register.people import personify
from app.register.stations import district_code, station_for, upsert_districts
from app.resolve.batch import confirm_queued, match_appearances, reject_queued
from app.storage.local import build_storage

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FILE = ROOT / "sample_data" / "register" / "TESTDATA.xlsx"
PROVIDER = "register"
_BATCH = 250


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load the test crime register.")
    parser.add_argument("path", nargs="?", default=str(DEFAULT_FILE))
    parser.add_argument("--limit", type=int, default=None, help="Load only the first N rows.")
    parser.add_argument(
        "--replace", action="store_true", help="Delete loaded register cases and load again."
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    if settings.app_env != "dev":
        raise SystemExit("The register loader runs only when APP_ENV=dev.")
    rows = read_register(Path(args.path))
    if args.limit is not None:
        rows = rows[: max(args.limit, 0)]
    db = SessionLocal()
    try:
        if db.query(Case).filter(Case.source == "register").first() is not None:
            if not args.replace:
                print("Register cases are already loaded. Use --replace to load them again.")
                return
            removed = remove_register(db)
            print(f"Removed {removed} register cases.")
        admin = db.query(User).filter(User.email == "admin@example.com").one_or_none()
        if admin is None:
            raise SystemExit("Seed demo users first: python -m app.seed")
        summary = load_rows(db, admin, rows, build_storage(settings))
        record(
            db,
            actor_user_id=admin.id,
            action="register.import",
            entity_type="register",
            detail={"file": Path(args.path).name, **summary},
        )
        db.commit()
        print(
            f"Loaded {summary['cases']} cases, {summary['appearances']} accused, "
            f"{summary['people']} people. Skipped {summary['skipped']} rows. "
            f"Matching found {summary.get('possible_matches', 0)} possible matches; "
            f"{summary.get('confirmed_matches', 0)} were confirmed for the demo."
        )
    finally:
        db.close()


def remove_register(db) -> int:
    """Delete register cases and everything hanging off them. Dev data only."""
    statements = [
        "CREATE TEMP TABLE _reg_cases ON COMMIT DROP AS "
        "SELECT id FROM cases WHERE source = 'register'",
        "CREATE TEMP TABLE _reg_docs ON COMMIT DROP AS "
        "SELECT id FROM documents WHERE case_id IN (SELECT id FROM _reg_cases)",
        "CREATE TEMP TABLE _reg_people ON COMMIT DROP AS SELECT DISTINCT person_id AS id "
        "FROM appearances WHERE document_id IN (SELECT id FROM _reg_docs)",
        "DELETE FROM resolution_decisions WHERE left_appearance_id IN "
        "(SELECT id FROM appearances WHERE document_id IN (SELECT id FROM _reg_docs)) "
        "OR right_appearance_id IN "
        "(SELECT id FROM appearances WHERE document_id IN (SELECT id FROM _reg_docs))",
        "DELETE FROM appearances WHERE document_id IN (SELECT id FROM _reg_docs)",
        "DELETE FROM field_corrections WHERE document_id IN (SELECT id FROM _reg_docs)",
        "DELETE FROM document_steps WHERE document_id IN (SELECT id FROM _reg_docs)",
        "DELETE FROM documents WHERE id IN (SELECT id FROM _reg_docs)",
        "DELETE FROM case_drafts WHERE case_id IN (SELECT id FROM _reg_cases)",
        "DELETE FROM case_summaries WHERE case_id IN (SELECT id FROM _reg_cases)",
        "DELETE FROM section_suggestions WHERE case_id IN (SELECT id FROM _reg_cases)",
        "DELETE FROM section_decisions WHERE case_id IN (SELECT id FROM _reg_cases)",
        "DELETE FROM persons WHERE id IN (SELECT id FROM _reg_people) "
        "AND NOT EXISTS (SELECT 1 FROM appearances a WHERE a.person_id = persons.id)",
    ]
    count = db.execute(text("SELECT count(*) FROM cases WHERE source = 'register'")).scalar()
    for statement in statements:
        db.execute(text(statement))
    db.execute(text("DELETE FROM cases WHERE id IN (SELECT id FROM _reg_cases)"))
    db.flush()
    return int(count or 0)


# The share of planted spellings that an officer has already confirmed in the demo.
# The rest wait in Review possible matches.
CONFIRMED_SHARE = 60


def load_rows(db, admin: User, rows: list[RegisterRow], storage, *, match: bool = True) -> dict:
    planted = personify(rows)
    districts = upsert_districts(db)
    stations: dict = {}
    people: dict[object, uuid.UUID] = {}
    counts = {"cases": 0, "appearances": 0, "people": 0, "skipped": 0, **planted}
    seen: set[tuple[str, str]] = set()
    pending = _Pending()
    created: list[tuple[Appearance, str]] = []
    for index, row in enumerate(rows, start=1):
        code = district_code(row.district)
        key = (code or "", row.crime_number)
        if code is None or key in seen:
            counts["skipped"] += 1
            continue
        seen.add(key)
        district = districts[code]
        station = station_for(db, row.station, district, stations)
        made, new_people = _load_row(
            pending, admin, row, district, station, storage, people, created
        )
        counts["cases"] += 1
        counts["appearances"] += made
        counts["people"] += new_people
        if index % _BATCH == 0:
            pending.write(db)
    pending.write(db)
    if match:
        counts.update(_match_spellings(db, admin, created))
    return counts


def _match_spellings(db, admin: User, created: list[tuple[Appearance, str]]) -> dict:
    """Run the matcher over the import, then confirm some planted spellings as an officer."""
    found = match_appearances(db, [row for row, _key in created], actor_id=None)
    base = {row.id: key.split("~")[0] for row, key in created}
    queued = (
        db.query(ResolutionDecision)
        .filter(ResolutionDecision.kind == "queue")
        .order_by(ResolutionDecision.created_at, ResolutionDecision.id)
        .all()
    )
    confirm, keep_apart = [], []
    for decision in queued:
        left = base.get(decision.left_appearance_id)
        right = base.get(decision.right_appearance_id)
        if not left or not right or not left.startswith(("g", "s", "t")):
            continue
        if left != right and right.startswith(("g", "s", "t")):
            # Two gang members who gave the same phone. An officer already kept them apart.
            keep_apart.append(decision)
        elif left == right:
            if zlib.crc32(str(decision.left_appearance_id).encode()) % 100 < CONFIRMED_SHARE:
                confirm.append(decision)
    rejected = reject_queued(db, admin, keep_apart)
    # Officers confirm inside their district; a supervisor confirms across districts.
    supervisor = db.query(User).filter(User.role == "supervisor").first() or admin
    same, across = [], []
    for decision in confirm:
        left_row = db.get(Appearance, decision.left_appearance_id)
        right_row = db.get(Appearance, decision.right_appearance_id)
        (same if left_row.district_id == right_row.district_id else across).append(decision)
    confirmed = confirm_queued(db, admin, same) + confirm_queued(db, supervisor, across)
    return {
        "possible_matches": found["queued"],
        "confirmed_matches": confirmed,
        "kept_apart": rejected,
    }


class _Pending:
    """Rows waiting to be written. Parents go first, because the models have no relationships."""

    def __init__(self) -> None:
        self.levels: list[list] = [[], [], []]

    def add(self, level: int, row) -> None:
        self.levels[level].append(row)

    def write(self, db) -> None:
        for rows in self.levels:
            if rows:
                db.add_all(rows)
                db.flush()
                rows.clear()


def _load_row(
    pending, admin, row: RegisterRow, district, station, storage, people, created
) -> tuple[int, int]:
    moment = _moment(row)
    case = Case(
        id=uuid.uuid4(),
        district_id=district.id,
        station_id=station.id,
        fir_number=row.crime_number,
        title=_title(row),
        status="open",
        offence_on=row.offence_on,
        nature_of_crime=row.nature or None,
        detected_by=row.detected_by or None,
        latitude=row.latitude,
        longitude=row.longitude,
        source="register",
        created_by=admin.id,
        created_at=moment,
        updated_at=moment,
    )
    pending.add(0, case)
    text, fields = render(row, station.name_en, district.name_en)
    key = f"documents/register/{station.code}/{row.crime_number.replace('/', '-')}.txt"
    data = text.encode("utf-8")
    storage.save(key, data, "text/plain")
    document = Document(
        id=uuid.uuid4(),
        case_id=case.id,
        district_id=district.id,
        storage_key=key,
        filename=f"register-{station.code}-{row.crime_number.replace('/', '-')}.txt",
        content_type="text/plain",
        byte_size=len(data),
        uploaded_by=admin.id,
        processing_status="done",
        attempt_count=1,
        started_at=moment,
        finished_at=moment,
        created_at=moment,
        review_status="reviewed",
        review_revision=1,
        reviewed_by=admin.id,
        reviewed_at=moment,
    )
    pending.add(1, document)
    pending.add(
        2,
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="ocr",
            status="done",
            provider=PROVIDER,
            model_name="testdata-xlsx",
            started_at=moment,
            finished_at=moment,
            duration_ms=0,
            plain_text=text,
            raw_output={"pages": []},
            spans=[],
        ),
    )
    pending.add(
        2,
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider=PROVIDER,
            model_name="testdata-xlsx",
            started_at=moment,
            finished_at=moment,
            duration_ms=0,
            raw_output={"fields": fields},
            spans=[],
        ),
    )
    made = 0
    new_people = 0
    used: set[uuid.UUID] = set()
    year = row.offence_on.year if row.offence_on else None
    for index, accused in enumerate(row.accused):
        person_key = accused.person_key or (
            accused.name.lower(),
            (accused.village or accused.address).lower(),
        )
        person_id = people.get(person_key)
        if person_id is None or person_id in used:
            person = Person(id=uuid.uuid4(), created_at=moment)
            pending.add(0, person)
            person_id = person.id
            new_people += 1
            if person_key not in people:
                people[person_key] = person_id
        used.add(person_id)
        appearance = Appearance(
            person_id=person_id,
            document_id=document.id,
            district_id=district.id,
            accused_path=f"accused.{index}",
            offence_year=year,
            facts={
                "names": [accused.written_as or accused.name],
                "aliases": [],
                "father": accused.father,
                "relation": accused.relation,
                "age": accused.age,
                "gender": accused.gender,
                "occupation": accused.occupation,
                "address": accused.address or None,
                "phones": [accused.phone] if accused.phone else [],
                "vehicles": list(row.vehicle_numbers),
                "offence_year": year,
            },
            status="active",
            created_at=moment,
        )
        appearance.id = uuid.uuid4()
        pending.add(2, appearance)
        created.append((appearance, str(person_key) if isinstance(person_key, str) else ""))
        made += 1
    return made, new_people


def render(row: RegisterRow, station: str, district: str) -> tuple[str, list[dict]]:
    """Write the row out as text and point each field at its words in that text."""
    writer = _Writer()
    writer.line("CRIME REGISTER ENTRY (fictional demo data)")
    writer.labelled("Prohibition & Excise Station", station, "station")
    writer.labelled("District", district, "district")
    writer.labelled("Crime No.", row.crime_number, "fir_number")
    if row.offence_on:
        writer.labelled("Date of offence", row.offence_on.isoformat(), "offence_at")
        writer.labelled("Date of registration", row.offence_on.isoformat(), "registered_at")
    writer.labelled("Place of offence", row.place, "place_of_offence")
    writer.labelled("Nature of the crime", row.nature, "nature_of_crime")
    writer.labelled("Detected by", row.detected_by, "detected_by")
    if row.section_text:
        writer.line(f"Section of law: {row.section_text}")
        if row.section:
            writer.mark(row.section, "sections.0.section")
        if row.act:
            writer.mark(row.act, "sections.0.act")
    for index, accused in enumerate(row.accused):
        status = "arrested" if accused.arrested else "to be arrested"
        writer.line(f"{accused.label} ({status}):")
        writer.labelled("  Name", accused.written_as or accused.name, f"accused.{index}.name")
        if accused.father:
            writer.labelled(
                f"  {accused.relation or 'S/o'}", accused.father, f"accused.{index}.father_name"
            )
        if accused.age:
            writer.labelled("  Age", str(accused.age), f"accused.{index}.age")
        writer.labelled("  Gender", accused.gender, f"accused.{index}.gender")
        writer.labelled("  Occupation", accused.occupation, f"accused.{index}.occupation")
        writer.labelled("  Phone", accused.phone, f"accused.{index}.phone")
        writer.labelled("  Address", accused.address, f"accused.{index}.address")
        writer.labelled("  Arrest status", status, f"accused.{index}.arrest_status")
    if row.description:
        writer.line(f"Contraband seized: {' '.join(row.description.split())}")
    for index, seizure in enumerate(row.seizures):
        writer.line(f"Seizure {index + 1}:")
        writer.labelled("  Item", seizure.item, f"seizures.{index}.item")
        writer.labelled("  Quantity", seizure.quantity, f"seizures.{index}.quantity")
        writer.labelled("  Unit", seizure.unit, f"seizures.{index}.unit")
    for index, number in enumerate(row.vehicle_numbers):
        writer.labelled(f"Vehicle {index + 1}", number, f"vehicles.{index}.registration_number")
    if row.vehicle_count and not row.vehicle_numbers:
        writer.line(f"Vehicles seized: {row.vehicle_count} (registration not recorded)")
    if row.latitude is not None and row.longitude is not None:
        writer.line(f"Location: {row.latitude}, {row.longitude}")
    return writer.text(), writer.fields


class _Writer:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.size = 0
        self.fields: list[dict] = []
        self._last_line_start = 0

    def line(self, text: str) -> None:
        self._last_line_start = self.size
        self.parts.append(text + "\n")
        self.size += len(text) + 1

    def labelled(self, label: str, value: str | None, path: str) -> None:
        if not value:
            return
        prefix = f"{label}: "
        start = self.size + len(prefix)
        self.line(prefix + value)
        self.fields.append(_field(path, value, start))

    def mark(self, value: str, path: str) -> None:
        line = self.parts[-1]
        offset = line.find(value)
        if offset < 0:
            return
        self.fields.append(_field(path, value, self._last_line_start + offset))

    def text(self) -> str:
        return "".join(self.parts)


def _field(path: str, value: str, start: int) -> dict:
    return {
        "path": path,
        "value": value,
        "confidence": 1.0,
        "source": value,
        "start_offset": start,
        "end_offset": start + len(value),
        "page": 1,
        "box": None,
        "validation": "ok",
        "validation_note": None,
    }


def _title(row: RegisterRow) -> str | None:
    text = " ".join(row.description.split())
    if not text:
        return row.nature or None
    return text if len(text) <= 120 else text[:117].rstrip() + "..."


def _moment(row: RegisterRow) -> datetime:
    if row.offence_on is None:
        return datetime.now(UTC)
    return datetime.combine(row.offence_on, time(10, 0), tzinfo=UTC)


if __name__ == "__main__":
    main()
