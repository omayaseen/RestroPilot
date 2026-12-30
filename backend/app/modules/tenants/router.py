from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import (
    DbSession,
    TenantContext,
    require_branch_access,
    require_tenant_access,
)
from app.modules.identity.models import RestaurantRole
from app.modules.tenants.schemas import (
    BranchCreateRequest,
    BranchResponse,
    BranchUpdateRequest,
    BranchWorkspaceResponse,
    BrandCreateRequest,
    BrandResponse,
    BrandUpdateRequest,
    PublicBrandDetailResponse,
    PublicBrandSummary,
    TenantOverviewResponse,
)
from app.modules.tenants.service import (
    build_branch_workspace_response,
    create_branch,
    create_brand,
    get_branch,
    get_brand,
    get_public_brand_detail,
    get_tenant_overview,
    list_branches,
    list_brands,
    list_public_brands,
    set_branch_active,
    update_branch,
    update_brand,
)

router = APIRouter(prefix="/tenants/{tenant_id}", tags=["Tenants"])
public_router = APIRouter(prefix="/public", tags=["Public Catalog"])

AnyTenantMember = Annotated[TenantContext, Depends(require_tenant_access())]
OwnerOnly = Annotated[TenantContext, Depends(require_tenant_access({RestaurantRole.OWNER}))]
OwnerOrManager = Annotated[
    TenantContext,
    Depends(require_tenant_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]

AnyBranchMember = Annotated[TenantContext, Depends(require_branch_access())]
BranchOwnerOrManager = Annotated[
    TenantContext,
    Depends(require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]
KitchenAccess = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.KITCHEN_STAFF}
        )
    ),
]
ServiceAccess = Annotated[
    TenantContext,
    Depends(
        require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER})
    ),
]
BillingAccess = Annotated[
    TenantContext,
    Depends(
        require_branch_access(
            {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}
        )
    ),
]


@router.get("", response_model=TenantOverviewResponse)
async def tenant_overview(ctx: AnyTenantMember, db: DbSession) -> TenantOverviewResponse:
    """Get tenant summary scoped strictly to the caller's authenticated membership."""
    return await get_tenant_overview(db, ctx)


@router.get("/brands", response_model=list[BrandResponse])
async def tenant_list_brands(ctx: AnyTenantMember, db: DbSession) -> list[BrandResponse]:
    """List brands belonging to the authorized tenant."""
    return await list_brands(db, ctx)


@router.get("/brands/{brand_id}", response_model=BrandResponse)
async def tenant_get_brand(
    brand_id: UUID,
    ctx: AnyTenantMember,
    db: DbSession,
) -> BrandResponse:
    """Get details for a brand belonging to the authorized tenant."""
    return await get_brand(db, ctx, brand_id)


@router.post("/brands", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
async def tenant_create_brand(
    payload: BrandCreateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> BrandResponse:
    """Create a brand inside the authorized tenant (owner only)."""
    return await create_brand(db, ctx, payload)


@router.patch("/brands/{brand_id}", response_model=BrandResponse)
async def tenant_update_brand(
    brand_id: UUID,
    payload: BrandUpdateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> BrandResponse:
    """Update a brand profile inside the authorized tenant (owner only)."""
    return await update_brand(db, ctx, brand_id, payload)


@router.get("/branches", response_model=list[BranchResponse])
async def tenant_list_branches(
    ctx: AnyTenantMember,
    db: DbSession,
    brand_id: Annotated[UUID | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = True,
) -> list[BranchResponse]:
    """List branches accessible to the caller within the authorized tenant."""
    return await list_branches(db, ctx, brand_id=brand_id, include_inactive=include_inactive)


@router.get("/branches/{branch_id}", response_model=BranchResponse)
async def tenant_get_branch(ctx: AnyBranchMember, db: DbSession) -> BranchResponse:
    """Get branch details for an authorized branch member."""
    return await get_branch(db, ctx)


@router.post("/branches", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
async def tenant_create_branch(
    payload: BranchCreateRequest,
    ctx: OwnerOrManager,
    db: DbSession,
) -> BranchResponse:
    """Create a branch under a brand owned by the authorized tenant."""
    return await create_branch(db, ctx, payload)


@router.patch("/branches/{branch_id}", response_model=BranchResponse)
async def tenant_update_branch(
    payload: BranchUpdateRequest,
    ctx: BranchOwnerOrManager,
    db: DbSession,
) -> BranchResponse:
    """Update branch details, hours, ordering availability, or configuration."""
    return await update_branch(db, ctx, payload)


@router.post("/branches/{branch_id}/deactivate", response_model=BranchResponse)
async def tenant_deactivate_branch(ctx: BranchOwnerOrManager, db: DbSession) -> BranchResponse:
    """Deactivate a branch and disable ordering (owner or tenant-wide manager)."""
    return await set_branch_active(db, ctx, is_active=False)


@router.post("/branches/{branch_id}/activate", response_model=BranchResponse)
async def tenant_activate_branch(ctx: BranchOwnerOrManager, db: DbSession) -> BranchResponse:
    """Reactivate a previously deactivated branch (owner or tenant-wide manager)."""
    return await set_branch_active(db, ctx, is_active=True)


@router.get("/branches/{branch_id}/overview", response_model=BranchWorkspaceResponse)
async def branch_overview(ctx: AnyBranchMember) -> BranchWorkspaceResponse:
    """Branch overview accessible to any authorized member of that branch."""
    return build_branch_workspace_response(
        ctx,
        section="overview",
        message="Branch access verified for your active membership.",
    )


@router.get("/branches/{branch_id}/kitchen", response_model=BranchWorkspaceResponse)
async def branch_kitchen(ctx: KitchenAccess) -> BranchWorkspaceResponse:
    """Kitchen operations station (owner, manager, kitchen_staff)."""
    return build_branch_workspace_response(
        ctx,
        section="kitchen",
        message="Kitchen station access granted. Live KDS workflows arrive in Phase 5.",
    )


@router.get("/branches/{branch_id}/service", response_model=BranchWorkspaceResponse)
async def branch_service(ctx: ServiceAccess) -> BranchWorkspaceResponse:
    """Dine-in waiter/floor service workspace (owner, manager, waiter)."""
    return build_branch_workspace_response(
        ctx,
        section="service",
        message="Floor service access granted. Table ordering workflows arrive in Phase 4.",
    )


@router.get("/branches/{branch_id}/billing", response_model=BranchWorkspaceResponse)
async def branch_billing(ctx: BillingAccess) -> BranchWorkspaceResponse:
    """Cashier billing workspace (owner, manager, cashier)."""
    return build_branch_workspace_response(
        ctx,
        section="billing",
        message="Billing desk access granted. Order settlement workflows arrive in Phase 4.",
    )


@public_router.get("/brands", response_model=list[PublicBrandSummary])
async def get_public_brands(
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    cuisine: Annotated[str | None, Query(max_length=60)] = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
    available_only: Annotated[bool, Query()] = False,
    order_type: Annotated[str | None, Query(max_length=20)] = None,
) -> list[PublicBrandSummary]:
    """Public list of active, visible restaurant brands with search and filters."""
    return await list_public_brands(
        db,
        q=q,
        cuisine=cuisine,
        city=city,
        available_only=available_only,
        order_type=order_type,
    )


@public_router.get("/brands/{brand_slug}", response_model=PublicBrandDetailResponse)
async def get_public_brand(brand_slug: str, db: DbSession) -> PublicBrandDetailResponse:
    """Public profile and active branches for a restaurant brand."""
    return await get_public_brand_detail(db, brand_slug)
