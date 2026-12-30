from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, TenantContext, require_branch_access
from app.modules.identity.models import RestaurantRole
from app.modules.inventory import service
from app.modules.inventory.models import InventoryAdjustmentReason
from app.modules.inventory.schemas import (
    InventoryAdjustRequest,
    InventoryItemResponse,
    InventoryListResponse,
    InventoryUpsertRequest,
    PaginatedInventoryAdjustmentsResponse,
)

inventory_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/inventory",
    tags=["Inventory"],
)

InventoryViewRoles = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {
                RestaurantRole.OWNER,
                RestaurantRole.MANAGER,
                RestaurantRole.KITCHEN_STAFF,
                RestaurantRole.WAITER,
            }
        )
    ),
]
InventoryManageRoles = Annotated[
    TenantContext,
    Depends(require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]


# NOTE: register static /adjustments BEFORE /{menu_item_id}
@inventory_router.get("/adjustments", response_model=PaginatedInventoryAdjustmentsResponse)
async def api_list_inventory_adjustments(
    ctx: InventoryViewRoles,
    db: DbSession,
    menu_item_id: Annotated[UUID | None, Query()] = None,
    reason: Annotated[InventoryAdjustmentReason | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 30,
) -> PaginatedInventoryAdjustmentsResponse:
    return await service.list_inventory_adjustments(
        db, ctx=ctx, menu_item_id=menu_item_id, reason=reason, page=page, page_size=page_size
    )


@inventory_router.get("", response_model=InventoryListResponse)
async def api_list_branch_inventory(
    ctx: InventoryViewRoles,
    db: DbSession,
) -> InventoryListResponse:
    return await service.list_branch_inventory(db, ctx=ctx)


@inventory_router.put("/{menu_item_id}", response_model=InventoryItemResponse)
async def api_upsert_branch_inventory(
    menu_item_id: UUID,
    payload: InventoryUpsertRequest,
    ctx: InventoryManageRoles,
    db: DbSession,
) -> InventoryItemResponse:
    return await service.upsert_branch_inventory(
        db, ctx=ctx, menu_item_id=menu_item_id, payload=payload
    )


@inventory_router.post("/{menu_item_id}/adjust", response_model=InventoryItemResponse)
async def api_adjust_branch_inventory(
    menu_item_id: UUID,
    payload: InventoryAdjustRequest,
    ctx: InventoryManageRoles,
    db: DbSession,
) -> InventoryItemResponse:
    return await service.adjust_branch_inventory(
        db, ctx=ctx, menu_item_id=menu_item_id, payload=payload
    )
