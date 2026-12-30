from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.api.deps import DbSession, OptionalCurrentUser, TenantContext, require_branch_access
from app.modules.identity.models import RestaurantRole
from app.modules.orders.models import OrderType
from app.modules.orders.schemas import (
    DineInInfoInput,
    GuestQrOrderCreateRequest,
    OrderCreateRequest,
    OrderDetailResponse,
)
from app.modules.orders.service import create_order, get_guest_session_order
from app.modules.qr_ordering import service
from app.modules.qr_ordering.schemas import (
    OpenTableSessionRequest,
    PublicQrContextResponse,
    PublicQrSessionResponse,
    QrCodeResponse,
    QrTableOverviewItem,
    TableSessionResponse,
)

public_qr_router = APIRouter(prefix="/public/qr", tags=["QR Ordering"])
branch_qr_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/qr",
    tags=["Branch QR & Sessions"],
)

QrViewRoles = Annotated[
    TenantContext,
    Depends(
        require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER})
    ),
]
QrManageRoles = Annotated[
    TenantContext,
    Depends(require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]
SessionViewRoles = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {
                RestaurantRole.OWNER,
                RestaurantRole.MANAGER,
                RestaurantRole.WAITER,
                RestaurantRole.CASHIER,
            }
        )
    ),
]


# ---------------------------------------------------------------------------
# Staff QR & Table Session Management
# ---------------------------------------------------------------------------


@branch_qr_router.get("/tables", response_model=list[QrTableOverviewItem])
async def api_list_qr_tables(
    ctx: QrViewRoles,
    db: DbSession,
) -> list[QrTableOverviewItem]:
    return await service.list_branch_qr_tables(db, ctx=ctx)


@branch_qr_router.post(
    "/tables/{table_id}/generate",
    response_model=QrCodeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_generate_table_qr(
    table_id: UUID,
    ctx: QrManageRoles,
    db: DbSession,
) -> QrCodeResponse:
    return await service.generate_table_qr(db, ctx=ctx, table_id=table_id)


@branch_qr_router.post("/tables/{table_id}/revoke", response_model=QrCodeResponse)
async def api_revoke_table_qr(
    table_id: UUID,
    ctx: QrManageRoles,
    db: DbSession,
) -> QrCodeResponse:
    return await service.revoke_table_qr(db, ctx=ctx, table_id=table_id)


@branch_qr_router.get("/sessions", response_model=list[TableSessionResponse])
async def api_list_table_sessions(
    ctx: SessionViewRoles,
    db: DbSession,
    include_closed: Annotated[bool, Query()] = False,
) -> list[TableSessionResponse]:
    return await service.list_branch_sessions(db, ctx=ctx, include_closed=include_closed)


@branch_qr_router.post(
    "/tables/{table_id}/sessions/open",
    response_model=TableSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_open_table_session(
    table_id: UUID,
    ctx: QrViewRoles,
    db: DbSession,
    payload: OpenTableSessionRequest | None = None,
) -> TableSessionResponse:
    return await service.staff_open_table_session(
        db,
        ctx=ctx,
        table_id=table_id,
        payload=payload or OpenTableSessionRequest(),
    )


@branch_qr_router.post("/sessions/{session_id}/close", response_model=TableSessionResponse)
async def api_close_table_session(
    session_id: UUID,
    ctx: SessionViewRoles,
    db: DbSession,
) -> TableSessionResponse:
    return await service.staff_close_table_session(db, ctx=ctx, session_id=session_id)


# ---------------------------------------------------------------------------
# Public QR Scan & Session Endpoints (register /sessions BEFORE /{qr_token})
# ---------------------------------------------------------------------------


@public_qr_router.post(
    "/orders",
    response_model=OrderDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_guest_qr_order(
    payload: GuestQrOrderCreateRequest,
    response: Response,
    db: DbSession,
    current_user: OptionalCurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> OrderDetailResponse:
    """Place a dine-in order directly against a verified table QR session (no account required)."""
    order_req = OrderCreateRequest(
        branch_id=payload.branch_id,
        order_type=OrderType.DINE_IN,
        payment_method=payload.payment_method,
        items=payload.items,
        qr_session_token=payload.qr_session_token,
        dine_in_info=(
            DineInInfoInput(table_label="QR", guest_count=payload.guest_count)
            if payload.guest_count is not None
            else None
        ),
        customer_notes=payload.customer_notes,
        idempotency_key=payload.idempotency_key,
    )
    order, replayed = await create_order(
        db,
        customer=current_user,
        payload=order_req,
        header_idempotency_key=idempotency_key,
        guest_name=payload.guest_name,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
        response.headers["X-Idempotency-Replayed"] = "true"
    return order


@public_qr_router.get(
    "/sessions/{session_token}/orders/{order_id}",
    response_model=OrderDetailResponse,
)
async def api_get_guest_session_order(
    session_token: str,
    order_id: UUID,
    db: DbSession,
) -> OrderDetailResponse:
    """Fetch a single order snapshot scoped strictly to the supplied table session token."""
    return await get_guest_session_order(db, session_token=session_token, order_id=order_id)


@public_qr_router.get("/sessions/{session_token}", response_model=PublicQrSessionResponse)
async def api_get_public_qr_session(
    session_token: str,
    db: DbSession,
) -> PublicQrSessionResponse:
    return await service.get_public_qr_session(db, session_token)


@public_qr_router.get("/{qr_token}", response_model=PublicQrContextResponse)
async def api_get_public_qr_context(
    qr_token: str,
    db: DbSession,
) -> PublicQrContextResponse:
    return await service.get_public_qr_context(db, qr_token)


@public_qr_router.post(
    "/{qr_token}/session",
    response_model=PublicQrSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_open_or_join_qr_session(
    qr_token: str,
    db: DbSession,
    current_user: OptionalCurrentUser,
) -> PublicQrSessionResponse:
    return await service.open_or_join_public_qr_session(
        db, qr_token=qr_token, current_user=current_user
    )
