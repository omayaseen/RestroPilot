from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request

from app.api.deps import CurrentUser, DbSession, TenantContext, require_branch_access
from app.modules.identity.models import RestaurantRole
from app.modules.payments import service
from app.modules.payments.models import PaymentProvider, PaymentTransactionStatus
from app.modules.payments.schemas import (
    PaginatedPaymentsResponse,
    PaymentTransactionResponse,
    RazorpayFailRequest,
    RazorpayOrderCreateResponse,
    RazorpayVerifyRequest,
    SimulateMockCheckoutRequest,
    WebhookAckResponse,
)

customer_payments_router = APIRouter(prefix="/payments", tags=["Payments"])
branch_payments_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/payments",
    tags=["Branch Payments"],
)
webhooks_router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

PaymentViewRoles = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}
        )
    ),
]


# ---------------------------------------------------------------------------
# Customer Online Payment (Razorpay Test Mode)
# ---------------------------------------------------------------------------


@customer_payments_router.post(
    "/orders/{order_id}/razorpay/create",
    response_model=RazorpayOrderCreateResponse,
)
async def api_create_razorpay_order(
    order_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> RazorpayOrderCreateResponse:
    return await service.create_razorpay_order_for_customer(
        db, customer=current_user, order_id=order_id
    )


@customer_payments_router.post(
    "/orders/{order_id}/razorpay/verify",
    response_model=PaymentTransactionResponse,
)
async def api_verify_razorpay_payment(
    order_id: UUID,
    payload: RazorpayVerifyRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PaymentTransactionResponse:
    return await service.verify_razorpay_payment_for_customer(
        db, customer=current_user, order_id=order_id, payload=payload
    )


@customer_payments_router.post(
    "/orders/{order_id}/razorpay/fail",
    response_model=PaymentTransactionResponse,
)
async def api_record_razorpay_failure(
    order_id: UUID,
    payload: RazorpayFailRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PaymentTransactionResponse:
    return await service.record_razorpay_failure_for_customer(
        db, customer=current_user, order_id=order_id, payload=payload
    )


@customer_payments_router.post(
    "/orders/{order_id}/razorpay/simulate-test-checkout",
    response_model=PaymentTransactionResponse,
)
async def api_simulate_mock_checkout(
    order_id: UUID,
    payload: SimulateMockCheckoutRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PaymentTransactionResponse:
    return await service.simulate_mock_razorpay_checkout(
        db,
        customer=current_user,
        order_id=order_id,
        razorpay_order_id=payload.razorpay_order_id,
        succeed=payload.succeed,
    )


@customer_payments_router.get(
    "/orders/{order_id}",
    response_model=list[PaymentTransactionResponse],
)
async def api_list_my_order_payments(
    order_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> list[PaymentTransactionResponse]:
    return await service.list_customer_order_payments(db, customer=current_user, order_id=order_id)


# ---------------------------------------------------------------------------
# Staff Branch Payment History
# ---------------------------------------------------------------------------


@branch_payments_router.get("", response_model=PaginatedPaymentsResponse)
async def api_list_branch_payments(
    ctx: PaymentViewRoles,
    db: DbSession,
    status_filter: Annotated[PaymentTransactionStatus | None, Query(alias="status")] = None,
    provider_filter: Annotated[PaymentProvider | None, Query(alias="provider")] = None,
    order_id: Annotated[UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PaginatedPaymentsResponse:
    return await service.list_branch_payments(
        db,
        ctx=ctx,
        status_filter=status_filter,
        provider_filter=provider_filter,
        order_id=order_id,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Public Razorpay Webhook (HMAC-SHA256 verified + idempotent)
# ---------------------------------------------------------------------------


@webhooks_router.post("/razorpay", response_model=WebhookAckResponse)
async def api_razorpay_webhook(
    request: Request,
    db: DbSession,
    x_razorpay_signature: Annotated[str | None, Header(alias="X-Razorpay-Signature")] = None,
    x_razorpay_event_id: Annotated[str | None, Header(alias="X-Razorpay-Event-Id")] = None,
) -> WebhookAckResponse:
    raw_body = await request.body()
    return await service.process_razorpay_webhook(
        db,
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id_header=x_razorpay_event_id,
    )
