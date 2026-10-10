"""Attach existing documents to three demo cases. Runs only when APP_ENV=dev.

The script does not change review, corrections, extraction, or people. A second
run stops when demo-case-1, demo-case-2, or demo-case-3 already exists.
"""

from collections import defaultdict

from app.audit.service import record
from app.config import get_settings
from app.database import SessionLocal
from app.models import Case, District, Document, DocumentStep, User

DEMO = ("demo-case-1", "demo-case-2", "demo-case-3")


def main() -> None:
    settings = get_settings()
    if settings.app_env != "dev":
        raise SystemExit("The case loader runs only when APP_ENV=dev.")
    db = SessionLocal()
    try:
        existing = db.query(Case).filter(Case.fir_number.in_(DEMO)).count()
        if existing:
            print("Demo cases already exist: demo-case-1, demo-case-2, demo-case-3.")
            return
        admin = db.query(User).filter(User.email == "admin@example.com").one_or_none()
        if admin is None:
            raise SystemExit("Seed demo users first: python -m app.seed")
        district = db.query(District).order_by(District.code).first()
        if district is None:
            raise SystemExit("Seed districts first: python -m app.seed")
        free = db.query(Document).filter(Document.case_id.is_(None)).all()
        reviewed = [document for document in free if document.review_status == "reviewed"]
        waiting = [document for document in free if document.review_status != "reviewed"]
        grouped: dict = defaultdict(list)
        for document in reviewed:
            grouped[document.district_id].append(document)
        second_docs = _differing_pair(db, grouped, set())
        second_missing = []
        if len(second_docs) < 2:
            second_missing.append("two reviewed documents with different dates")
        used = {document.id for document in second_docs}
        first_pool = [
            document
            for documents in grouped.values()
            for document in documents
            if document.id not in used
        ]
        first_docs = first_pool[:3]
        first_missing = []
        if len(first_docs) < 2:
            first_missing.append("another reviewed document")
        third_docs = waiting[:1]
        third_missing = [] if third_docs else ["a document that is not reviewed"]
        first_district = first_docs[0].district_id if first_docs else district.id
        second_district = second_docs[0].district_id if second_docs else district.id
        third_district = third_docs[0].district_id if third_docs else district.id
        _create(db, admin, "demo-case-1", first_district, first_docs, first_missing)
        _create(db, admin, "demo-case-2", second_district, second_docs, second_missing)
        _create(db, admin, "demo-case-3", third_district, third_docs, third_missing)
        db.commit()
    finally:
        db.close()


def _differing_pair(db, grouped: dict, used: set) -> list[Document]:
    for documents in grouped.values():
        available = [document for document in documents if document.id not in used]
        for index, left in enumerate(available):
            for right in available[index + 1 :]:
                if _differs(db, left, right):
                    return [left, right]
    return []


def _differs(db, left: Document, right: Document) -> bool:
    for path in ("offence_at", "registered_at"):
        first = _value(db, left, path)
        second = _value(db, right, path)
        if first != second and (first or second):
            return True
    return False


def _value(db, document: Document, path: str) -> str:
    step = (
        db.query(DocumentStep)
        .filter(
            DocumentStep.document_id == document.id,
            DocumentStep.step == "extract",
            DocumentStep.status == "done",
        )
        .order_by(DocumentStep.attempt_number.desc())
        .first()
    )
    raw = step.raw_output if step is not None else None
    fields = raw.get("fields") if isinstance(raw, dict) else None
    if not isinstance(fields, list):
        return ""
    for field in fields:
        if isinstance(field, dict) and field.get("path") == path:
            return str(field.get("value") or "").strip()
    return ""


def _create(
    db, admin: User, fir_number: str, district_id, documents: list, missing: list[str]
) -> None:
    case = Case(
        district_id=district_id,
        fir_number=fir_number,
        title=None,
        status="open",
        created_by=admin.id,
    )
    db.add(case)
    db.flush()
    record(
        db,
        actor_user_id=admin.id,
        action="case.create",
        entity_type="case",
        entity_id=case.id,
        district_id=district_id,
        detail={"case_id": str(case.id), "district_id": str(district_id)},
    )
    names = []
    for document in documents:
        document.case_id = case.id
        names.append(document.filename)
        record(
            db,
            actor_user_id=admin.id,
            action="document.attach",
            entity_type="document",
            entity_id=document.id,
            district_id=district_id,
            detail={"case_id": str(case.id), "document_id": str(document.id)},
        )
    attached = ", ".join(names) if names else "none"
    print(f"{fir_number}: attached {attached}")
    for label in missing:
        print(f"{fir_number}: missing attachment {label}")


if __name__ == "__main__":
    main()
