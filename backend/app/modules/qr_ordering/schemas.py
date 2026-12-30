from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.models import OrderStatus, PaymentStatus
from app.modules.qr_ordering.models import TableSessionStatus


class QrCodeResponse(BaseModel):
    id: UUID
    table_id: UUID
    token: str
    scan_path: str
    is_active: bool
    created_at: datetime
    revoked_at: datetime | None
    last_scanned_at: datetime | None


class SessionOrderSummary(BaseModel):
    id: UUID
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus
    total_amount: Decimal
    currency_code: str
    item_count: int
    created_at: datetime


class TableSessionResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    branch_id: UUID
    table_id: UUID
    table_number_snapshot: str
    qr_code_id: UUID | None
    reservation_id: UUID | None
    status: TableSessionStatus
    guest_count: int | None
    opened_at: datetime
    expires_at: datetime
    closed_at: datetime | None
    notes: str | None
    order_count: int = 0
    total_amount: Decimal = Decimal("0.00")
    orders: list[SessionOrderSummary] = Field(default_factory=list)


class QrTableOverviewItem(BaseModel):
    table_id: UUID
    table_number: str
    capacity: int
    floor_id: UUID
    floor_name: str
    section_name: str | None
    is_active: bool
    active_qr: QrCodeResponse | None
    open_session: TableSessionResponse | None


class OpenTableSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guest_count: int | None = Field(default=None, ge=1, le=50)
    reservation_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class PublicQrContextResponse(BaseModel):
    qr_code_id: UUID
    qr_token: str
    brand_id: UUID
    brand_name: str
    brand_slug: str
    brand_logo_url: str | None
    branch_id: UUID
    branch_name: str
    branch_code: str
    currency_code: str
    is_ordering_enabled: bool
    supports_dine_in: bool
    table_id: UUID
    table_number: str
    capacity: int
    floor_name: str
    section_name: str | None
    open_session_id: UUID | None
    open_session_order_count: int


class PublicQrSessionResponse(BaseModel):
    session_token: str
    session: TableSessionResponse
    brand_slug: str
    brand_name: str
    branch_id: UUID
    branch_name: str
    currency_code: str
    table_id: UUID
    table_number: str
