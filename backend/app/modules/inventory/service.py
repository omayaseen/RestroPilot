import math
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.realtime import realtime_broker
from app.modules.inventory.models import (
    BranchMenuItemInventory,
    InventoryAdjustment,
    InventoryAdjustmentReason,
)
from app.modules.inventory.schemas import (
    InventoryAdjustmentResponse,
    InventoryAdjustRequest,
    InventoryItemResponse,
    InventoryListResponse,
    InventoryUpsertRequest,
    PaginatedInventoryAdjustmentsResponse,
)
from app.modules.menus.models import BranchMenuItemOverride, MenuCategory, MenuItem
from app.modules.tenants.models import Branch


def _stock_status(
    inv: BranchMenuItemInventory | None,
) -> Literal["untracked", "in_stock", "low_stock", "out_of_stock"]:
    if inv is None or not inv.is_tracked:
        return "untracked"
    if inv.quantity_on_hand <= 0:
        return "out_of_stock"
    if inv.quantity_on_hand <= inv.low_stock_threshold:
        return "low_stock"
    return "in_stock"


async def _set_item_override_availability(
    db: AsyncSession,
    *,
    branch: Branch,
    menu_item_id: UUID,
    available: bool,
    actor_user_id: UUID | None,
) -> None:
    override = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.branch_id == branch.id,
                BranchMenuItemOverride.menu_item_id == menu_item_id,
            )
        )
    ).scalar_one_or_none()
    if override is None:
        db.add(
            BranchMenuItemOverride(
                tenant_id=branch.tenant_id,
                brand_id=branch.brand_id,
                branch_id=branch.id,
                menu_item_id=menu_item_id,
                is_available_override=available,
                updated_by_user_id=actor_user_id,
            )
        )
    else:
        override.is_available_override = available
        override.updated_by_user_id = actor_user_id


def _event_payload(inv: BranchMenuItemInventory, *, item_name: str) -> dict[str, Any]:
    return {
        "inventory_id": str(inv.id),
        "menu_item_id": str(inv.menu_item_id),
        "item_name": item_name,
        "quantity_on_hand": inv.quantity_on_hand,
        "low_stock_threshold": inv.low_stock_threshold,
        "stock_status": _stock_status(inv),
    }


async def broadcast_inventory_events(
    *,
    tenant_id: UUID,
    branch_id: UUID,
    events: list[dict[str, Any]],
) -> None:
    for evt in events:
        await realtime_broker.broadcast_branch_event(
            tenant_id=tenant_id,
            branch_id=branch_id,
            event="inventory.updated",
            data=evt,
        )
        if evt.get("stock_status") in ("low_stock", "out_of_stock"):
            await realtime_broker.broadcast_branch_event(
                tenant_id=tenant_id,
                branch_id=branch_id,
                event="inventory.low_stock",
                data=evt,
            )


# ---------------------------------------------------------------------------
# Order Lifecycle Integration Hooks (run inside caller's DB transaction!)
# ---------------------------------------------------------------------------


