from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.models import PaymentMethod
from app.modules.payments.models import PaymentProvider, PaymentTransactionStatus


class PaymentTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    branch_id: UUID
    order_id: UUID
    customer_user_id: UUID | None
    provider: PaymentProvider
    payment_method: PaymentMethod
    status: PaymentTransactionStatus
    amount: Decimal
    currency_code: str
    provider_order_id: str | None
    provider_payment_id: str | None
    failure_code: str | None
    failure_reason: str | None
    refunded_amount: Decimal
    refund_reference: str | None
    refund_status: str | None
    verified_at: datetime | None
    verified_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class PaginatedPaymentsResponse(BaseModel):
    items: list[PaymentTransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class RazorpayOrderCreateResponse(BaseModel):
    transaction_id: UUID
    order_id: UUID
    order_number: str
    razorpay_order_id: str
    key_id: str
    amount_paise: int
    amount: Decimal
    currency_code: str
    mode: str


class RazorpayVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    razorpay_order_id: str = Field(min_length=4, max_length=120)
    razorpay_payment_id: str = Field(min_length=4, max_length=120)
    razorpay_signature: str = Field(min_length=8, max_length=256)


class RazorpayFailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    razorpay_order_id: str = Field(min_length=4, max_length=120)
    failure_code: str | None = Field(default="PAYMENT_FAILED", max_length=100)
    failure_reason: str | None = Field(default="Payment was declined or cancelled", max_length=500)


class SimulateMockCheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    razorpay_order_id: str = Field(min_length=4, max_length=120)
    succeed: bool = True


class WebhookAckResponse(BaseModel):
    status: str
    event_id: str
    event_type: str | None = None
    details: dict[str, Any] | None = None
