"""Load fictional resolution cases. Runs only when APP_ENV=dev.

These are not the twelve practice FIRs. With RESOLUTION_AUTOLINK left at its
default false, matches wait in the queue. Set it to true before loading if the
People page should show one card per fictional person.

`network.json` is a separate sample for the person network. It is loaded even
when the resolution files are already present, and it does not change them.
"""

import json
import uuid
from pathlib import Path

from app.audit.service import record
from app.config import get_settings
from app.database import SessionLocal
from app.models import Appearance, Case, District, Document, DocumentStep, Person, ResolutionDecision, User
from app.resolve.service import reject_link, resolve_document

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "sample_data" / "resolution" / "ground_truth.json"
NETWORK = ROOT / "sample_data" / "resolution" / "network.json"


def main() -> None:
    settings = get_settings()
    if settings.app_env != "dev":
        raise SystemExit("The resolution loader runs only when APP_ENV=dev.")
    payload = json.loads(DATA.read_text())
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == "admin@example.com").one_or_none()
        if admin is None:
            raise SystemExit("Seed demo users first: python -m app.seed")
        existing = (
            db.query(Document).filter(Document.filename.like("resolution-%")).count()
        )
        if existing:
            print("Resolution samples are already loaded.")
        else:
            for case in payload["cases"]:
                district = _district(db, case)
                document = _document(db, district, admin, case)
                resolve_document(db, document.id, actor_id=admin.id)
            print(f"Loaded {len(payload['cases'])} fictional appearances.")
            if settings.resolution_autolink:
                print("Automatic linking is on, so agreeing cases share a person.")
            else:
                print("Automatic linking is off, so those matches are waiting in the queue.")
        _load_network(db, admin)
        db.commit()
    finally:
        db.close()


def _district(db, case: dict) -> District:
    district = db.query(District).filter(District.code == case["district_code"]).one_or_none()
    if district is None:
        district = District(
            code=case["district_code"],
            name_en=case["district_en"],
            name_te=case["district_te"],
        )
        db.add(district)
        db.flush()
    return district


def _document(db, district: District, admin: User, case: dict) -> Document:
    document = Document(
        id=uuid.uuid4(),
        district_id=district.id,
        storage_key=f"documents/resolution/{case['id']}.pdf",
        filename=f"resolution-{case['id']}.pdf",
        content_type="application/pdf",
        byte_size=1,
        uploaded_by=admin.id,
        processing_status="done",
        review_status="reviewed",
        review_revision=1,
        reviewed_by=admin.id,
    )
    db.add(document)
    db.flush()
    fields = [
        _field("fir_number", case["id"]),
        _field("offence_at", f"{case['year']}-06-01"),
        _field("accused.0.name", case["name"]),
    ]
    if case.get("alias"):
        fields.append(_field("accused.0.aliases.0", case["alias"]))
    if case.get("father"):
        fields.append(_field("accused.0.father_name", case["father"]))
    if case.get("age") is not None:
        fields.append(_field("accused.0.age", str(case["age"])))
    if case.get("phone"):
        fields.append(_field("accused.0.phone", case["phone"]))
    if case.get("address"):
        fields.append(_field("accused.0.address", case["address"]))
    if case.get("vehicle"):
        fields.append(_field("vehicles.0.registration_number", case["vehicle"]))
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="resolution-sample",
            raw_output={"fields": fields},
        )
    )
    db.flush()
    return document


def _field(path: str, value: str) -> dict:
    return {
        "path": path,
        "value": value,
        "confidence": 0.9,
        "source": value,
        "start_offset": 0,
        "end_offset": len(value),
        "page": 1,
        "box": None,
        "validation": "ok",
        "validation_note": None,
    }


def _load_network(db, admin: User) -> None:
    existing = db.query(Document).filter(Document.filename.like("network-%")).count()
    if existing:
        print("Network samples are already loaded.")
        return
    payload = json.loads(NETWORK.read_text())
    documents: dict[str, Document] = {}
    for case in payload["cases"]:
        district = _district(db, case)
        record = _case_row(db, district, admin, case)
        document = _network_document(db, district, admin, case, record.id)
        documents[case["id"]] = document
        resolve_document(db, document.id, actor_id=admin.id)
    _separate_known_people(db, admin, documents, set(payload.get("keep_queued") or []))
    print(f"Loaded {len(payload['cases'])} network cases.")


