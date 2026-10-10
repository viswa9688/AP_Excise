"""Load fictional resolution cases. Runs only when APP_ENV=dev.

These are not the twelve practice FIRs. With RESOLUTION_AUTOLINK left at its
default false, matches wait in the queue. Set it to true before loading if the
People page should show one card per fictional person.
"""

import json
import uuid
from pathlib import Path

from app.config import get_settings
from app.database import SessionLocal
from app.models import District, Document, DocumentStep, User
from app.resolve.service import resolve_document

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "sample_data" / "resolution" / "ground_truth.json"


def main() -> None:
    settings = get_settings()
    if settings.app_env != "dev":
        raise SystemExit("The resolution loader runs only when APP_ENV=dev.")
    payload = json.loads(DATA.read_text())
    db = SessionLocal()
    try:
        existing = (
            db.query(Document).filter(Document.filename.like("resolution-%")).count()
        )
        if existing:
            print("Resolution samples are already loaded.")
            return
        admin = db.query(User).filter(User.email == "admin@example.com").one_or_none()
        if admin is None:
            raise SystemExit("Seed demo users first: python -m app.seed")
        for case in payload["cases"]:
            district = _district(db, case)
            document = _document(db, district, admin, case)
            resolve_document(db, document.id, actor_id=admin.id)
        db.commit()
        print(f"Loaded {len(payload['cases'])} fictional appearances.")
        if settings.resolution_autolink:
            print("Automatic linking is on, so agreeing cases share a person.")
        else:
            print("Automatic linking is off, so those matches are waiting in the queue.")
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


if __name__ == "__main__":
    main()
