from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.auth.schemas import AuthTokenResponse, normalize_email
from app.modules.identity.models import RestaurantRole
from app.modules.staff.models import InvitationStatus


class StaffMemberResponse(BaseModel):
    membership_id: UUID
    user_id: UUID
    email: str
    full_name: str
    branch_id: UUID | None
    branch_name: str | None
    branch_code: str | None
    role: RestaurantRole
    is_active: bool
    created_at: datetime


class StaffInvitationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=320)
    role: RestaurantRole
    branch_id: UUID | None = None
    expires_in_hours: int = Field(default=72, ge=1, le=336)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        return normalize_email(value)


class StaffInvitationResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    branch_id: UUID | None
    branch_name: str | None
    email: str
    role: RestaurantRole
    status: InvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class StaffInvitationCreatedResponse(StaffInvitationResponse):
    invite_token: str
    invite_path: str


class InvitationPreviewResponse(BaseModel):
    tenant_name: str
    branch_name: str | None
    email: str
    role: RestaurantRole
    status: InvitationStatus
    expires_at: datetime
    is_existing_user: bool


class AcceptInvitationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    password: str | None = Field(default=None, min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned

    @field_validator("password")
    @classmethod
    def _check_password_bytes(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 UTF-8 bytes")
        return value


class AcceptInvitationResponse(BaseModel):
    auth: AuthTokenResponse
    tenant_id: UUID
    tenant_name: str
    branch_id: UUID | None
    role: RestaurantRole
