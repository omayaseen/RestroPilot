from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.reservations.models import ReservationSource, ReservationStatus


class BranchReservationConfig(BaseModel):
    duration_minutes: int = Field(default=90, ge=15, le=480)
    buffer_minutes: int = Field(default=15, ge=0, le=120)
    slot_interval_minutes: int = Field(default=30, ge=15, le=120)
    max_party_size: int = Field(default=20, ge=1, le=100)
    advance_days: int = Field(default=60, ge=1, le=365)
    auto_confirm: bool = False
    upcoming_window_minutes: int = Field(default=120, ge=15, le=720)


class TableOptionSummary(BaseModel):
    table_id: UUID
    table_number: str
    capacity: int
    floor_id: UUID
    floor_name: str
    section_id: UUID | None = None
    section_name: str | None = None


class TableCombinationOption(BaseModel):
    table_ids: list[UUID]
    table_numbers: list[str]
    total_capacity: int
    tables: list[TableOptionSummary]
    scope: str  # single | same_section | same_floor | multi_floor


class AvailabilitySlotResponse(BaseModel):
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    starts_at: datetime
    ends_at: datetime
    duration_minutes: int
    is_available: bool
    combinations: list[TableCombinationOption] = Field(default_factory=list)


class ReservationAvailabilityResponse(BaseModel):
    branch_id: UUID
    branch_name: str
    timezone: str
    reservation_date: date
    party_size: int
    duration_minutes: int
    buffer_minutes: int
    is_closed: bool
    config: BranchReservationConfig
    slots: list[AvailabilitySlotResponse] = Field(default_factory=list)


class ReservationTableSnapshotResponse(BaseModel):
    table_id: UUID
    table_number_snapshot: str
    table_capacity_snapshot: int


class ReservationResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    branch_id: UUID
    customer_user_id: UUID | None
    reference_code: str
    source: ReservationSource
    status: ReservationStatus
    reservation_date: date
    start_time: time
    end_time: time
    starts_at: datetime
    ends_at: datetime
    party_size: int
    customer_name: str
    customer_email: str | None
    customer_phone: str
    special_requests: str | None
    staff_notes: str | None
    brand_name_snapshot: str
    branch_name_snapshot: str
    confirmed_at: datetime | None
    seated_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    no_show_at: datetime | None
    cancellation_reason: str | None
    last_modified_by_user_id: UUID | None
    last_modified_by_name_snapshot: str | None
    version: int
    tables: list[ReservationTableSnapshotResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CustomerReservationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: UUID
    reservation_date: date
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    party_size: int = Field(ge=1, le=100)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    preferred_table_ids: list[UUID] | None = Field(default=None, max_length=6)
    customer_name: str = Field(min_length=2, max_length=200)
    customer_email: str | None = Field(default=None, max_length=320)
    customer_phone: str = Field(min_length=5, max_length=32)
    special_requests: str | None = Field(default=None, max_length=1000)

    @field_validator("customer_name", "customer_phone")
    @classmethod
    def _strip_req(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be empty")
        return s


class StaffReservationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reservation_date: date
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    party_size: int = Field(ge=1, le=100)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    table_ids: list[UUID] | None = Field(default=None, max_length=6)
    customer_name: str = Field(min_length=2, max_length=200)
    customer_email: str | None = Field(default=None, max_length=320)
    customer_phone: str = Field(min_length=5, max_length=32)
    special_requests: str | None = Field(default=None, max_length=1000)
    staff_notes: str | None = Field(default=None, max_length=1000)
    source: ReservationSource = ReservationSource.STAFF
    seat_immediately: bool = False

    @field_validator("customer_name", "customer_phone")
    @classmethod
    def _strip_req(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be empty")
        return s


class ReservationTableAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_ids: list[UUID] = Field(min_length=1, max_length=6)


class ReservationCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class ReservationActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_notes: str | None = Field(default=None, max_length=1000)
