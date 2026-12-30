from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession
from app.core.exceptions import UnauthorizedError
from app.core.realtime import BranchSocketClient, realtime_broker
from app.core.security import decode_token
from app.modules.identity.models import RestaurantMembership, User
from app.modules.orders.models import Order
from app.modules.tenants.models import Branch, Tenant, TenantStatus

ws_router = APIRouter(prefix="/ws", tags=["Real-Time"])


async def _authenticate_ws_user(websocket: WebSocket, db: AsyncSession) -> User | None:
    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        return None

    try:
        payload = decode_token(token, expected_type="access")
        user_id = UUID(str(payload.get("sub")))
    except (UnauthorizedError, ValueError, TypeError):
        return None

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


async def _reject_ws(websocket: WebSocket, *, code: int, reason: str) -> None:
    """Accept then close with an application code so clients reliably receive 4401/4403."""
    await websocket.accept()
    await websocket.close(code=code, reason=reason)


async def _listen_loop(websocket: WebSocket) -> None:
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        pass


@ws_router.websocket("/tenants/{tenant_id}/branches/{branch_id}/orders")
async def ws_branch_orders(
    websocket: WebSocket,
    tenant_id: UUID,
    branch_id: UUID,
    db: DbSession,
) -> None:
    user = await _authenticate_ws_user(websocket, db)
    if user is None:
        await _reject_ws(websocket, code=4401, reason="Authentication required")
        return

    tenant = await db.get(Tenant, tenant_id)
    if tenant is None or tenant.status != TenantStatus.ACTIVE:
        await _reject_ws(websocket, code=4403, reason="Tenant unavailable")
        return

    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if branch is None:
        await _reject_ws(websocket, code=4403, reason="Branch not found in tenant")
        return

    memberships = list(
        (
            await db.execute(
                select(RestaurantMembership).where(
                    RestaurantMembership.user_id == user.id,
                    RestaurantMembership.tenant_id == tenant_id,
                    RestaurantMembership.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    applicable = [m for m in memberships if m.branch_id is None or m.branch_id == branch_id]
    if not applicable:
        await _reject_ws(websocket, code=4403, reason="Unauthorized for this branch")
        return

    roles = frozenset(m.role for m in applicable)
    client = BranchSocketClient(websocket=websocket, user_id=user.id, roles=roles)
    await websocket.accept()
    await realtime_broker.connect_branch(tenant_id=tenant_id, branch_id=branch_id, client=client)
    try:
        await websocket.send_json(
            {
                "event": "connection.ready",
                "channel": "branch",
                "tenant_id": str(tenant_id),
                "branch_id": str(branch_id),
                "roles": sorted(r.value for r in roles),
            }
        )
        await _listen_loop(websocket)
    finally:
        await realtime_broker.disconnect_branch(
            tenant_id=tenant_id, branch_id=branch_id, client=client
        )


@ws_router.websocket("/orders/{order_id}")
async def ws_customer_order(
    websocket: WebSocket,
    order_id: UUID,
    db: DbSession,
) -> None:
    user = await _authenticate_ws_user(websocket, db)
    if user is None:
        await _reject_ws(websocket, code=4401, reason="Authentication required")
        return

    order = (
        await db.execute(
            select(Order).where(Order.id == order_id, Order.customer_user_id == user.id)
        )
    ).scalar_one_or_none()
    if order is None:
        await _reject_ws(websocket, code=4403, reason="Order not found or unauthorized")
        return

    await websocket.accept()
    await realtime_broker.connect_customer_order(
        customer_user_id=user.id, order_id=order_id, websocket=websocket
    )
    try:
        await websocket.send_json(
            {
                "event": "connection.ready",
                "channel": "customer_order",
                "order_id": str(order_id),
                "status": order.status.value,
                "version": order.version,
            }
        )
        await _listen_loop(websocket)
    finally:
        await realtime_broker.disconnect_customer_order(
            customer_user_id=user.id, order_id=order_id, websocket=websocket
        )


@ws_router.websocket("/orders")
async def ws_customer_orders(
    websocket: WebSocket,
    db: DbSession,
) -> None:
    user = await _authenticate_ws_user(websocket, db)
    if user is None:
        await _reject_ws(websocket, code=4401, reason="Authentication required")
        return

    await websocket.accept()
    await realtime_broker.connect_customer(customer_user_id=user.id, websocket=websocket)
    try:
        await websocket.send_json({"event": "connection.ready", "channel": "customer"})
        await _listen_loop(websocket)
    finally:
        await realtime_broker.disconnect_customer(customer_user_id=user.id, websocket=websocket)
