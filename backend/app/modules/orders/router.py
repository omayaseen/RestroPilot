from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.api.deps import CurrentUser, DbSession, TenantContext, require_branch_access
from app.modules.identity.models import RestaurantRole
from app.modules.orders.models import OrderStatus, OrderType, PaymentStatus
from app.modules.orders.schemas import (
    BranchOrderStatsResponse,
    CartQuoteRequest,
    CartQuoteResponse,
    ConfirmPaymentRequest,
    KdsOrdersResponse,
    MarkServedRequest,
    OrderCancelRequest,
    OrderCreateRequest,
    OrderDetailResponse,
    OrderSummaryResponse,
    OrderTransitionRequest,
    PaginatedBranchOrdersResponse,
)
from app.modules.orders.service import (
    cancel_customer_order,
    confirm_branch_order_payment,
    create_order,
    expire_unpaid_online_order,
    get_branch_kds_orders,
    get_branch_order,
    get_branch_order_stats,
    get_customer_order,
    list_branch_orders_paginated,
    list_customer_orders,
    mark_branch_order_served,
    quote_cart,
    transition_branch_order,
)

public_orders_router = APIRouter(prefix="/public", tags=["Public Catalog"])
customer_orders_router = APIRouter(prefix="/orders", tags=["Orders"])
branch_orders_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/orders",
    tags=["Branch Orders"],
)

AnyBranchMember = Annotated[TenantContext, Depends(require_branch_access())]
KitchenOps = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.KITCHEN_STAFF}
        )
    ),
]
StatsOps = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}
        )
    ),
]
PaymentOps = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}
        )
    ),
]
ServeOps = Annotated[
    TenantContext,
    Depends(
        require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER})
    ),
]


@public_orders_router.post(
    "/branches/{branch_id}/cart/quote",
    response_model=CartQuoteResponse,
)
async def api_quote_cart(
    branch_id: UUID,
    payload: CartQuoteRequest,
    db: DbSession,
) -> CartQuoteResponse:
    """Validate cart selections, detect stale menu changes, and compute totals."""
    return await quote_cart(db, branch_id, payload)


@customer_orders_router.post(
    "",
    response_model=OrderDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_order(
    payload: OrderCreateRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> OrderDetailResponse:
    """Place an order with backend-calculated pricing and immutable menu snapshots."""
    order, replayed = await create_order(
        db,
        customer=current_user,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
        response.headers["X-Idempotency-Replayed"] = "true"
    return order


@customer_orders_router.get("/me", response_model=list[OrderSummaryResponse])
async def api_list_my_orders(
    current_user: CurrentUser,
    db: DbSession,
) -> list[OrderSummaryResponse]:
    """List orders belonging to the authenticated customer."""
    return await list_customer_orders(db, current_user)


@customer_orders_router.get("/{order_id}", response_model=OrderDetailResponse)
async def api_get_my_order(
    order_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderDetailResponse:
    """Get full immutable order snapshot belonging to the authenticated customer."""
    return await get_customer_order(db, current_user, order_id)


@customer_orders_router.post("/{order_id}/cancel", response_model=OrderDetailResponse)
async def api_cancel_my_order(
    order_id: UUID,
    payload: OrderCancelRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderDetailResponse:
    """Allow a customer to cancel their own order only while it is still 'placed'."""
    return await cancel_customer_order(db, current_user, order_id, payload)


# NOTE: Register static routes (/kds, /stats) BEFORE /{order_id}.


@branch_orders_router.get("/kds", response_model=KdsOrdersResponse)
async def api_branch_kds_orders(
    ctx: KitchenOps,
    db: DbSession,
) -> KdsOrdersResponse:
    """Fetch active KDS queue grouped into incoming, preparing, and ready."""
    return await get_branch_kds_orders(db, ctx)


@branch_orders_router.get("/stats", response_model=BranchOrderStatsResponse)
async def api_branch_order_stats(
    ctx: StatsOps,
    db: DbSession,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> BranchOrderStatsResponse:
    """Fetch operational order statistics for the authorized branch."""
    return await get_branch_order_stats(db, ctx, date_from=date_from, date_to=date_to)


@branch_orders_router.get("", response_model=PaginatedBranchOrdersResponse)
async def api_list_branch_orders(
    ctx: AnyBranchMember,
    db: DbSession,
    status_filter: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
    order_type: Annotated[OrderType | None, Query()] = None,
    payment_status: Annotated[PaymentStatus | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedBranchOrdersResponse:
    """List branch orders with filtering, pagination, and date-based queries."""
    return await list_branch_orders_paginated(
        db,
        ctx,
        statuses=status_filter,
        order_type=order_type,
        payment_status=payment_status,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )


@branch_orders_router.get("/{order_id}", response_model=OrderDetailResponse)
async def api_get_branch_order(
    order_id: UUID,
    ctx: AnyBranchMember,
    db: DbSession,
) -> OrderDetailResponse:
    """Get full order snapshot scoped strictly to the authorized tenant and branch."""
    return await get_branch_order(db, ctx, order_id)


@branch_orders_router.post("/{order_id}/transition", response_model=OrderDetailResponse)
async def api_transition_branch_order(
    order_id: UUID,
    payload: OrderTransitionRequest,
    ctx: AnyBranchMember,
    db: DbSession,
) -> OrderDetailResponse:
    """Execute a validated, role-checked, row-locked order status transition."""
    return await transition_branch_order(db, ctx, order_id, payload)


@branch_orders_router.post("/{order_id}/confirm-payment", response_model=OrderDetailResponse)
async def api_confirm_branch_order_payment(
    order_id: UUID,
    ctx: PaymentOps,
    db: DbSession,
    payload: ConfirmPaymentRequest | None = None,
) -> OrderDetailResponse:
    """Manually confirm payment for a branch order (no gateway integration)."""
    return await confirm_branch_order_payment(db, ctx, order_id, payload or ConfirmPaymentRequest())


@branch_orders_router.post("/{order_id}/mark-served", response_model=OrderDetailResponse)
async def api_mark_branch_order_served(
    order_id: UUID,
    ctx: ServeOps,
    db: DbSession,
    payload: MarkServedRequest | None = None,
) -> OrderDetailResponse:
    """Mark a ready dine-in order as served to the table."""
    return await mark_branch_order_served(db, ctx, order_id, payload or MarkServedRequest())


@branch_orders_router.post("/{order_id}/expire-unpaid", response_model=OrderDetailResponse)
async def api_expire_unpaid_online_order(
    order_id: UUID,
    ctx: PaymentOps,
    db: DbSession,
) -> OrderDetailResponse:
    """Expire and cancel an unpaid online-payment order, restoring reserved inventory."""
    return await expire_unpaid_online_order(db, ctx, order_id)
