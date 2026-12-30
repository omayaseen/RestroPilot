"""Automated, multi-worker-safe expiry for stale unpaid online-payment orders."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.realtime import realtime_broker
from app.modules.inventory.service import broadcast_inventory_events, restore_inventory_for_order
from app.modules.orders.models import (
    Order,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.orders.service import _hydrate_order_detail

logger = logging.getLogger("restropilot.expiry")


async def expire_stale_unpaid_online_orders(
    db: AsyncSession,
    *,
    expiry_minutes: int | None = None,
    batch_size: int = 50,
) -> int:
    """Cancel stale unpaid `pending_online` orders using `FOR UPDATE SKIP LOCKED`.

    Multi-worker safe: concurrent scheduler instances never pick the same order row,
    and inventory restoration is strictly idempotent.
    """
    settings = get_settings()
    ttl = expiry_minutes if expiry_minutes is not None else settings.online_payment_expiry_minutes
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=ttl)

    stale_orders = list(
        (
            await db.execute(
                select(Order)
                .where(
                    Order.payment_method == PaymentMethod.PENDING_ONLINE,
                    Order.status == OrderStatus.PLACED,
                    Order.payment_status.in_((PaymentStatus.PENDING_PAYMENT, PaymentStatus.FAILED)),
                    Order.created_at <= cutoff,
                )
                .order_by(Order.created_at.asc())
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )

    if not stale_orders:
        return 0

    broadcast_queue: list[tuple[Order, list[dict]]] = []
    expired_count = 0
    for order in stale_orders:
        if order.payment_status == PaymentStatus.PAID:
            continue
        prev_status = order.status
        order.status = OrderStatus.CANCELLED
        order.status_updated_at = now
        order.version += 1
        db.add(
            OrderStatusHistory(
                tenant_id=order.tenant_id,
                order_id=order.id,
                from_status=prev_status,
                to_status=OrderStatus.CANCELLED,
                changed_by_user_id=None,
                changed_by_name_snapshot="System Scheduler",
                changed_by_role="system",
                note="Automatically expired: unpaid online order exceeded payment window",
                created_at=now,
            )
        )
        inv_events = await restore_inventory_for_order(
            db,
            tenant_id=order.tenant_id,
            branch_id=order.branch_id,
            order_id=order.id,
            actor_user_id=None,
            actor_name="System Scheduler",
            note="Restored on automatic unpaid online order expiry",
        )
        broadcast_queue.append((order, inv_events))
        expired_count += 1

    await db.commit()

    for order, inv_events in broadcast_queue:
        try:
            await db.refresh(order)
            detail = await _hydrate_order_detail(db, order)
            await realtime_broker.broadcast_order_event("order.cancelled", detail)
            if inv_events:
                await broadcast_inventory_events(
                    tenant_id=detail.tenant_id,
                    branch_id=detail.branch_id,
                    events=inv_events,
                )
        except Exception:
            logger.exception("Failed to broadcast expiry event for order %s", order.id)

    if expired_count:
        logger.info("Automatically expired %d unpaid online order(s).", expired_count)
    return expired_count


async def unpaid_order_expiry_loop(stop_event: asyncio.Event) -> None:
    """Periodic asyncio loop running inside FastAPI lifespan without requiring Redis."""
    settings = get_settings()
    interval = max(5, settings.unpaid_order_expiry_check_seconds)
    logger.info(
        "Unpaid online-order expiry scheduler started (interval=%ss, ttl=%sm).",
        interval,
        settings.online_payment_expiry_minutes,
    )
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
            break
        except TimeoutError:
            pass
        try:
            async with AsyncSessionLocal() as session:
                await expire_stale_unpaid_online_orders(session)
        except Exception:
            logger.exception("Unpaid online-order expiry sweep failed.")
    logger.info("Unpaid online-order expiry scheduler stopped cleanly.")
