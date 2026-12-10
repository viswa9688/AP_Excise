import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class DistrictOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_te: str

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: Literal["officer", "supervisor", "admin"]
    is_active: bool
    district: DistrictOut | None
    districts: list[DistrictOut]
    locale: Literal["en", "te"]
    font_scale: Literal["sm", "md", "lg"]
    high_contrast: bool


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PreferencesUpdate(BaseModel):
    locale: Literal["en", "te"]
    font_scale: Literal["sm", "md", "lg"]
    high_contrast: bool


class StationOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_te: str


class CaseOut(BaseModel):
    id: uuid.UUID
    district_id: uuid.UUID
    fir_number: str
    title: str | None
    status: str = "open"
    district: DistrictOut | None = None
    station: StationOut | None = None
    offence_on: date | None = None
    nature_of_crime: str | None = None
    document_count: int = 0
    reviewed_count: int = 0
    last_activity: datetime | None = None

    model_config = {"from_attributes": True}


class CaseWrite(BaseModel):
    fir_number: str | None = None
    title: str | None = None
    status: str | None = None
    offence_on: date | None = None
    nature_of_crime: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class CaseCreate(BaseModel):
    district_id: uuid.UUID
    fir_number: str
    title: str | None = None
    offence_on: date | None = None
    nature_of_crime: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class SummaryFlag(BaseModel):
    claim_id: str
    comment: str | None = None


class CaseAttach(BaseModel):
    document_id: uuid.UUID | None = None
    case_id: uuid.UUID | None = None
    confirm: bool = False


class DocumentStepOut(BaseModel):
    id: uuid.UUID
    attempt_number: int
    step: Literal["ocr", "extract"]
    status: Literal["running", "done", "failed"]
    provider: str
    model_name: str
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_message: str | None
    plain_text: str | None
    raw_output: dict | None
    spans: list

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    byte_size: int
    district: DistrictOut
    case_id: uuid.UUID | None
    processing_status: Literal["queued", "running", "failed", "done"]
    error_message: str | None
    attempt_count: int
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    review_status: Literal["open", "in_review", "reviewed"]
    review_revision: int

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    steps: list[DocumentStepOut]


class ProviderStatusOut(BaseModel):
    ocr: Literal["mock", "sarvam"]
    llm: Literal["mock", "sarvam"]
    ocr_notice: Literal["missing", "unrecognised"] | None
    llm_notice: Literal["missing", "unrecognised"] | None


class RevisionIn(BaseModel):
    expected_revision: int


class CorrectionIn(RevisionIn):
    path: str = Field(min_length=1)
    value: str = Field(min_length=1)
    reason: str | None = None


class PathIn(RevisionIn):
    path: str = Field(min_length=1)


class RemoveIn(PathIn):
    reason: str | None = None


class SourceIn(BaseModel):
    start: int
    end: int


class SectionDecisionIn(BaseModel):
    decision: Literal["accept", "reject", "needs_legal_advice"]
    reason: str | None = None


class AddRowIn(RevisionIn):
    group: Literal["accused", "vehicles", "seizures"]
    values: dict[str, str] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)
    sources: dict[str, SourceIn] = Field(default_factory=dict)
    reason: str | None = None
