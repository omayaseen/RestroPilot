from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.inventory.models import InventoryAdjustmentReason


class InventoryItemResponse(BaseModel):
    menu_item_id: UUID
    item_name: str
    category_name: str
    base_is_available: bool
    effective_is_available: bool
    inventory_id: UUID | None = None
    is_tracked: bool = False
    quantity_on_hand: int | None = None
    low_stock_threshold: int | None = None
    unit: str = "portions"
    auto_disable_on_zero: bool = True
    auto_disabled_by_stock: bool = False
    stock_status: Literal["untracked", "in_stock", "low_stock", "out_of_stock"] = "untracked"
    updated_at: datetime | None = None


class InventoryListResponse(BaseModel):
    branch_id: UUID
    tracked_count: int
    low_stock_count: int
    out_of_stock_count: int
    items: list[InventoryItemResponse]


class InventoryUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_tracked: bool = True
    quantity_on_hand: int = Field(ge=0, le=1_000_000)
    low_stock_threshold: int = Field(default=5, ge=0, le=1_000_000)
    unit: str = Field(default="portions", min_length=1, max_length=32)
    auto_disable_on_zero: bool = True
    restore_availability: bool = True
    note: str | None = Field(default=None, max_length=500)

    @field_validator("unit")
    @classmethod
    def _strip_unit(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Unit cannot be empty")
        return s


class InventoryAdjustRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["manual_restock", "manual_deduction", "manual_set", "spoilage"]
    delta: int | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    new_quantity: int | None = Field(default=None, ge=0, le=1_000_000)
    restore_availability: bool = True
    note: str | None = Field(default=None, max_length=500)


class InventoryAdjustmentResponse(BaseModel):
    id: UUID
    inventory_id: UUID
    branch_id: UUID
    menu_item_id: UUID
    item_name: str | None = None
    order_id: UUID | None
    reason: InventoryAdjustmentReason
    quantity_delta: int
    quantity_before: int
    quantity_after: int
    note: str | None
    performed_by_user_id: UUID | None
    performed_by_name_snapshot: str | None
    created_at: datetime


class PaginatedInventoryAdjustmentsResponse(BaseModel):
    items: list[InventoryAdjustmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
