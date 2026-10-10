from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models import Document

INTERRUPTED_MESSAGE = "Job interrupted by process restart. Safe to retry."


def mark_interrupted_documents(db: Session) -> int:
    result = db.execute(
        update(Document)
        .where(Document.processing_status == "running")
        .values(
            processing_status="failed",
            error_message=INTERRUPTED_MESSAGE,
            finished_at=func.now(),
        )
    )
    db.commit()
    return result.rowcount or 0
