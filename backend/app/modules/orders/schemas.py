from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

from app.modules.menus.models import OptionGroupType
from app.modules.orders.models import OrderStatus, OrderType, PaymentMethod, PaymentStatus

Money = Annotated[Decimal, PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str)]
OptionalMoney = Annotated[
    Decimal | None,
    PlainSerializer(lambda v: None if v is None else f"{Decimal(v):.2f}", return_type=str | None),
]


class DineInInfoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_label: str = Field(min_length=1, max_length=64)
    table_id: UUID | None = None
    guest_count: int | None = Field(default=None, ge=1, le=50)

    @field_validator("table_label")
    @classmethod
    def _strip_label(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Table label is required for dine-in orders")
        return cleaned


class DeliveryAddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=5, max_length=32)
    address_line: str = Field(min_length=4, max_length=300)
    city: str = Field(min_length=2, max_length=100)
    state_region: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    instructions: str | None = Field(default=None, max_length=500)


class PickupInfoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact_name: str = Field(min_length=2, max_length=160)
    contact_phone: str = Field(min_length=5, max_length=32)
    requested_pickup_time: str | None = Field(default=None, max_length=64)
    instructions: str | None = Field(default=None, max_length=500)


class OrderItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: UUID
    quantity: int = Field(ge=1, le=100)
    selected_option_ids: list[UUID] = Field(default_factory=list)
    item_notes: str | None = Field(default=None, max_length=500)
    expected_unit_price: Decimal | None = Field(default=None, ge=0)

    @field_validator("expected_unit_price")
    @classmethod
    def _quantize(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else value.quantize(Decimal("0.01"))


class CartQuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_type: OrderType
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)


class CartIssue(BaseModel):
    line_index: int | None = None
    menu_item_id: UUID | None = None
    code: str
    message: str
    previous_unit_price: OptionalMoney = None
    current_unit_price: OptionalMoney = None


class CartQuotedOption(BaseModel):
    option_id: UUID
    group_id: UUID
    group_name: str
    group_type: OptionGroupType
    name: str
    price_adjustment: Money


class CartQuotedLine(BaseModel):
    line_index: int
    menu_item_id: UUID
    item_name: str
    quantity: int
    base_unit_price: Money
    options_total: Money
    unit_price: Money
    line_total: Money
    item_notes: str | None
    selected_options: list[CartQuotedOption]


class CartQuoteResponse(BaseModel):
    is_valid: bool
    branch_id: UUID
    branch_name: str
    order_type: OrderType
    currency_code: str
    subtotal: Money
    tax_rate_percent: Money
    tax_amount: Money
    delivery_fee: Money
    discount_amount: Money
    total_amount: Money
    min_order_amount: OptionalMoney
    items: list[CartQuotedLine]
    issues: list[CartIssue]


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: UUID
    order_type: OrderType
    payment_method: PaymentMethod | None = None
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)
    dine_in_info: DineInInfoInput | None = None
    qr_session_token: str | None = Field(default=None, min_length=16, max_length=128)
    delivery_address: DeliveryAddressInput | None = None
    pickup_info: PickupInfoInput | None = None
    customer_notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def _validate_order_type_details(self) -> "OrderCreateRequest":
        if self.qr_session_token is not None and self.order_type != OrderType.DINE_IN:
            raise ValueError("qr_session_token is only valid for dine-in orders")
        if (
            self.order_type == OrderType.DINE_IN
            and self.dine_in_info is None
            and self.qr_session_token is None
        ):
            raise ValueError("dine_in_info or qr_session_token is required for dine-in orders")
        if self.order_type == OrderType.DELIVERY and self.delivery_address is None:
            raise ValueError("delivery_address is required for delivery orders")
        if self.order_type == OrderType.TAKEAWAY and self.pickup_info is None:
            raise ValueError("pickup_info is required for takeaway orders")
        return self


class OrderItemOptionResponse(BaseModel):
    id: UUID
    menu_option_id: UUID
    group_name_snapshot: str
    group_type_snapshot: OptionGroupType
    option_name_snapshot: str
    price_adjustment_snapshot: Money


class OrderItemResponse(BaseModel):
    id: UUID
    menu_item_id: UUID
    item_name_snapshot: str
    item_description_snapshot: str | None
    item_version_snapshot: int
    base_unit_price_snapshot: Money
    options_total_snapshot: Money
    unit_price_snapshot: Money
    quantity: int
    line_total: Money
    item_notes: str | None
    options: list[OrderItemOptionResponse]


class OrderStatusHistoryEntry(BaseModel):
    id: UUID
    from_status: OrderStatus | None
    to_status: OrderStatus
    changed_by_user_id: UUID | None
    changed_by_name_snapshot: str | None
    changed_by_role: str | None
    note: str | None
    created_at: datetime


class OrderSummaryResponse(BaseModel):
    id: UUID
    order_number: str
    tenant_id: UUID
    brand_id: UUID
    branch_id: UUID
    brand_name_snapshot: str
    branch_name_snapshot: str
    branch_code_snapshot: str
    order_type: OrderType
    status: OrderStatus
    version: int
    status_updated_at: datetime
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    paid_at: datetime | None
    served_at: datetime | None
    table_label: str | None
    table_session_id: UUID | None = None
    is_guest_order: bool = False
    guest_name: str | None = None
    currency_code: str
    subtotal: Money
    tax_amount: Money
    delivery_fee: Money
    discount_amount: Money
    total_amount: Money
    item_count: int
    created_at: datetime


class OrderDetailResponse(OrderSummaryResponse):
    customer_user_id: UUID | None
    tax_rate_percent: Money
    table_id: UUID | None
    dine_in_info: dict[str, Any]
    delivery_address: dict[str, Any]
    pickup_info: dict[str, Any]
    customer_notes: str | None
    updated_at: datetime
    items: list[OrderItemResponse]
    status_history: list[OrderStatusHistoryEntry] = Field(default_factory=list)


class GuestQrOrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: UUID
    qr_session_token: str = Field(min_length=16, max_length=128)
    payment_method: PaymentMethod = PaymentMethod.PAY_AT_COUNTER
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)
    guest_name: str | None = Field(default=None, max_length=120)
    guest_count: int | None = Field(default=None, ge=1, le=50)
    customer_notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


class OrderTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class OrderCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Cancellation reason must be at least 3 characters")
        return cleaned


class ConfirmPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class MarkServedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class PaginatedBranchOrdersResponse(BaseModel):
    items: list[OrderDetailResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class KdsOrdersResponse(BaseModel):
    branch_id: UUID
    delay_threshold_minutes: int
    incoming: list[OrderDetailResponse]
    preparing: list[OrderDetailResponse]
    ready: list[OrderDetailResponse]


class BranchOrderStatsResponse(BaseModel):
    branch_id: UUID
    total_orders: int
    active_orders: int
    completed_orders: int
    rejected_or_cancelled_orders: int
    unpaid_orders: int
    total_revenue: Money
    paid_revenue: Money
    counts_by_status: dict[str, int]
    counts_by_order_type: dict[str, int]