async def check_cart_inventory(
    db: AsyncSession,
    *,
    branch: Branch,
    item_quantities: dict[UUID, tuple[str, int]],
) -> list[tuple[UUID, str]]:
    """Return list of (menu_item_id, message) for items exceeding tracked branch stock."""
    if not item_quantities:
        return []
    rows = (
        (
            await db.execute(
                select(BranchMenuItemInventory).where(
                    BranchMenuItemInventory.tenant_id == branch.tenant_id,
                    BranchMenuItemInventory.branch_id == branch.id,
                    BranchMenuItemInventory.menu_item_id.in_(list(item_quantities.keys())),
                    BranchMenuItemInventory.is_tracked.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    issues: list[tuple[UUID, str]] = []
    for inv in rows:
        name, req_qty = item_quantities[inv.menu_item_id]
        if inv.quantity_on_hand < req_qty:
            if inv.quantity_on_hand == 0:
                issues.append((inv.menu_item_id, f"'{name}' is currently out of stock."))
            else:
                issues.append(
                    (
                        inv.menu_item_id,
                        f"Only {inv.quantity_on_hand} {inv.unit} of '{name}' left "
                        f"(requested {req_qty}).",
                    )
                )
    return issues


async def deduct_inventory_for_order(
    db: AsyncSession,
    *,
    branch: Branch,
    order_id: UUID,
    item_quantities: dict[UUID, tuple[str, int]],
    actor_user_id: UUID | None,
    actor_name: str | None,
) -> list[dict[str, Any]]:
    """Atomically lock & deduct tracked inventory in sorted menu_item_id order."""
    if not item_quantities:
        return []

    sorted_ids = sorted(item_quantities.keys(), key=str)
    rows = list(
        (
            await db.execute(
                select(BranchMenuItemInventory)
                .where(
                    BranchMenuItemInventory.tenant_id == branch.tenant_id,
                    BranchMenuItemInventory.branch_id == branch.id,
                    BranchMenuItemInventory.menu_item_id.in_(sorted_ids),
                    BranchMenuItemInventory.is_tracked.is_(True),
                )
                .order_by(BranchMenuItemInventory.menu_item_id.asc())
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return []

    events: list[dict[str, Any]] = []
    for inv in rows:
        item_name, req_qty = item_quantities[inv.menu_item_id]
        if inv.quantity_on_hand < req_qty:
            raise ConflictError(
                f"Insufficient stock for '{item_name}' "
                f"({inv.quantity_on_hand} {inv.unit} available, {req_qty} requested).",
                code="insufficient_stock",
            )
        before = inv.quantity_on_hand
        after = before - req_qty
        inv.quantity_on_hand = after
        inv.updated_by_user_id = actor_user_id

        db.add(
            InventoryAdjustment(
                tenant_id=branch.tenant_id,
                branch_id=branch.id,
                inventory_id=inv.id,
                menu_item_id=inv.menu_item_id,
                order_id=order_id,
                reason=InventoryAdjustmentReason.ORDER_DEDUCTION,
                quantity_delta=-req_qty,
                quantity_before=before,
                quantity_after=after,
                note="Reserved on order placement",
                performed_by_user_id=actor_user_id,
                performed_by_name_snapshot=actor_name,
            )
        )

        if after == 0 and inv.auto_disable_on_zero:
            inv.auto_disabled_by_stock = True
            await _set_item_override_availability(
                db,
                branch=branch,
                menu_item_id=inv.menu_item_id,
                available=False,
                actor_user_id=actor_user_id,
            )

        events.append(_event_payload(inv, item_name=item_name))

    return events


async def restore_inventory_for_order(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    branch_id: UUID,
    order_id: UUID,
    actor_user_id: UUID | None,
    actor_name: str | None,
    note: str = "Restored on order cancellation",
) -> list[dict[str, Any]]:
    """Idempotently restore previously deducted stock for a cancelled/rejected/expired order."""
    already_restored = (
        await db.execute(
            select(InventoryAdjustment.id)
            .where(
                InventoryAdjustment.order_id == order_id,
                InventoryAdjustment.reason == InventoryAdjustmentReason.ORDER_RESTORE,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if already_restored is not None:
        return []

    deductions = list(
        (
            await db.execute(
                select(InventoryAdjustment)
                .where(
                    InventoryAdjustment.order_id == order_id,
                    InventoryAdjustment.tenant_id == tenant_id,
                    InventoryAdjustment.branch_id == branch_id,
                    InventoryAdjustment.reason == InventoryAdjustmentReason.ORDER_DEDUCTION,
                )
                .order_by(InventoryAdjustment.inventory_id.asc())
            )
        )
        .scalars()
        .all()
    )
    if not deductions:
        return []

    branch = await db.get(Branch, branch_id)
    inv_ids = sorted({d.inventory_id for d in deductions}, key=str)
    inv_rows = {
        r.id: r
        for r in (
            await db.execute(
                select(BranchMenuItemInventory)
                .where(BranchMenuItemInventory.id.in_(inv_ids))
                .order_by(BranchMenuItemInventory.id.asc())
                .with_for_update()
            )
        )
        .scalars()
        .all()
    }
    item_ids = {d.menu_item_id for d in deductions}
    item_names = {
        r[0]: r[1]
        for r in (
            await db.execute(select(MenuItem.id, MenuItem.name).where(MenuItem.id.in_(item_ids)))
        ).all()
    }

    events: list[dict[str, Any]] = []
    for d in deductions:
        inv = inv_rows.get(d.inventory_id)
        if inv is None:
            continue
        restore_qty = abs(d.quantity_delta)
        before = inv.quantity_on_hand
        after = before + restore_qty
        inv.quantity_on_hand = after
        inv.updated_by_user_id = actor_user_id

        db.add(
            InventoryAdjustment(
                tenant_id=tenant_id,
                branch_id=branch_id,
                inventory_id=inv.id,
                menu_item_id=inv.menu_item_id,
                order_id=order_id,
                reason=InventoryAdjustmentReason.ORDER_RESTORE,
                quantity_delta=restore_qty,
                quantity_before=before,
                quantity_after=after,
                note=note,
                performed_by_user_id=actor_user_id,
                performed_by_name_snapshot=actor_name,
            )
        )

        if inv.auto_disabled_by_stock and after > 0 and branch is not None:
            inv.auto_disabled_by_stock = False
            await _set_item_override_availability(
                db,
                branch=branch,
                menu_item_id=inv.menu_item_id,
                available=True,
                actor_user_id=actor_user_id,
            )

        events.append(_event_payload(inv, item_name=item_names.get(inv.menu_item_id, "Item")))

    return events


# ---------------------------------------------------------------------------
# Staff Inventory Management APIs
# ---------------------------------------------------------------------------


async def list_branch_inventory(db: AsyncSession, *, ctx: TenantContext) -> InventoryListResponse:
    assert ctx.branch is not None
    branch = ctx.branch

    rows = (
        await db.execute(
            select(MenuItem, MenuCategory.name)
            .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
            .where(
                MenuItem.tenant_id == ctx.tenant_id,
                MenuItem.brand_id == branch.brand_id,
                MenuItem.archived_at.is_(None),
            )
            .order_by(MenuCategory.sort_order.asc(), MenuItem.sort_order.asc(), MenuItem.name.asc())
        )
    ).all()

    inv_map = {
        r.menu_item_id: r
        for r in (
            await db.execute(
                select(BranchMenuItemInventory).where(
                    BranchMenuItemInventory.tenant_id == ctx.tenant_id,
                    BranchMenuItemInventory.branch_id == branch.id,
                )
            )
        )
        .scalars()
        .all()
    }
    ov_map = {
        r.menu_item_id: r
        for r in (
            await db.execute(
                select(BranchMenuItemOverride).where(
                    BranchMenuItemOverride.tenant_id == ctx.tenant_id,
                    BranchMenuItemOverride.branch_id == branch.id,
                )
            )
        )
        .scalars()
        .all()
    }

    items: list[InventoryItemResponse] = []
    tracked_count = 0
    low_count = 0
    out_count = 0
    for item, cat_name in rows:
        inv = inv_map.get(item.id)
        ov = ov_map.get(item.id)
        effective_avail = (
            ov.is_available_override
            if ov is not None and ov.is_available_override is not None
            else item.is_available
        )
        status = _stock_status(inv)
        if status != "untracked":
            tracked_count += 1
        if status == "low_stock":
            low_count += 1
        elif status == "out_of_stock":
            out_count += 1

        items.append(
            InventoryItemResponse(
                menu_item_id=item.id,
                item_name=item.name,
                category_name=cat_name,
                base_is_available=item.is_available,
                effective_is_available=effective_avail,
                inventory_id=inv.id if inv else None,
                is_tracked=inv.is_tracked if inv else False,
                quantity_on_hand=inv.quantity_on_hand if inv else None,
                low_stock_threshold=inv.low_stock_threshold if inv else None,
                unit=inv.unit if inv else "portions",
                auto_disable_on_zero=inv.auto_disable_on_zero if inv else True,
                auto_disabled_by_stock=inv.auto_disabled_by_stock if inv else False,
                stock_status=status,
                updated_at=inv.updated_at if inv else None,
            )
        )

    return InventoryListResponse(
        branch_id=branch.id,
        tracked_count=tracked_count,
        low_stock_count=low_count,
        out_of_stock_count=out_count,
        items=items,
    )


async def upsert_branch_inventory(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    menu_item_id: UUID,
    payload: InventoryUpsertRequest,
) -> InventoryItemResponse:
    assert ctx.branch is not None
    branch = ctx.branch

    item_row = (
        await db.execute(
            select(MenuItem, MenuCategory.name)
            .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
            .where(
                MenuItem.id == menu_item_id,
                MenuItem.tenant_id == ctx.tenant_id,
                MenuItem.brand_id == branch.brand_id,
                MenuItem.archived_at.is_(None),
            )
        )
    ).one_or_none()
    if item_row is None:
        raise NotFoundError("Menu item not found for this branch's brand", code="item_not_found")
    menu_item, cat_name = item_row

    inv = (
        await db.execute(
            select(BranchMenuItemInventory)
            .where(
                BranchMenuItemInventory.branch_id == branch.id,
                BranchMenuItemInventory.menu_item_id == menu_item.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if inv is None:
        inv = BranchMenuItemInventory(
            tenant_id=ctx.tenant_id,
            brand_id=branch.brand_id,
            branch_id=branch.id,
            menu_item_id=menu_item.id,
            is_tracked=payload.is_tracked,
            quantity_on_hand=payload.quantity_on_hand,
            low_stock_threshold=payload.low_stock_threshold,
            unit=payload.unit,
            auto_disable_on_zero=payload.auto_disable_on_zero,
            auto_disabled_by_stock=False,
            updated_by_user_id=ctx.user.id,
        )
        db.add(inv)
        await db.flush()
        db.add(
            InventoryAdjustment(
                tenant_id=ctx.tenant_id,
                branch_id=branch.id,
                inventory_id=inv.id,
                menu_item_id=menu_item.id,
                reason=InventoryAdjustmentReason.INITIAL_SETUP,
                quantity_delta=payload.quantity_on_hand,
                quantity_before=0,
                quantity_after=payload.quantity_on_hand,
                note=payload.note or "Initial inventory setup",
                performed_by_user_id=ctx.user.id,
                performed_by_name_snapshot=ctx.user.full_name,
            )
        )
    else:
        before = inv.quantity_on_hand
        inv.is_tracked = payload.is_tracked
        inv.quantity_on_hand = payload.quantity_on_hand
        inv.low_stock_threshold = payload.low_stock_threshold
        inv.unit = payload.unit
        inv.auto_disable_on_zero = payload.auto_disable_on_zero
        inv.updated_by_user_id = ctx.user.id
        if before != payload.quantity_on_hand:
            db.add(
                InventoryAdjustment(
                    tenant_id=ctx.tenant_id,
                    branch_id=branch.id,
                    inventory_id=inv.id,
                    menu_item_id=menu_item.id,
                    reason=InventoryAdjustmentReason.MANUAL_SET,
                    quantity_delta=payload.quantity_on_hand - before,
                    quantity_before=before,
                    quantity_after=payload.quantity_on_hand,
                    note=payload.note or "Inventory configuration updated",
                    performed_by_user_id=ctx.user.id,
                    performed_by_name_snapshot=ctx.user.full_name,
                )
            )

    effective_avail = menu_item.is_available
    if inv.is_tracked and inv.quantity_on_hand == 0 and inv.auto_disable_on_zero:
        inv.auto_disabled_by_stock = True
        await _set_item_override_availability(
            db,
            branch=branch,
            menu_item_id=menu_item.id,
            available=False,
            actor_user_id=ctx.user.id,
        )
        effective_avail = False
    elif inv.quantity_on_hand > 0 and payload.restore_availability and inv.auto_disabled_by_stock:
        inv.auto_disabled_by_stock = False
        await _set_item_override_availability(
            db,
            branch=branch,
            menu_item_id=menu_item.id,
            available=True,
            actor_user_id=ctx.user.id,
        )
        effective_avail = True

    await db.commit()
    await db.refresh(inv)
    await broadcast_inventory_events(
        tenant_id=ctx.tenant_id,
        branch_id=branch.id,
        events=[_event_payload(inv, item_name=menu_item.name)],
    )

    return InventoryItemResponse(
        menu_item_id=menu_item.id,
        item_name=menu_item.name,
        category_name=cat_name,
        base_is_available=menu_item.is_available,
        effective_is_available=effective_avail,
        inventory_id=inv.id,
        is_tracked=inv.is_tracked,
        quantity_on_hand=inv.quantity_on_hand,
        low_stock_threshold=inv.low_stock_threshold,
        unit=inv.unit,
        auto_disable_on_zero=inv.auto_disable_on_zero,
        auto_disabled_by_stock=inv.auto_disabled_by_stock,
        stock_status=_stock_status(inv),
        updated_at=inv.updated_at,
    )


async def adjust_branch_inventory(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    menu_item_id: UUID,
    payload: InventoryAdjustRequest,
) -> InventoryItemResponse:
    assert ctx.branch is not None
    branch = ctx.branch

    inv = (
        await db.execute(
            select(BranchMenuItemInventory)
            .where(
                BranchMenuItemInventory.tenant_id == ctx.tenant_id,
                BranchMenuItemInventory.branch_id == branch.id,
                BranchMenuItemInventory.menu_item_id == menu_item_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError(
            "Inventory tracking is not configured for this menu item at this branch",
            code="inventory_not_found",
        )

    item_row = (
        await db.execute(
            select(MenuItem, MenuCategory.name)
            .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
            .where(MenuItem.id == menu_item_id)
        )
    ).one()
    menu_item, cat_name = item_row

    before = inv.quantity_on_hand
    if payload.reason == "manual_set":
        if payload.new_quantity is None:
            raise BadRequestError(
                "new_quantity is required for manual_set adjustments",
                code="invalid_adjustment",
            )
        after = payload.new_quantity
        delta = after - before
    else:
        if payload.delta is None:
            raise BadRequestError(
                "delta is required for restock/deduction/spoilage adjustments",
                code="invalid_adjustment",
            )
        raw_delta = abs(payload.delta)
        delta = raw_delta if payload.reason == "manual_restock" else -raw_delta
        after = before + delta

    if after < 0:
        raise BadRequestError(
            f"Adjustment would result in negative stock ({after})",
            code="negative_stock",
        )

    inv.quantity_on_hand = after
    inv.updated_by_user_id = ctx.user.id
    db.add(
        InventoryAdjustment(
            tenant_id=ctx.tenant_id,
            branch_id=branch.id,
            inventory_id=inv.id,
            menu_item_id=menu_item.id,
            reason=InventoryAdjustmentReason(payload.reason),
            quantity_delta=delta,
            quantity_before=before,
            quantity_after=after,
            note=payload.note.strip() if payload.note else None,
            performed_by_user_id=ctx.user.id,
            performed_by_name_snapshot=ctx.user.full_name,
        )
    )

    ov = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.branch_id == branch.id,
                BranchMenuItemOverride.menu_item_id == menu_item.id,
            )
        )
    ).scalar_one_or_none()
    effective_avail = (
        ov.is_available_override
        if ov is not None and ov.is_available_override is not None
        else menu_item.is_available
    )

    if after == 0 and inv.auto_disable_on_zero:
        inv.auto_disabled_by_stock = True
        await _set_item_override_availability(
            db,
            branch=branch,
            menu_item_id=menu_item.id,
            available=False,
            actor_user_id=ctx.user.id,
        )
        effective_avail = False
    elif after > 0 and payload.restore_availability and inv.auto_disabled_by_stock:
        inv.auto_disabled_by_stock = False
        await _set_item_override_availability(
            db,
            branch=branch,
            menu_item_id=menu_item.id,
            available=True,
            actor_user_id=ctx.user.id,
        )
        effective_avail = True

    await db.commit()
    await db.refresh(inv)
    await broadcast_inventory_events(
        tenant_id=ctx.tenant_id,
        branch_id=branch.id,
        events=[_event_payload(inv, item_name=menu_item.name)],
    )

    return InventoryItemResponse(
        menu_item_id=menu_item.id,
        item_name=menu_item.name,
        category_name=cat_name,
        base_is_available=menu_item.is_available,
        effective_is_available=effective_avail,
        inventory_id=inv.id,
        is_tracked=inv.is_tracked,
        quantity_on_hand=inv.quantity_on_hand,
        low_stock_threshold=inv.low_stock_threshold,
        unit=inv.unit,
        auto_disable_on_zero=inv.auto_disable_on_zero,
        auto_disabled_by_stock=inv.auto_disabled_by_stock,
        stock_status=_stock_status(inv),
        updated_at=inv.updated_at,
    )


async def list_inventory_adjustments(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    menu_item_id: UUID | None = None,
    reason: InventoryAdjustmentReason | None = None,
    page: int = 1,
    page_size: int = 30,
) -> PaginatedInventoryAdjustmentsResponse:
    assert ctx.branch_id is not None
    stmt = (
        select(InventoryAdjustment, MenuItem.name)
        .join(MenuItem, MenuItem.id == InventoryAdjustment.menu_item_id)
        .where(
            InventoryAdjustment.tenant_id == ctx.tenant_id,
            InventoryAdjustment.branch_id == ctx.branch_id,
        )
    )
    if menu_item_id is not None:
        stmt = stmt.where(InventoryAdjustment.menu_item_id == menu_item_id)
    if reason is not None:
        stmt = stmt.where(InventoryAdjustment.reason == reason)

    total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            stmt.order_by(InventoryAdjustment.created_at.desc()).offset(offset).limit(page_size)
        )
    ).all()

    return PaginatedInventoryAdjustmentsResponse(
        items=[
            InventoryAdjustmentResponse(
                id=adj.id,
                inventory_id=adj.inventory_id,
                branch_id=adj.branch_id,
                menu_item_id=adj.menu_item_id,
                item_name=item_name,
                order_id=adj.order_id,
                reason=adj.reason,
                quantity_delta=adj.quantity_delta,
                quantity_before=adj.quantity_before,
                quantity_after=adj.quantity_after,
                note=adj.note,
                performed_by_user_id=adj.performed_by_user_id,
                performed_by_name_snapshot=adj.performed_by_name_snapshot,
                created_at=adj.created_at,
            )
            for adj, item_name in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total > 0 else 1,
    )
