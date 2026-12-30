import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import WebSocket

from app.modules.identity.models import RestaurantRole

logger = logging.getLogger(__name__)


@dataclass(frozen=True, eq=False)
class BranchSocketClient:
    websocket: WebSocket
    user_id: UUID
    roles: frozenset[RestaurantRole]


class RealtimeBroker:
    """In-process tenant/branch-scoped WebSocket broker (DB remains the source of truth)."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._branch_clients: dict[tuple[UUID, UUID], set[BranchSocketClient]] = {}
        self._customer_order_clients: dict[tuple[UUID, UUID], set[WebSocket]] = {}
        self._customer_clients: dict[UUID, set[WebSocket]] = {}

    async def connect_branch(
        self,
        *,
        tenant_id: UUID,
        branch_id: UUID,
        client: BranchSocketClient,
    ) -> None:
        key = (tenant_id, branch_id)
        async with self._lock:
            self._branch_clients.setdefault(key, set()).add(client)

    async def disconnect_branch(
        self,
        *,
        tenant_id: UUID,
        branch_id: UUID,
        client: BranchSocketClient,
    ) -> None:
        key = (tenant_id, branch_id)
        async with self._lock:
            clients = self._branch_clients.get(key)
            if clients:
                clients.discard(client)
                if not clients:
                    self._branch_clients.pop(key, None)

    async def connect_customer_order(
        self,
        *,
        customer_user_id: UUID,
        order_id: UUID,
        websocket: WebSocket,
    ) -> None:
        key = (customer_user_id, order_id)
        async with self._lock:
            self._customer_order_clients.setdefault(key, set()).add(websocket)

    async def disconnect_customer_order(
        self,
        *,
        customer_user_id: UUID,
        order_id: UUID,
        websocket: WebSocket,
    ) -> None:
        key = (customer_user_id, order_id)
        async with self._lock:
            sockets = self._customer_order_clients.get(key)
            if sockets:
                sockets.discard(websocket)
                if not sockets:
                    self._customer_order_clients.pop(key, None)

    async def connect_customer(
        self,
        *,
        customer_user_id: UUID,
        websocket: WebSocket,
    ) -> None:
        async with self._lock:
            self._customer_clients.setdefault(customer_user_id, set()).add(websocket)

    async def disconnect_customer(
        self,
        *,
        customer_user_id: UUID,
        websocket: WebSocket,
    ) -> None:
        async with self._lock:
            sockets = self._customer_clients.get(customer_user_id)
            if sockets:
                sockets.discard(websocket)
                if not sockets:
                    self._customer_clients.pop(customer_user_id, None)

    async def broadcast_order_event(self, event: str, order: Any) -> None:
        """Broadcast a committed order event to authorized branch staff & owning customer."""
        tenant_id: UUID = order.tenant_id
        branch_id: UUID = order.branch_id
        order_id: UUID = order.id
        customer_user_id: UUID | None = order.customer_user_id
        order_type_val: str = (
            order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type)
        )
        status_val: str = (
            order.status.value if hasattr(order.status, "value") else str(order.status)
        )
        pay_val: str = (
            order.payment_status.value
            if hasattr(order.payment_status, "value")
            else str(order.payment_status)
        )

        payload = {
            "event": event,
            "timestamp": datetime.now(UTC).isoformat(),
            "order_id": str(order_id),
            "order_number": order.order_number,
            "tenant_id": str(tenant_id),
            "branch_id": str(branch_id),
            "order_type": order_type_val,
            "status": status_val,
            "payment_status": pay_val,
            "version": order.version,
            "order": order.model_dump(mode="json"),
        }

        async with self._lock:
            branch_targets = list(self._branch_clients.get((tenant_id, branch_id), set()))
            cust_order_targets = (
                list(self._customer_order_clients.get((customer_user_id, order_id), set()))
                if customer_user_id is not None
                else []
            )
            cust_targets = (
                list(self._customer_clients.get(customer_user_id, set()))
                if customer_user_id is not None
                else []
            )

        dead_branch: list[BranchSocketClient] = []
        for client in branch_targets:
            # Waiter-only sockets only receive dine-in order updates.
            if client.roles == frozenset({RestaurantRole.WAITER}) and order_type_val != "dine_in":
                continue
            try:
                await client.websocket.send_json(payload)
            except Exception:
                logger.debug("Removing disconnected branch socket for user %s", client.user_id)
                dead_branch.append(client)

        dead_cust_order: list[WebSocket] = []
        for ws in cust_order_targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead_cust_order.append(ws)

        dead_cust: list[WebSocket] = []
        for ws in cust_targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead_cust.append(ws)

        if dead_branch or dead_cust_order or dead_cust:
            async with self._lock:
                if dead_branch:
                    bset = self._branch_clients.get((tenant_id, branch_id))
                    if bset:
                        for c in dead_branch:
                            bset.discard(c)
                        if not bset:
                            self._branch_clients.pop((tenant_id, branch_id), None)
                if dead_cust_order and customer_user_id is not None:
                    oset = self._customer_order_clients.get((customer_user_id, order_id))
                    if oset:
                        for ws in dead_cust_order:
                            oset.discard(ws)
                        if not oset:
                            self._customer_order_clients.pop((customer_user_id, order_id), None)
                if dead_cust and customer_user_id is not None:
                    cset = self._customer_clients.get(customer_user_id)
                    if cset:
                        for ws in dead_cust:
                            cset.discard(ws)
                        if not cset:
                            self._customer_clients.pop(customer_user_id, None)

    async def broadcast_branch_event(
        self,
        *,
        tenant_id: UUID,
        branch_id: UUID,
        event: str,
        data: dict[str, Any],
    ) -> None:
        """Broadcast a branch-scoped operational event to all connected staff sockets."""
        payload = {
            "event": event,
            "timestamp": datetime.now(UTC).isoformat(),
            "tenant_id": str(tenant_id),
            "branch_id": str(branch_id),
            **data,
        }

        async with self._lock:
            branch_targets = list(self._branch_clients.get((tenant_id, branch_id), set()))

        dead_branch: list[BranchSocketClient] = []
        for client in branch_targets:
            try:
                await client.websocket.send_json(payload)
            except Exception:
                logger.debug("Removing disconnected branch socket for user %s", client.user_id)
                dead_branch.append(client)

        if dead_branch:
            async with self._lock:
                bset = self._branch_clients.get((tenant_id, branch_id))
                if bset:
                    for c in dead_branch:
                        bset.discard(c)
                    if not bset:
                        self._branch_clients.pop((tenant_id, branch_id), None)


realtime_broker = RealtimeBroker()
