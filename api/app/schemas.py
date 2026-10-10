import uuid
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
