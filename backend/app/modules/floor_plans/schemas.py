from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.floor_plans.models import (
    DiningSectionType,
    FloorPlanVersionStatus,
    TableOperationalOverride,
    TableShape,
)
from app.modules.orders.models import OrderStatus, PaymentStatus


class FacilityType(StrEnum):
    WALL = "wall"
    DOOR = "door"
    WINDOW = "window"
    PARTITION = "partition"
    KITCHEN = "kitchen"
    RECEPTION = "reception"
    COUNTER = "counter"
    RESTROOM = "restroom"
    BAR = "bar"
    OTHER = "other"


class LiveTableStatus(StrEnum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    OCCUPIED = "occupied"
    AWAITING_SERVICE = "awaiting_service"
    AWAITING_PAYMENT = "awaiting_payment"
    CLEANING = "cleaning"
    UNAVAILABLE = "unavailable"


class TableStatusAction(StrEnum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    CLEANING = "cleaning"
    UNAVAILABLE = "unavailable"


# ---------------------------------------------------------------------------
# Versioned Layout Snapshot Schemas (validated strictly before save/publish)
# ---------------------------------------------------------------------------


class SnapshotFloor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str = Field(min_length=1, max_length=120)
    width: int = Field(default=1200, ge=400, le=5000)
    height: int = Field(default=800, ge=300, le=5000)
    canvas_settings: dict[str, Any] = Field(default_factory=dict)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Floor name cannot be empty")
        return s


class SnapshotSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    floor_id: UUID
    name: str = Field(min_length=1, max_length=120)
    section_type: DiningSectionType = DiningSectionType.INDOOR
    pos_x: float = Field(ge=-500, le=5000)
    pos_y: float = Field(ge=-500, le=5000)
    width: float = Field(gt=0, le=5000)
    height: float = Field(gt=0, le=5000)
    visual_props: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Section name cannot be empty")
        return s


class SnapshotTable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    floor_id: UUID
    section_id: UUID | None = None
    table_number: str = Field(min_length=1, max_length=64)
    capacity: int = Field(ge=1, le=50)
    shape: TableShape = TableShape.SQUARE
    pos_x: float = Field(ge=-500, le=5000)
    pos_y: float = Field(ge=-500, le=5000)
    width: float = Field(ge=20, le=1000)
    height: float = Field(ge=20, le=1000)
    rotation: float = Field(default=0.0, ge=-360, le=360)
    description: str | None = Field(default=None, max_length=500)
    visual_props: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("table_number")
    @classmethod
    def strip_table_number(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Table number cannot be empty")
        return s


class SnapshotElement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    floor_id: UUID
    element_type: FacilityType
    label: str | None = Field(default=None, max_length=120)
    pos_x: float = Field(ge=-500, le=5000)
    pos_y: float = Field(ge=-500, le=5000)
    width: float = Field(ge=4, le=5000)
    height: float = Field(ge=4, le=5000)
    rotation: float = Field(default=0.0, ge=-360, le=360)
    visual_props: dict[str, Any] = Field(default_factory=dict)


class FloorPlanLayoutSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    floors: list[SnapshotFloor] = Field(default_factory=list)
    sections: list[SnapshotSection] = Field(default_factory=list)
    tables: list[SnapshotTable] = Field(default_factory=list)
    elements: list[SnapshotElement] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_layout_integrity(self) -> "FloorPlanLayoutSnapshot":
        floor_ids: set[UUID] = set()
        for floor in self.floors:
            if floor.id in floor_ids:
                raise ValueError(f"Duplicate floor id: {floor.id}")
            floor_ids.add(floor.id)

        section_floor_map: dict[UUID, UUID] = {}
        for section in self.sections:
            if section.id in section_floor_map:
                raise ValueError(f"Duplicate section id: {section.id}")
            if section.floor_id not in floor_ids:
                raise ValueError(
                    f"Section '{section.name}' references unknown floor_id: {section.floor_id}"
                )
            section_floor_map[section.id] = section.floor_id

        table_ids: set[UUID] = set()
        seen_numbers: set[str] = set()
        for table in self.tables:
            if table.id in table_ids:
                raise ValueError(f"Duplicate table id: {table.id}")
            table_ids.add(table.id)

            if table.floor_id not in floor_ids:
                raise ValueError(
                    f"Table '{table.table_number}' references unknown floor_id: {table.floor_id}"
                )

            if table.section_id is not None:
                sec_floor = section_floor_map.get(table.section_id)
                if sec_floor is None:
                    raise ValueError(
                        f"Table '{table.table_number}' references unknown section_id: "
                        f"{table.section_id}"
                    )
                if sec_floor != table.floor_id:
                    raise ValueError(
                        f"Table '{table.table_number}' section must belong to the same floor"
                    )

            key = table.table_number.lower()
            if key in seen_numbers:
                raise ValueError(f"Duplicate table number in layout: '{table.table_number}'")
            seen_numbers.add(key)

        element_ids: set[UUID] = set()
        for el in self.elements:
            if el.id in element_ids:
                raise ValueError(f"Duplicate element id: {el.id}")
            element_ids.add(el.id)
            if el.floor_id not in floor_ids:
                raise ValueError(f"Element '{el.id}' references unknown floor_id: {el.floor_id}")

        return self


# ---------------------------------------------------------------------------
# Normalized CRUD Schemas (Floor, DiningSection, DiningTable)
# ---------------------------------------------------------------------------


class FloorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    width: int = Field(default=1200, ge=400, le=5000)
    height: int = Field(default=800, ge=300, le=5000)
    canvas_settings: dict[str, Any] = Field(default_factory=dict)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True


class FloorUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    width: int | None = Field(default=None, ge=400, le=5000)
    height: int | None = Field(default=None, ge=300, le=5000)
    canvas_settings: dict[str, Any] | None = None
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class FloorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    branch_id: UUID
    name: str
    width: int
    height: int
    canvas_settings: dict[str, Any]
    display_order: int
    is_active: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    floor_id: UUID
    name: str = Field(min_length=1, max_length=120)
    section_type: DiningSectionType = DiningSectionType.INDOOR
    pos_x: float = Field(default=0.0, ge=-500, le=5000)
    pos_y: float = Field(default=0.0, ge=-500, le=5000)
    width: float = Field(default=300.0, gt=0, le=5000)
    height: float = Field(default=220.0, gt=0, le=5000)
    visual_props: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class SectionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    floor_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    section_type: DiningSectionType | None = None
    pos_x: float | None = Field(default=None, ge=-500, le=5000)
    pos_y: float | None = Field(default=None, ge=-500, le=5000)
    width: float | None = Field(default=None, gt=0, le=5000)
    height: float | None = Field(default=None, gt=0, le=5000)
    visual_props: dict[str, Any] | None = None
    is_active: bool | None = None


class SectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    branch_id: UUID
    floor_id: UUID
    name: str
    section_type: DiningSectionType
    pos_x: float
    pos_y: float
    width: float
    height: float
    visual_props: dict[str, Any]
    is_active: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TableCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    floor_id: UUID
    section_id: UUID | None = None
    table_number: str = Field(min_length=1, max_length=64)
    capacity: int = Field(default=4, ge=1, le=50)
    shape: TableShape = TableShape.SQUARE
    pos_x: float = Field(default=100.0, ge=-500, le=5000)
    pos_y: float = Field(default=100.0, ge=-500, le=5000)
    width: float = Field(default=80.0, ge=20, le=1000)
    height: float = Field(default=80.0, ge=20, le=1000)
    rotation: float = Field(default=0.0, ge=-360, le=360)
    description: str | None = Field(default=None, max_length=500)
    visual_props: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("table_number")
    @classmethod
    def strip_num(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Table number cannot be empty")
        return s


class TableUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    floor_id: UUID | None = None
    section_id: UUID | None = None
    table_number: str | None = Field(default=None, min_length=1, max_length=64)
    capacity: int | None = Field(default=None, ge=1, le=50)
    shape: TableShape | None = None
    pos_x: float | None = Field(default=None, ge=-500, le=5000)
    pos_y: float | None = Field(default=None, ge=-500, le=5000)
    width: float | None = Field(default=None, ge=20, le=1000)
    height: float | None = Field(default=None, ge=20, le=1000)
    rotation: float | None = Field(default=None, ge=-360, le=360)
    description: str | None = Field(default=None, max_length=500)
    visual_props: dict[str, Any] | None = None
    is_active: bool | None = None

    @field_validator("table_number")
    @classmethod
    def strip_num(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Table number cannot be empty")
        return s


class TableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    branch_id: UUID
    floor_id: UUID
    section_id: UUID | None
    table_number: str
    capacity: int
    shape: TableShape
    pos_x: float
    pos_y: float
    width: float
    height: float
    rotation: float
    description: str | None
    visual_props: dict[str, Any]
    operational_status_override: TableOperationalOverride | None
    operational_status_updated_at: datetime | None
    is_active: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Version Management Schemas
# ---------------------------------------------------------------------------


class DraftCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    source_version_id: UUID | None = None
    layout_snapshot: FloorPlanLayoutSnapshot | None = None


class DraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_edit_revision: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    layout_snapshot: FloorPlanLayoutSnapshot


class PublishVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_edit_revision: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)


class RestoreVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    publish_immediately: bool = False


class FloorPlanVersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    branch_id: UUID
    version_number: int
    status: FloorPlanVersionStatus
    is_active_published: bool
    edit_revision: int
    title: str | None
    notes: str | None
    restored_from_version_id: UUID | None
    created_by_user_id: UUID | None
    published_by_user_id: UUID | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    floor_count: int = 0
    table_count: int = 0


class FloorPlanVersionDetail(FloorPlanVersionSummary):
    layout_snapshot: FloorPlanLayoutSnapshot


# ---------------------------------------------------------------------------
# Live Operations Schemas
# ---------------------------------------------------------------------------


class TableStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TableStatusAction


class LiveTableOrderSummary(BaseModel):
    id: UUID
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus
    total_amount: Decimal
    currency_code: str
    item_count: int
    version: int
    served_at: datetime | None
    paid_at: datetime | None
    customer_notes: str | None
    table_label: str | None
    created_at: datetime
    status_updated_at: datetime


class LiveTableReservationSummary(BaseModel):
    id: UUID
    reference_code: str
    status: str
    customer_name: str
    party_size: int
    starts_at: datetime
    ends_at: datetime
    special_requests: str | None = None


class LiveTableSessionSummary(BaseModel):
    id: UUID
    opened_at: datetime
    expires_at: datetime
    guest_count: int | None = None
    order_count: int = 0


class LiveTableStateResponse(BaseModel):
    table_id: UUID
    floor_id: UUID
    section_id: UUID | None
    table_number: str
    capacity: int
    shape: TableShape
    is_active: bool
    operational_status_override: TableOperationalOverride | None
    live_status: LiveTableStatus
    active_orders: list[LiveTableOrderSummary] = Field(default_factory=list)
    active_reservation: LiveTableReservationSummary | None = None
    upcoming_reservations: list[LiveTableReservationSummary] = Field(default_factory=list)
    active_session: LiveTableSessionSummary | None = None


class LiveFloorPlanResponse(BaseModel):
    branch_id: UUID
    tenant_id: UUID
    published_version: FloorPlanVersionSummary | None
    layout: FloorPlanLayoutSnapshot
    tables: list[LiveTableStateResponse]
    status_counts: dict[str, int]
    generated_at: datetime
