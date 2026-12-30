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
from app.modules.menus.schemas import (
    BranchEffectiveMenuResponse,
    BranchItemOverrideResponse,
    BranchItemOverrideUpsertRequest,
    BranchOptionOverrideResponse,
    BranchOptionOverrideUpsertRequest,
    BrandMenuResponse,
    MenuCategoryCreateRequest,
    MenuCategoryReorderRequest,
    MenuCategoryResponse,
    MenuCategoryUpdateRequest,
    MenuItemCreateRequest,
    MenuItemReorderRequest,
    MenuItemResponse,
    MenuItemUpdateRequest,
    MenuOptionCreateRequest,
    MenuOptionGroupCreateRequest,
    MenuOptionGroupResponse,
    MenuOptionGroupUpdateRequest,
    MenuOptionResponse,
    MenuOptionUpdateRequest,
    ValidateSelectionRequest,
    ValidateSelectionResponse,
)
from app.modules.menus.service import (
    create_category,
    create_item,
    create_option,
    create_option_group,
    delete_branch_item_override,
    delete_branch_option_override,
    get_branch_effective_menu,
    get_brand_menu,
    get_public_branch_menu,
    reorder_categories,
    reorder_items,
    update_category,
    update_item,
    update_option,
    update_option_group,
    upsert_branch_item_override,
    upsert_branch_option_override,
    validate_branch_item_selection,
    validate_public_item_selection,
)

brand_menu_router = APIRouter(
    prefix="/tenants/{tenant_id}/brands/{brand_id}/menu",
    tags=["Brand Menus"],
)
branch_menu_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/menu",
    tags=["Branch Menus & Overrides"],
)
public_menu_router = APIRouter(prefix="/public", tags=["Public Catalog"])