def _case_row(db, district: District, admin: User, case: dict) -> Case:
    record = Case(
        district_id=district.id,
        fir_number=case["fir_number"],
        status=case.get("status") or "open",
        created_by=admin.id,
    )
    db.add(record)
    db.flush()
    return record


def _network_document(db, district: District, admin: User, case: dict, case_id: uuid.UUID) -> Document:
    document = Document(
        id=uuid.uuid4(),
        case_id=case_id,
        district_id=district.id,
        storage_key=f"documents/network/{case['id']}.pdf",
        filename=f"network-{case['id']}.pdf",
        content_type="application/pdf",
        byte_size=1,
        uploaded_by=admin.id,
        processing_status="done",
        review_status="reviewed",
        review_revision=1,
        reviewed_by=admin.id,
    )
    db.add(document)
    db.flush()
    fields = [
        _field("fir_number", case["fir_number"]),
        _field("offence_at", case["offence_at"]),
        _field("accused.0.name", case["name"]),
    ]
    if case.get("father"):
        fields.append(_field("accused.0.father_name", case["father"]))
    if case.get("age") is not None:
        fields.append(_field("accused.0.age", str(case["age"])))
    if case.get("address"):
        fields.append(_field("accused.0.address", case["address"]))
    for index, phone in enumerate(case.get("phones") or []):
        path = "accused.0.phone" if index == 0 else f"accused.0.phone.{index}"
        fields.append(_field(path, phone))
    for index, vehicle in enumerate(case.get("vehicles") or []):
        fields.append(_field(f"vehicles.{index}.registration_number", vehicle))
    db.add(
        DocumentStep(
            document_id=document.id,
            attempt_number=1,
            step="extract",
            status="done",
            provider="mock",
            model_name="network-sample",
            raw_output={"fields": fields},
        )
    )
    db.flush()
    return document


def _separate_known_people(db, admin: User, documents: dict[str, Document], keep_queued: set[str]) -> None:
    """Shared phones queue a possible match. Reject that queue except the one pair the sample keeps."""
    by_document = {
        row.document_id: row
        for row in db.query(Appearance).filter(Appearance.status == "active").all()
        if row.document_id in {item.id for item in documents.values()}
    }
    sample_ids = {item.id for item in documents.values()}
    kept_documents = {documents[item].id for item in keep_queued if item in documents}
    for decision in db.query(ResolutionDecision).filter(ResolutionDecision.kind == "queue").all():
        sides = [decision.left_appearance_id, decision.right_appearance_id]
        appearances = [db.get(Appearance, item) for item in sides]
        if any(item is None for item in appearances):
            continue
        left, right = appearances
        if left.document_id not in sample_ids or right.document_id not in sample_ids:
            continue
        if {left.document_id, right.document_id} == kept_documents:
            _keep_two_people(db, admin, left, right, decision)
            continue
        reject_link(db, admin, decision.id)
    if len(kept_documents) == 2:
        pair = [by_document[item] for item in kept_documents if item in by_document]
        if len(pair) == 2:
            _keep_two_people(db, admin, pair[0], pair[1], None)


def _keep_two_people(db, admin: User, left: Appearance, right: Appearance, decision: ResolutionDecision | None) -> None:
    if left.person_id != right.person_id:
        return
    person = Person()
    db.add(person)
    db.flush()
    right.person_id = person.id
    record(
        db,
        actor_user_id=admin.id,
        action="resolution.split",
        entity_type="appearance",
        entity_id=right.id,
        detail={"appearance_id": str(right.id), "person_id": str(person.id)},
    )
    if decision is None:
        decision = ResolutionDecision(
            kind="queue",
            score=None,
            reason_codes=["same_phone"],
            against_codes=[],
            pair=[
                {"document_id": str(left.document_id), "accused_path": left.accused_path},
                {"document_id": str(right.document_id), "accused_path": right.accused_path},
            ],
            moved=[],
            left_appearance_id=left.id,
            right_appearance_id=right.id,
            actor_user_id=admin.id,
        )
        db.add(decision)
    db.flush()


if __name__ == "__main__":
    main()
