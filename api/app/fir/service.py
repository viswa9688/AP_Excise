"""The u-FIR for a case: on-screen form and file export."""

import uuid

from sqlalchemy.orm import Session

from app.audit.service import record
from app.cases.service import overview
from app.errors import APIError
from app.fir.export import export_fir
from app.fir.form import fir_form
from app.models import User


def get_fir(db: Session, user: User, case_id: uuid.UUID) -> dict:
    return fir_form(overview(db, user, case_id))


def download_fir(
    db: Session, user: User, case_id: uuid.UUID, file_format: str
) -> tuple[bytes, str, str]:
    if file_format not in {"docx", "pdf"}:
        raise APIError(400, "validation", "Choose a Word or PDF export.")
    body = overview(db, user, case_id)
    form = fir_form(body)
    payload, media, filename = export_fir(form, file_format)
    record(
        db,
        actor_user_id=user.id,
        action="fir.export",
        entity_type="case",
        entity_id=case_id,
        district_id=uuid.UUID(body["case"]["district"]["id"]),
        detail={"case_id": str(case_id), "format": file_format, "filled": form["filled"]},
    )
    db.commit()
    return payload, media, filename