AnyTenantMember = Annotated[TenantContext, Depends(require_tenant_access())]
OwnerOrManagerTenant = Annotated[
    TenantContext,
    Depends(require_tenant_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]
AnyBranchMember = Annotated[TenantContext, Depends(require_branch_access())]
BranchOwnerOrManager = Annotated[
    TenantContext,
    Depends(require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]


# --- Brand Shared Menu Template ---


@brand_menu_router.get("", response_model=BrandMenuResponse)
async def api_get_brand_menu(
    brand_id: UUID,
    ctx: AnyTenantMember,
    db: DbSession,
    include_archived: Annotated[bool, Query()] = False,
) -> BrandMenuResponse:
    return await get_brand_menu(db, ctx, brand_id, include_archived=include_archived)


@brand_menu_router.post(
    "/categories",
    response_model=MenuCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_category(
    brand_id: UUID,
    payload: MenuCategoryCreateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuCategoryResponse:
    return await create_category(db, ctx, brand_id, payload)


@brand_menu_router.patch("/categories/{category_id}", response_model=MenuCategoryResponse)
async def api_update_category(
    brand_id: UUID,
    category_id: UUID,
    payload: MenuCategoryUpdateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuCategoryResponse:
    return await update_category(db, ctx, brand_id, category_id, payload)


@brand_menu_router.post("/categories/reorder", response_model=list[MenuCategoryResponse])
async def api_reorder_categories(
    brand_id: UUID,
    payload: MenuCategoryReorderRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> list[MenuCategoryResponse]:
    return await reorder_categories(db, ctx, brand_id, payload)


@brand_menu_router.post(
    "/items",
    response_model=MenuItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_item(
    brand_id: UUID,
    payload: MenuItemCreateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuItemResponse:
    return await create_item(db, ctx, brand_id, payload)


@brand_menu_router.patch("/items/{item_id}", response_model=MenuItemResponse)
async def api_update_item(
    brand_id: UUID,
    item_id: UUID,
    payload: MenuItemUpdateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuItemResponse:
    return await update_item(db, ctx, brand_id, item_id, payload)


@brand_menu_router.post("/items/reorder", response_model=list[MenuItemResponse])
async def api_reorder_items(
    brand_id: UUID,
    payload: MenuItemReorderRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> list[MenuItemResponse]:
    return await reorder_items(db, ctx, brand_id, payload)


@brand_menu_router.post(
    "/items/{item_id}/option-groups",
    response_model=MenuOptionGroupResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_option_group(
    brand_id: UUID,
    item_id: UUID,
    payload: MenuOptionGroupCreateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuOptionGroupResponse:
    return await create_option_group(db, ctx, brand_id, item_id, payload)


@brand_menu_router.patch(
    "/option-groups/{group_id}",
    response_model=MenuOptionGroupResponse,
)
async def api_update_option_group(
    brand_id: UUID,
    group_id: UUID,
    payload: MenuOptionGroupUpdateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuOptionGroupResponse:
    return await update_option_group(db, ctx, brand_id, group_id, payload)


@brand_menu_router.post(
    "/option-groups/{group_id}/options",
    response_model=MenuOptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_option(
    brand_id: UUID,
    group_id: UUID,
    payload: MenuOptionCreateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuOptionResponse:
    return await create_option(db, ctx, brand_id, group_id, payload)


@brand_menu_router.patch("/options/{option_id}", response_model=MenuOptionResponse)
async def api_update_option(
    brand_id: UUID,
    option_id: UUID,
    payload: MenuOptionUpdateRequest,
    ctx: OwnerOrManagerTenant,
    db: DbSession,
) -> MenuOptionResponse:
    return await update_option(db, ctx, brand_id, option_id, payload)


# --- Branch Effective Menu & Overrides ---


@branch_menu_router.get("", response_model=BranchEffectiveMenuResponse)
async def api_get_branch_menu(
    ctx: AnyBranchMember,
    db: DbSession,
) -> BranchEffectiveMenuResponse:
    assert ctx.branch is not None
    return await get_branch_effective_menu(db, branch=ctx.branch, public_only=False)


@branch_menu_router.put(
    "/items/{item_id}/override",
    response_model=BranchItemOverrideResponse,
)
async def api_upsert_branch_item_override(
    item_id: UUID,
    payload: BranchItemOverrideUpsertRequest,
    ctx: BranchOwnerOrManager,
    db: DbSession,
) -> BranchItemOverrideResponse:
    return await upsert_branch_item_override(db, ctx, item_id, payload)


@branch_menu_router.delete(
    "/items/{item_id}/override",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def api_delete_branch_item_override(
    item_id: UUID,
    ctx: BranchOwnerOrManager,
    db: DbSession,
) -> None:
    await delete_branch_item_override(db, ctx, item_id)


@branch_menu_router.put(
    "/options/{option_id}/override",
    response_model=BranchOptionOverrideResponse,
)
async def api_upsert_branch_option_override(
    option_id: UUID,
    payload: BranchOptionOverrideUpsertRequest,
    ctx: BranchOwnerOrManager,
    db: DbSession,
) -> BranchOptionOverrideResponse:
    return await upsert_branch_option_override(db, ctx, option_id, payload)


@branch_menu_router.delete(
    "/options/{option_id}/override",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def api_delete_branch_option_override(
    option_id: UUID,
    ctx: BranchOwnerOrManager,
    db: DbSession,
) -> None:
    await delete_branch_option_override(db, ctx, option_id)


@branch_menu_router.post(
    "/items/{item_id}/validate-selection",
    response_model=ValidateSelectionResponse,
)
async def api_validate_branch_item_selection(
    item_id: UUID,
    payload: ValidateSelectionRequest,
    ctx: AnyBranchMember,
    db: DbSession,
) -> ValidateSelectionResponse:
    return await validate_branch_item_selection(db, ctx, item_id, payload)


# --- Public Menu ---


@public_menu_router.get(
    "/branches/{branch_id}/menu",
    response_model=BranchEffectiveMenuResponse,
)
async def api_get_public_branch_menu(
    branch_id: UUID,
    db: DbSession,
) -> BranchEffectiveMenuResponse:
    return await get_public_branch_menu(db, branch_id)


@public_menu_router.post(
    "/branches/{branch_id}/menu/items/{item_id}/validate-selection",
    response_model=ValidateSelectionResponse,
)
async def api_validate_public_item_selection(
    branch_id: UUID,
    item_id: UUID,
    payload: ValidateSelectionRequest,
    db: DbSession,
) -> ValidateSelectionResponse:
    return await validate_public_item_selection(db, branch_id, item_id, payload)
