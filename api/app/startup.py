from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models import Document

INTERRUPTED_MESSAGE = "Job interrupted by process restart. Safe to retry."
QUEUED_ABANDONED_MESSAGE = "Processing never started because the server restarted. Safe to retry."


def mark_interrupted_documents(db: Session) -> int:
    """Mark work this process can no longer finish. One API process is assumed."""
    now = func.now()
    running = db.execute(
        update(Document)
        .where(Document.processing_status == "running")
        .values(
            processing_status="failed",
            error_message=INTERRUPTED_MESSAGE,
            finished_at=now,
        )
    )
    queued = db.execute(
        update(Document)
        .where(Document.processing_status == "queued")
        .values(
            processing_status="failed",
            error_message=QUEUED_ABANDONED_MESSAGE,
            finished_at=now,
        )
    )
    db.commit()
    return (running.rowcount or 0) + (queued.rowcount or 0)
