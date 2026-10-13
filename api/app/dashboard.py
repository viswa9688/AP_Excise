"""Read-only counts for the home screen. No writes and no audit row."""

from datetime import datetime

from sqlalchemy import false
from sqlalchemy.orm import Session

from app.auth.permissions import assigned_district_ids
from app.cases.service import STATUSES, _visible_cases
from app.models import Document, User
from app.resolve.service import list_queue


def get_dashboard(db: Session, user: User) -> dict:
    documents = _visible_documents(db, user).all()
    waiting = [
        document
        for document in documents
        if document.processing_status == "done" and document.review_status in {"open", "in_review"}
    ]
    counts = {status: 0 for status in STATUSES}
    for case in _visible_cases(db, user).all():
        if case.status in counts:
            counts[case.status] += 1
    events: list[tuple[datetime, dict]] = []
    for document in documents:
        events.append(
            (
                document.created_at,
                _activity("upload", document.created_at, document),
            )
        )
        if document.review_status == "reviewed" and document.reviewed_at is not None:
            events.append(
                (
                    document.reviewed_at,
                    _activity("review", document.reviewed_at, document),
                )
            )
    events.sort(key=lambda item: item[0], reverse=True)
    return {
        "waiting_review": len(waiting),
        "cases_by_status": counts,
        "queue_waiting": len(list_queue(db, user).get("items") or []),
        "recent": [item for _moment, item in events[:8]],
    }


def _activity(kind: str, moment: datetime, document: Document) -> dict:
    return {
        "kind": kind,
        "document_id": str(document.id),
        "filename": document.filename,
        "at": moment.isoformat(),
    }


def _visible_documents(db: Session, user: User):
    query = db.query(Document)
    if user.role == "admin":
        return query
    if user.role == "officer" and user.district_id is not None:
        return query.filter(Document.district_id == user.district_id)
    ids = assigned_district_ids(db, user)
    if not ids:
        return query.filter(false())
    return query.filter(Document.district_id.in_(ids))
