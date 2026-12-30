import re
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.identity.models import RestaurantRole
from app.modules.onboarding.schemas import normalize_code, normalize_slug
from app.modules.tenants.models import TenantStatus

VALID_WEEKDAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _normalize_cuisines(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        item = raw.strip()
        if not item:
            continue
        key = item.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(item[:60])
    if len(cleaned) > 20:
        raise ValueError("A maximum of 20 cuisine types is allowed")
    return cleaned


def _validate_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not (
        cleaned.startswith("http://") or cleaned.startswith("https://") or cleaned.startswith("/")
    ):
        raise ValueError("URL must start with http://, https://, or /")
    return cleaned


class DayOperatingHours(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_open: bool = False
    open_time: str | None = None
    close_time: str | None = None

    @field_validator("open_time", "close_time")
    @classmethod
    def _validate_time(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not _TIME_RE.match(value):
            raise ValueError("Time must use 24-hour HH:MM format")
        return value

    @model_validator(mode="after")
    def _check_range(self) -> "DayOperatingHours":
        if self.is_open:
            if not self.open_time or not self.close_time:
                raise ValueError("Open days must specify both open_time and close_time")
            if self.open_time >= self.close_time:
                raise ValueError("open_time must be earlier than close_time")
        return self


def validate_operating_hours(value: dict[str, DayOperatingHours] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    unknown = set(value.keys()) - VALID_WEEKDAYS
    if unknown:
        raise ValueError(f"Invalid weekday keys: {', '.join(sorted(unknown))}")
    return {day: hours.model_dump() for day, hours in value.items()}


class TenantOverviewResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    status: TenantStatus
    effective_roles: list[RestaurantRole]
    has_tenant_wide_access: bool
    brand_count: int
    accessible_branch_count: int


class BrandCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    website_url: str | None = Field(default=None, max_length=500)
    cuisine_types: list[str] = Field(default_factory=list)
    is_public: bool = True

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Brand name must be at least 2 characters")
        return cleaned

    @field_validator("slug")
    @classmethod
    def _clean_slug(cls, value: str) -> str:
        return normalize_slug(value)

    @field_validator("logo_url", "website_url")
    @classmethod
    def _clean_urls(cls, value: str | None) -> str | None:
        return _validate_url(value)

    @field_validator("cuisine_types")
    @classmethod
    def _clean_cuisines(cls, value: list[str]) -> list[str]:
        return _normalize_cuisines(value)


class BrandUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    website_url: str | None = Field(default=None, max_length=500)
    cuisine_types: list[str] | None = None
    is_public: bool | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Brand name must be at least 2 characters")
        return cleaned

    @field_validator("slug")
    @classmethod
    def _clean_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_slug(value)

    @field_validator("logo_url", "website_url")
    @classmethod
    def _clean_urls(cls, value: str | None) -> str | None:
        return _validate_url(value)

    @field_validator("cuisine_types")
    @classmethod
    def _clean_cuisines(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_cuisines(value)


class BrandResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    contact_email: str | None
    contact_phone: str | None
    website_url: str | None
    cuisine_types: list[str]
    is_public: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BranchCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_id: UUID
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=64)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    address_line: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    state_region: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    operating_hours: dict[str, DayOperatingHours] = Field(default_factory=dict)
    is_ordering_enabled: bool = True
    supports_dine_in: bool = True
    supports_takeaway: bool = True
    supports_delivery: bool = False
    branch_config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "timezone")
    @classmethod
    def _strip_req(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return normalize_code(value)

    @field_validator("country_code")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None

    @field_validator("operating_hours")
    @classmethod
    def _check_hours(cls, value: dict[str, DayOperatingHours]) -> dict[str, DayOperatingHours]:
        unknown = set(value.keys()) - VALID_WEEKDAYS
        if unknown:
            raise ValueError(f"Invalid weekday keys: {', '.join(sorted(unknown))}")
        return value


class BranchUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    code: str | None = Field(default=None, min_length=2, max_length=64)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    address_line: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    state_region: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    operating_hours: dict[str, DayOperatingHours] | None = None
    is_ordering_enabled: bool | None = None
    supports_dine_in: bool | None = None
    supports_takeaway: bool | None = None
    supports_delivery: bool | None = None
    branch_config: dict[str, Any] | None = None
    is_active: bool | None = None

    @field_validator("name", "timezone")
    @classmethod
    def _strip_opt(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("code")
    @classmethod
    def _clean_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_code(value)

    @field_validator("country_code")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None

    @field_validator("operating_hours")
    @classmethod
    def _check_hours(
        cls, value: dict[str, DayOperatingHours] | None
    ) -> dict[str, DayOperatingHours] | None:
        if value is None:
            return None
        unknown = set(value.keys()) - VALID_WEEKDAYS
        if unknown:
            raise ValueError(f"Invalid weekday keys: {', '.join(sorted(unknown))}")
        return value


class BranchResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    brand_name: str
    name: str
    code: str
    timezone: str
    address_line: str | None
    city: str | None
    state_region: str | None
    postal_code: str | None
    country_code: str | None
    contact_email: str | None
    contact_phone: str | None
    operating_hours: dict[str, Any]
    is_ordering_enabled: bool
    supports_dine_in: bool
    supports_takeaway: bool
    supports_delivery: bool
    branch_config: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BranchWorkspaceResponse(BaseModel):
    tenant_id: UUID
    tenant_name: str
    branch_id: UUID
    branch_name: str
    branch_code: str
    section: str
    effective_roles: list[RestaurantRole]
    allowed_sections: list[str]
    message: str


class PublicBranchSummary(BaseModel):
    id: UUID
    name: str
    code: str
    timezone: str
    address_line: str | None
    city: str | None
    state_region: str | None
    postal_code: str | None
    country_code: str | None
    contact_phone: str | None
    operating_hours: dict[str, Any]
    is_ordering_enabled: bool
    supports_dine_in: bool
    supports_takeaway: bool
    supports_delivery: bool
    currency_code: str = "USD"
    tax_rate_percent: float = 0.0
    delivery_fee: str = "0.00"
    default_prep_time_minutes: int = 15
    min_order_amount: str | None = None


class PublicBrandSummary(BaseModel):
    id: UUID
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    cuisine_types: list[str]
    contact_email: str | None
    contact_phone: str | None
    website_url: str | None
    active_branch_count: int
    ordering_branch_count: int = 0
    cities: list[str] = Field(default_factory=list)
    supported_order_types: list[str] = Field(default_factory=list)


class PublicBrandDetailResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    cuisine_types: list[str]
    contact_email: str | None
    contact_phone: str | None
    website_url: str | None
    branches: list[PublicBranchSummary]
