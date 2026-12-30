import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.auth.schemas import AuthTokenResponse, normalize_email
from app.modules.onboarding.models import RestaurantApplicationStatus


def normalize_slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if len(cleaned) < 2:
        raise ValueError("Slug must contain at least 2 alphanumeric characters")
    return cleaned[:100]


def normalize_code(value: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9_-]+", "-", value.strip().upper()).strip("-")
    if len(cleaned) < 2:
        raise ValueError("Branch code must contain at least 2 alphanumeric characters")
    return cleaned[:64]


class ApplicationSubmissionFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(min_length=2, max_length=200)
    business_slug: str = Field(min_length=2, max_length=100)
    brand_name: str = Field(min_length=2, max_length=200)
    branch_name: str = Field(min_length=2, max_length=200)
    branch_code: str = Field(min_length=2, max_length=64)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    address_line: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    contact_phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("business_name", "brand_name", "branch_name", "timezone")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("business_slug")
    @classmethod
    def _clean_slug(cls, value: str) -> str:
        return normalize_slug(value)

    @field_validator("branch_code")
    @classmethod
    def _clean_branch_code(cls, value: str) -> str:
        return normalize_code(value)

    @field_validator("country_code")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class OwnerRegisterRequest(ApplicationSubmissionFields):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned

    @field_validator("password")
    @classmethod
    def _check_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 UTF-8 bytes")
        return value


class ApproveOrSuspendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_notes: str | None = Field(default=None, max_length=2000)


class RejectApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_notes: str = Field(min_length=3, max_length=2000)

    @field_validator("review_notes")
    @classmethod
    def _strip_notes(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("A rejection reason of at least 3 characters is required")
        return cleaned


class RestaurantApplicationResponse(BaseModel):
    id: UUID
    applicant_user_id: UUID
    applicant_email: str
    applicant_full_name: str
    business_name: str
    business_slug: str
    brand_name: str
    branch_name: str
    branch_code: str
    timezone: str
    address_line: str | None
    city: str | None
    country_code: str | None
    contact_phone: str | None
    notes: str | None
    status: RestaurantApplicationStatus
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None
    review_notes: str | None
    tenant_id: UUID | None
    created_at: datetime
    updated_at: datetime


class OwnerRegisterResponse(BaseModel):
    auth: AuthTokenResponse
    application: RestaurantApplicationResponse
