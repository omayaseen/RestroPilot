from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.modules.identity.models import RestaurantRole
from app.modules.menus.models import (
    BranchMenuItemOverride,
    BranchMenuOptionOverride,
    MenuCategory,
    MenuItem,
    MenuOption,
    MenuOptionGroup,
    OptionGroupType,
)
from app.modules.menus.schemas import (
    BranchEffectiveMenuResponse,
    BranchItemOverrideResponse,
    BranchItemOverrideUpsertRequest,
    BranchOptionOverrideResponse,
    BranchOptionOverrideUpsertRequest,
    BrandMenuCategoryTree,
    BrandMenuResponse,
    EffectiveMenuCategoryResponse,
    EffectiveMenuItemResponse,
    EffectiveMenuOptionResponse,
    EffectiveOptionGroupResponse,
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
    ValidatedOptionLine,
    ValidateSelectionRequest,
    ValidateSelectionResponse,
)
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus


def require_brand_menu_write_access(ctx: TenantContext) -> None:
    """Only owners or tenant-wide managers may mutate shared brand menu templates."""
    if not ctx.has_tenant_wide_access({RestaurantRole.OWNER, RestaurantRole.MANAGER}):
        raise ForbiddenError(
            "Only restaurant owners or tenant-wide managers can manage shared brand menus",
            code="insufficient_role",
        )


async def _load_brand(db: AsyncSession, tenant_id: UUID, brand_id: UUID) -> Brand:
    brand = (
        await db.execute(select(Brand).where(Brand.id == brand_id, Brand.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if brand is None:
        raise NotFoundError("Brand not found in this restaurant", code="brand_not_found")
    return brand


async def _load_category(
    db: AsyncSession, tenant_id: UUID, brand_id: UUID, category_id: UUID
) -> MenuCategory:
    category = (
        await db.execute(
            select(MenuCategory).where(
                MenuCategory.id == category_id,
                MenuCategory.tenant_id == tenant_id,
                MenuCategory.brand_id == brand_id,
            )
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("Menu category not found in this brand", code="category_not_found")
    return category


async def _load_item(
    db: AsyncSession,
    tenant_id: UUID,
    brand_id: UUID,
    item_id: UUID,
    *,
    require_active: bool = False,
) -> MenuItem:
    stmt = select(MenuItem).where(
        MenuItem.id == item_id,
        MenuItem.tenant_id == tenant_id,
        MenuItem.brand_id == brand_id,
    )
    if require_active:
        stmt = stmt.where(MenuItem.archived_at.is_(None))
    item = (await db.execute(stmt)).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Menu item not found in this brand", code="menu_item_not_found")
    return item


async def _load_option_group(
    db: AsyncSession, tenant_id: UUID, brand_id: UUID, group_id: UUID
) -> MenuOptionGroup:
    group = (
        await db.execute(
            select(MenuOptionGroup).where(
                MenuOptionGroup.id == group_id,
                MenuOptionGroup.tenant_id == tenant_id,
                MenuOptionGroup.brand_id == brand_id,
            )
        )
    ).scalar_one_or_none()
    if group is None:
        raise NotFoundError("Option group not found in this brand", code="option_group_not_found")
    return group


async def _load_option(
    db: AsyncSession, tenant_id: UUID, brand_id: UUID, option_id: UUID
) -> MenuOption:
    option = (
        await db.execute(
            select(MenuOption).where(
                MenuOption.id == option_id,
                MenuOption.tenant_id == tenant_id,
                MenuOption.brand_id == brand_id,
            )
        )
    ).scalar_one_or_none()
    if option is None:
        raise NotFoundError("Menu option not found in this brand", code="menu_option_not_found")
    return option


def _validate_option_price(
    *,
    group_type: OptionGroupType,
    item_base_price: Decimal,
    price_adjustment: Decimal,
) -> None:
    if group_type == OptionGroupType.ADDON and price_adjustment < 0:
        raise BadRequestError(
            "Add-on price adjustment cannot be negative",
            code="invalid_price_adjustment",
        )
    if group_type == OptionGroupType.VARIANT and (item_base_price + price_adjustment) < 0:
        raise BadRequestError(
            "Variant adjustment cannot make the effective item price negative",
            code="invalid_price_adjustment",
        )


def _cat_to_response(cat: MenuCategory) -> MenuCategoryResponse:
    return MenuCategoryResponse(
        id=cat.id,
        tenant_id=cat.tenant_id,
        brand_id=cat.brand_id,
        name=cat.name,
        description=cat.description,
        sort_order=cat.sort_order,
        is_visible=cat.is_visible,
        archived_at=cat.archived_at,
        created_at=cat.created_at,
        updated_at=cat.updated_at,
    )


def _opt_to_response(opt: MenuOption) -> MenuOptionResponse:
    return MenuOptionResponse(
        id=opt.id,
        option_group_id=opt.option_group_id,
        name=opt.name,
        price_adjustment=opt.price_adjustment,
        is_default=opt.is_default,
        is_available=opt.is_available,
        sort_order=opt.sort_order,
        archived_at=opt.archived_at,
    )


def _group_to_response(
    group: MenuOptionGroup, options: list[MenuOption]
) -> MenuOptionGroupResponse:
    return MenuOptionGroupResponse(
        id=group.id,
        menu_item_id=group.menu_item_id,
        name=group.name,
        description=group.description,
        group_type=group.group_type,
        is_required=group.is_required,
        min_selections=group.min_selections,
        max_selections=group.max_selections,
        sort_order=group.sort_order,
        archived_at=group.archived_at,
        options=[_opt_to_response(o) for o in options],
    )


def _item_to_response(
    item: MenuItem,
    groups: list[MenuOptionGroup],
    options_by_group: dict[UUID, list[MenuOption]],
) -> MenuItemResponse:
    return MenuItemResponse(
        id=item.id,
        tenant_id=item.tenant_id,
        brand_id=item.brand_id,
        category_id=item.category_id,
        name=item.name,
        description=item.description,
        image_urls=list(item.image_urls or []),
        base_price=item.base_price,
        prep_time_minutes=item.prep_time_minutes,
        dietary_labels=list(item.dietary_labels or []),
        is_available=item.is_available,
        sort_order=item.sort_order,
        version=item.version,
        archived_at=item.archived_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
        option_groups=[_group_to_response(g, options_by_group.get(g.id, [])) for g in groups],
    )


async def _load_item_with_groups(
    db: AsyncSession,
    item: MenuItem,
    *,
    include_archived: bool = False,
) -> MenuItemResponse:
    group_stmt = (
        select(MenuOptionGroup)
        .where(
            MenuOptionGroup.menu_item_id == item.id,
            MenuOptionGroup.tenant_id == item.tenant_id,
            MenuOptionGroup.brand_id == item.brand_id,
        )
        .order_by(MenuOptionGroup.sort_order.asc(), MenuOptionGroup.created_at.asc())
    )
    if not include_archived:
        group_stmt = group_stmt.where(MenuOptionGroup.archived_at.is_(None))
    groups = list((await db.execute(group_stmt)).scalars().all())

    options_by_group: dict[UUID, list[MenuOption]] = defaultdict(list)
    if groups:
        group_ids = [g.id for g in groups]
        opt_stmt = (
            select(MenuOption)
            .where(
                MenuOption.option_group_id.in_(group_ids),
                MenuOption.tenant_id == item.tenant_id,
                MenuOption.brand_id == item.brand_id,
            )
            .order_by(MenuOption.sort_order.asc(), MenuOption.created_at.asc())
        )
        if not include_archived:
            opt_stmt = opt_stmt.where(MenuOption.archived_at.is_(None))
        for opt in (await db.execute(opt_stmt)).scalars().all():
            options_by_group[opt.option_group_id].append(opt)

    return _item_to_response(item, groups, options_by_group)


# --- Brand Menu Queries ---


async def get_brand_menu(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    *,
    include_archived: bool = False,
) -> BrandMenuResponse:
    brand = await _load_brand(db, ctx.tenant_id, brand_id)

    cat_stmt = (
        select(MenuCategory)
        .where(MenuCategory.tenant_id == ctx.tenant_id, MenuCategory.brand_id == brand.id)
        .order_by(MenuCategory.sort_order.asc(), MenuCategory.created_at.asc())
    )
    if not include_archived:
        cat_stmt = cat_stmt.where(MenuCategory.archived_at.is_(None))
    categories = list((await db.execute(cat_stmt)).scalars().all())

    item_stmt = (
        select(MenuItem)
        .where(MenuItem.tenant_id == ctx.tenant_id, MenuItem.brand_id == brand.id)
        .order_by(MenuItem.sort_order.asc(), MenuItem.created_at.asc())
    )
    if not include_archived:
        item_stmt = item_stmt.where(MenuItem.archived_at.is_(None))
    items = list((await db.execute(item_stmt)).scalars().all())

    groups_by_item: dict[UUID, list[MenuOptionGroup]] = defaultdict(list)
    options_by_group: dict[UUID, list[MenuOption]] = defaultdict(list)

    if items:
        item_ids = [i.id for i in items]
        group_stmt = (
            select(MenuOptionGroup)
            .where(
                MenuOptionGroup.tenant_id == ctx.tenant_id,
                MenuOptionGroup.brand_id == brand.id,
                MenuOptionGroup.menu_item_id.in_(item_ids),
            )
            .order_by(MenuOptionGroup.sort_order.asc(), MenuOptionGroup.created_at.asc())
        )
        if not include_archived:
            group_stmt = group_stmt.where(MenuOptionGroup.archived_at.is_(None))
        groups = list((await db.execute(group_stmt)).scalars().all())
        for g in groups:
            groups_by_item[g.menu_item_id].append(g)

        if groups:
            group_ids = [g.id for g in groups]
            opt_stmt = (
                select(MenuOption)
                .where(
                    MenuOption.tenant_id == ctx.tenant_id,
                    MenuOption.brand_id == brand.id,
                    MenuOption.option_group_id.in_(group_ids),
                )
                .order_by(MenuOption.sort_order.asc(), MenuOption.created_at.asc())
            )
            if not include_archived:
                opt_stmt = opt_stmt.where(MenuOption.archived_at.is_(None))
            for opt in (await db.execute(opt_stmt)).scalars().all():
                options_by_group[opt.option_group_id].append(opt)

    items_by_cat: dict[UUID, list[MenuItemResponse]] = defaultdict(list)
    for item in items:
        items_by_cat[item.category_id].append(
            _item_to_response(item, groups_by_item.get(item.id, []), options_by_group)
        )

    return BrandMenuResponse(
        brand_id=brand.id,
        brand_name=brand.name,
        categories=[
            BrandMenuCategoryTree(
                **_cat_to_response(cat).model_dump(),
                items=items_by_cat.get(cat.id, []),
            )
            for cat in categories
        ],
    )


# --- Category CRUD & Reorder ---


async def create_category(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    payload: MenuCategoryCreateRequest,
) -> MenuCategoryResponse:
    require_brand_menu_write_access(ctx)
    brand = await _load_brand(db, ctx.tenant_id, brand_id)

    category = MenuCategory(
        tenant_id=ctx.tenant_id,
        brand_id=brand.id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        sort_order=payload.sort_order,
        is_visible=payload.is_visible,
    )
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return _cat_to_response(category)


async def update_category(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    category_id: UUID,
    payload: MenuCategoryUpdateRequest,
) -> MenuCategoryResponse:
    require_brand_menu_write_access(ctx)
    category = await _load_category(db, ctx.tenant_id, brand_id, category_id)
    fields = payload.model_fields_set

    if "name" in fields and payload.name is not None:
        category.name = payload.name
    if "description" in fields:
        category.description = payload.description.strip() if payload.description else None
    if "sort_order" in fields and payload.sort_order is not None:
        category.sort_order = payload.sort_order
    if "is_visible" in fields and payload.is_visible is not None:
        category.is_visible = payload.is_visible
    if "archived" in fields and payload.archived is not None:
        if payload.archived:
            category.archived_at = datetime.now(UTC)
            category.is_visible = False
        else:
            category.archived_at = None

    await db.commit()
    await db.refresh(category)
    return _cat_to_response(category)


async def reorder_categories(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    payload: MenuCategoryReorderRequest,
) -> list[MenuCategoryResponse]:
    require_brand_menu_write_access(ctx)
    brand = await _load_brand(db, ctx.tenant_id, brand_id)

    unique_ids = list(dict.fromkeys(payload.ordered_ids))
    cats = list(
        (
            await db.execute(
                select(MenuCategory).where(
                    MenuCategory.tenant_id == ctx.tenant_id,
                    MenuCategory.brand_id == brand.id,
                    MenuCategory.id.in_(unique_ids),
                    MenuCategory.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {c.id: c for c in cats}
    if len(by_id) != len(unique_ids):
        raise BadRequestError(
            "One or more category IDs are invalid, archived, or belong to another brand",
            code="invalid_reorder_ids",
        )

    for index, cat_id in enumerate(unique_ids):
        by_id[cat_id].sort_order = index

    await db.commit()
    for cid in unique_ids:
        await db.refresh(by_id[cid])
    return [_cat_to_response(by_id[cid]) for cid in unique_ids]


# --- Item CRUD & Reorder ---


async def create_item(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    payload: MenuItemCreateRequest,
) -> MenuItemResponse:
    require_brand_menu_write_access(ctx)
    category = await _load_category(db, ctx.tenant_id, brand_id, payload.category_id)
    if category.archived_at is not None:
        raise BadRequestError("Cannot add items to an archived category", code="category_archived")

    item = MenuItem(
        tenant_id=ctx.tenant_id,
        brand_id=brand_id,
        category_id=category.id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        image_urls=payload.image_urls,
        base_price=payload.base_price,
        prep_time_minutes=payload.prep_time_minutes,
        dietary_labels=payload.dietary_labels,
        is_available=payload.is_available,
        sort_order=payload.sort_order,
        version=1,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _item_to_response(item, [], {})


async def update_item(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    item_id: UUID,
    payload: MenuItemUpdateRequest,
) -> MenuItemResponse:
    """Update a brand menu item template WITHOUT overwriting any branch overrides."""
    require_brand_menu_write_access(ctx)
    item = await _load_item(db, ctx.tenant_id, brand_id, item_id)
    fields = payload.model_fields_set

    if "category_id" in fields and payload.category_id is not None:
        cat = await _load_category(db, ctx.tenant_id, brand_id, payload.category_id)
        if cat.archived_at is not None:
            raise BadRequestError(
                "Cannot move item into an archived category",
                code="category_archived",
            )
        item.category_id = cat.id
    if "name" in fields and payload.name is not None:
        item.name = payload.name
    if "description" in fields:
        item.description = payload.description.strip() if payload.description else None
    if "image_urls" in fields and payload.image_urls is not None:
        item.image_urls = payload.image_urls
    if "base_price" in fields and payload.base_price is not None:
        item.base_price = payload.base_price
    if "prep_time_minutes" in fields and payload.prep_time_minutes is not None:
        item.prep_time_minutes = payload.prep_time_minutes
    if "dietary_labels" in fields and payload.dietary_labels is not None:
        item.dietary_labels = payload.dietary_labels
    if "is_available" in fields and payload.is_available is not None:
        item.is_available = payload.is_available
    if "sort_order" in fields and payload.sort_order is not None:
        item.sort_order = payload.sort_order
    if "archived" in fields and payload.archived is not None:
        if payload.archived:
            item.archived_at = datetime.now(UTC)
            item.is_available = False
        else:
            item.archived_at = None

    item.version += 1
    await db.commit()
    await db.refresh(item)
    return await _load_item_with_groups(db, item)


async def reorder_items(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    payload: MenuItemReorderRequest,
) -> list[MenuItemResponse]:
    require_brand_menu_write_access(ctx)
    category = await _load_category(db, ctx.tenant_id, brand_id, payload.category_id)

    unique_ids = list(dict.fromkeys(payload.ordered_ids))
    items = list(
        (
            await db.execute(
                select(MenuItem).where(
                    MenuItem.tenant_id == ctx.tenant_id,
                    MenuItem.brand_id == brand_id,
                    MenuItem.category_id == category.id,
                    MenuItem.id.in_(unique_ids),
                    MenuItem.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {i.id: i for i in items}
    if len(by_id) != len(unique_ids):
        raise BadRequestError(
            "One or more item IDs are invalid, archived, or do not belong to this category",
            code="invalid_reorder_ids",
        )

    for index, iid in enumerate(unique_ids):
        by_id[iid].sort_order = index

    await db.commit()
    result: list[MenuItemResponse] = []
    for iid in unique_ids:
        await db.refresh(by_id[iid])
        result.append(await _load_item_with_groups(db, by_id[iid]))
    return result


# --- Option Groups & Options CRUD ---


async def create_option_group(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    item_id: UUID,
    payload: MenuOptionGroupCreateRequest,
) -> MenuOptionGroupResponse:
    require_brand_menu_write_access(ctx)
    item = await _load_item(db, ctx.tenant_id, brand_id, item_id, require_active=True)

    for opt in payload.options:
        _validate_option_price(
            group_type=payload.group_type,
            item_base_price=item.base_price,
            price_adjustment=opt.price_adjustment,
        )

    group = MenuOptionGroup(
        tenant_id=ctx.tenant_id,
        brand_id=brand_id,
        menu_item_id=item.id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        group_type=payload.group_type,
        is_required=payload.is_required,
        min_selections=payload.min_selections,
        max_selections=payload.max_selections,
        sort_order=payload.sort_order,
    )
    db.add(group)
    await db.flush()

    created_options: list[MenuOption] = []
    for idx, opt_payload in enumerate(payload.options):
        opt = MenuOption(
            tenant_id=ctx.tenant_id,
            brand_id=brand_id,
            option_group_id=group.id,
            name=opt_payload.name,
            price_adjustment=opt_payload.price_adjustment,
            is_default=opt_payload.is_default,
            is_available=opt_payload.is_available,
            sort_order=opt_payload.sort_order if opt_payload.sort_order else idx,
        )
        db.add(opt)
        created_options.append(opt)

    item.version += 1
    await db.commit()
    await db.refresh(group)
    for opt in created_options:
        await db.refresh(opt)
    return _group_to_response(group, created_options)


async def update_option_group(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    group_id: UUID,
    payload: MenuOptionGroupUpdateRequest,
) -> MenuOptionGroupResponse:
    require_brand_menu_write_access(ctx)
    group = await _load_option_group(db, ctx.tenant_id, brand_id, group_id)
    fields = payload.model_fields_set

    next_required = (
        payload.is_required
        if "is_required" in fields and payload.is_required is not None
        else group.is_required
    )
    next_min = (
        payload.min_selections
        if "min_selections" in fields and payload.min_selections is not None
        else group.min_selections
    )
    next_max = (
        payload.max_selections
        if "max_selections" in fields and payload.max_selections is not None
        else group.max_selections
    )

    if next_max < next_min:
        raise BadRequestError(
            "max_selections must be greater than or equal to min_selections",
            code="invalid_selection_limits",
        )
    if next_required and next_min < 1:
        raise BadRequestError(
            "Required option groups must have min_selections >= 1",
            code="invalid_selection_limits",
        )

    if "name" in fields and payload.name is not None:
        group.name = payload.name
    if "description" in fields:
        group.description = payload.description.strip() if payload.description else None
    group.is_required = next_required
    group.min_selections = next_min
    group.max_selections = next_max
    if "sort_order" in fields and payload.sort_order is not None:
        group.sort_order = payload.sort_order
    if "archived" in fields and payload.archived is not None:
        group.archived_at = datetime.now(UTC) if payload.archived else None

    await db.commit()
    await db.refresh(group)
    opts = list(
        (
            await db.execute(
                select(MenuOption)
                .where(
                    MenuOption.option_group_id == group.id,
                    MenuOption.tenant_id == ctx.tenant_id,
                    MenuOption.brand_id == brand_id,
                    MenuOption.archived_at.is_(None),
                )
                .order_by(MenuOption.sort_order.asc(), MenuOption.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return _group_to_response(group, opts)


async def create_option(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    group_id: UUID,
    payload: MenuOptionCreateRequest,
) -> MenuOptionResponse:
    require_brand_menu_write_access(ctx)
    group = await _load_option_group(db, ctx.tenant_id, brand_id, group_id)
    if group.archived_at is not None:
        raise BadRequestError("Cannot add options to an archived group", code="group_archived")

    item = await _load_item(db, ctx.tenant_id, brand_id, group.menu_item_id)
    _validate_option_price(
        group_type=group.group_type,
        item_base_price=item.base_price,
        price_adjustment=payload.price_adjustment,
    )

    option = MenuOption(
        tenant_id=ctx.tenant_id,
        brand_id=brand_id,
        option_group_id=group.id,
        name=payload.name,
        price_adjustment=payload.price_adjustment,
        is_default=payload.is_default,
        is_available=payload.is_available,
        sort_order=payload.sort_order,
    )
    db.add(option)
    item.version += 1
    await db.commit()
    await db.refresh(option)
    return _opt_to_response(option)


async def update_option(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    option_id: UUID,
    payload: MenuOptionUpdateRequest,
) -> MenuOptionResponse:
    """Update a brand option WITHOUT overwriting any branch option overrides."""
    require_brand_menu_write_access(ctx)
    option = await _load_option(db, ctx.tenant_id, brand_id, option_id)
    group = await _load_option_group(db, ctx.tenant_id, brand_id, option.option_group_id)
    item = await _load_item(db, ctx.tenant_id, brand_id, group.menu_item_id)
    fields = payload.model_fields_set

    if "price_adjustment" in fields and payload.price_adjustment is not None:
        _validate_option_price(
            group_type=group.group_type,
            item_base_price=item.base_price,
            price_adjustment=payload.price_adjustment,
        )
        option.price_adjustment = payload.price_adjustment
    if "name" in fields and payload.name is not None:
        option.name = payload.name
    if "is_default" in fields and payload.is_default is not None:
        option.is_default = payload.is_default
    if "is_available" in fields and payload.is_available is not None:
        option.is_available = payload.is_available
    if "sort_order" in fields and payload.sort_order is not None:
        option.sort_order = payload.sort_order
    if "archived" in fields and payload.archived is not None:
        if payload.archived:
            option.archived_at = datetime.now(UTC)
            option.is_available = False
        else:
            option.archived_at = None

    item.version += 1
    await db.commit()
    await db.refresh(option)
    return _opt_to_response(option)


# --- Branch Effective Menu & Overrides ---


async def get_branch_effective_menu(
    db: AsyncSession,
    *,
    branch: Branch,
    public_only: bool = False,
) -> BranchEffectiveMenuResponse:
    brand = await db.get(Brand, branch.brand_id)
    brand_name = brand.name if brand else ""

    cat_stmt = (
        select(MenuCategory)
        .where(
            MenuCategory.tenant_id == branch.tenant_id,
            MenuCategory.brand_id == branch.brand_id,
            MenuCategory.archived_at.is_(None),
        )
        .order_by(MenuCategory.sort_order.asc(), MenuCategory.created_at.asc())
    )
    if public_only:
        cat_stmt = cat_stmt.where(MenuCategory.is_visible.is_(True))
    categories = list((await db.execute(cat_stmt)).scalars().all())

    items = list(
        (
            await db.execute(
                select(MenuItem)
                .where(
                    MenuItem.tenant_id == branch.tenant_id,
                    MenuItem.brand_id == branch.brand_id,
                    MenuItem.archived_at.is_(None),
                )
                .order_by(MenuItem.sort_order.asc(), MenuItem.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    item_overrides: dict[UUID, BranchMenuItemOverride] = {}
    option_overrides: dict[UUID, BranchMenuOptionOverride] = {}
    groups_by_item: dict[UUID, list[MenuOptionGroup]] = defaultdict(list)
    options_by_group: dict[UUID, list[MenuOption]] = defaultdict(list)

    if items:
        item_ids = [i.id for i in items]
        for ov in (
            await db.execute(
                select(BranchMenuItemOverride).where(
                    BranchMenuItemOverride.tenant_id == branch.tenant_id,
                    BranchMenuItemOverride.brand_id == branch.brand_id,
                    BranchMenuItemOverride.branch_id == branch.id,
                    BranchMenuItemOverride.menu_item_id.in_(item_ids),
                )
            )
        ).scalars():
            item_overrides[ov.menu_item_id] = ov

        groups = list(
            (
                await db.execute(
                    select(MenuOptionGroup)
                    .where(
                        MenuOptionGroup.tenant_id == branch.tenant_id,
                        MenuOptionGroup.brand_id == branch.brand_id,
                        MenuOptionGroup.menu_item_id.in_(item_ids),
                        MenuOptionGroup.archived_at.is_(None),
                    )
                    .order_by(MenuOptionGroup.sort_order.asc(), MenuOptionGroup.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        for g in groups:
            groups_by_item[g.menu_item_id].append(g)

        if groups:
            group_ids = [g.id for g in groups]
            options = list(
                (
                    await db.execute(
                        select(MenuOption)
                        .where(
                            MenuOption.tenant_id == branch.tenant_id,
                            MenuOption.brand_id == branch.brand_id,
                            MenuOption.option_group_id.in_(group_ids),
                            MenuOption.archived_at.is_(None),
                        )
                        .order_by(MenuOption.sort_order.asc(), MenuOption.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            for opt in options:
                options_by_group[opt.option_group_id].append(opt)

            if options:
                opt_ids = [o.id for o in options]
                for opt_ov in (
                    await db.execute(
                        select(BranchMenuOptionOverride).where(
                            BranchMenuOptionOverride.tenant_id == branch.tenant_id,
                            BranchMenuOptionOverride.brand_id == branch.brand_id,
                            BranchMenuOptionOverride.branch_id == branch.id,
                            BranchMenuOptionOverride.menu_option_id.in_(opt_ids),
                        )
                    )
                ).scalars():
                    option_overrides[opt_ov.menu_option_id] = opt_ov

    effective_items_by_cat: dict[UUID, list[EffectiveMenuItemResponse]] = defaultdict(list)
    for item in items:
        ov = item_overrides.get(item.id)
        eff_price = ov.price_override if ov and ov.price_override is not None else item.base_price
        eff_avail = (
            ov.is_available_override
            if ov and ov.is_available_override is not None
            else item.is_available
        )
        eff_prep = (
            ov.prep_time_override_minutes
            if ov and ov.prep_time_override_minutes is not None
            else item.prep_time_minutes
        )
        has_item_override = bool(
            ov
            and (
                ov.price_override is not None
                or ov.is_available_override is not None
                or ov.prep_time_override_minutes is not None
                or bool(ov.branch_config)
            )
        )

        eff_groups: list[EffectiveOptionGroupResponse] = []
        for g in groups_by_item.get(item.id, []):
            eff_opts: list[EffectiveMenuOptionResponse] = []
            for o in options_by_group.get(g.id, []):
                o_ov = option_overrides.get(o.id)
                eff_opt_adj = (
                    o_ov.price_adjustment_override
                    if o_ov and o_ov.price_adjustment_override is not None
                    else o.price_adjustment
                )
                eff_opt_avail = (
                    o_ov.is_available_override
                    if o_ov and o_ov.is_available_override is not None
                    else o.is_available
                )
                eff_opts.append(
                    EffectiveMenuOptionResponse(
                        id=o.id,
                        option_group_id=o.option_group_id,
                        name=o.name,
                        base_price_adjustment=o.price_adjustment,
                        price_adjustment_override=(
                            o_ov.price_adjustment_override if o_ov else None
                        ),
                        effective_price_adjustment=eff_opt_adj,
                        is_default=o.is_default,
                        base_is_available=o.is_available,
                        is_available_override=(o_ov.is_available_override if o_ov else None),
                        effective_is_available=eff_opt_avail,
                        has_override=bool(
                            o_ov
                            and (
                                o_ov.is_available_override is not None
                                or o_ov.price_adjustment_override is not None
                            )
                        ),
                        sort_order=o.sort_order,
                    )
                )
            eff_groups.append(
                EffectiveOptionGroupResponse(
                    id=g.id,
                    name=g.name,
                    description=g.description,
                    group_type=g.group_type,
                    is_required=g.is_required,
                    min_selections=g.min_selections,
                    max_selections=g.max_selections,
                    sort_order=g.sort_order,
                    options=eff_opts,
                )
            )

        effective_items_by_cat[item.category_id].append(
            EffectiveMenuItemResponse(
                id=item.id,
                category_id=item.category_id,
                name=item.name,
                description=item.description,
                image_urls=list(item.image_urls or []),
                dietary_labels=list(item.dietary_labels or []),
                version=item.version,
                sort_order=item.sort_order,
                base_price=item.base_price,
                price_override=ov.price_override if ov else None,
                effective_price=eff_price,
                base_is_available=item.is_available,
                is_available_override=ov.is_available_override if ov else None,
                effective_is_available=eff_avail,
                base_prep_time_minutes=item.prep_time_minutes,
                prep_time_override_minutes=ov.prep_time_override_minutes if ov else None,
                effective_prep_time_minutes=eff_prep,
                branch_config=dict(ov.branch_config or {}) if ov else {},
                has_override=has_item_override,
                option_groups=eff_groups,
            )
        )

    return BranchEffectiveMenuResponse(
        branch_id=branch.id,
        branch_name=branch.name,
        brand_id=branch.brand_id,
        brand_name=brand_name,
        is_ordering_enabled=branch.is_ordering_enabled,
        categories=[
            EffectiveMenuCategoryResponse(
                id=cat.id,
                name=cat.name,
                description=cat.description,
                sort_order=cat.sort_order,
                is_visible=cat.is_visible,
                items=effective_items_by_cat.get(cat.id, []),
            )
            for cat in categories
        ],
    )


async def _load_public_branch(db: AsyncSession, branch_id: UUID) -> Branch:
    stmt = (
        select(Branch)
        .join(Tenant, Tenant.id == Branch.tenant_id)
        .join(Brand, (Brand.id == Branch.brand_id) & (Brand.tenant_id == Branch.tenant_id))
        .where(
            Branch.id == branch_id,
            Branch.is_active.is_(True),
            Tenant.status == TenantStatus.ACTIVE,
            Brand.is_active.is_(True),
            Brand.is_public.is_(True),
        )
    )
    branch = (await db.execute(stmt)).scalar_one_or_none()
    if branch is None:
        raise NotFoundError("Branch not found", code="branch_not_found")
    return branch


async def get_public_branch_menu(db: AsyncSession, branch_id: UUID) -> BranchEffectiveMenuResponse:
    branch = await _load_public_branch(db, branch_id)
    return await get_branch_effective_menu(db, branch=branch, public_only=True)


async def upsert_branch_item_override(
    db: AsyncSession,
    ctx: TenantContext,
    item_id: UUID,
    payload: BranchItemOverrideUpsertRequest,
) -> BranchItemOverrideResponse:
    assert ctx.branch is not None
    item = await _load_item(db, ctx.tenant_id, ctx.branch.brand_id, item_id, require_active=True)

    override = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.branch_id == ctx.branch.id,
                BranchMenuItemOverride.menu_item_id == item.id,
            )
        )
    ).scalar_one_or_none()

    fields = payload.model_fields_set
    if override is None:
        override = BranchMenuItemOverride(
            tenant_id=ctx.tenant_id,
            brand_id=ctx.branch.brand_id,
            branch_id=ctx.branch.id,
            menu_item_id=item.id,
            price_override=payload.price_override,
            is_available_override=payload.is_available_override,
            prep_time_override_minutes=payload.prep_time_override_minutes,
            branch_config=dict(payload.branch_config or {}),
            updated_by_user_id=ctx.user.id,
        )
        db.add(override)
    else:
        if "price_override" in fields:
            override.price_override = payload.price_override
        if "is_available_override" in fields:
            override.is_available_override = payload.is_available_override
        if "prep_time_override_minutes" in fields:
            override.prep_time_override_minutes = payload.prep_time_override_minutes
        if "branch_config" in fields and payload.branch_config is not None:
            override.branch_config = dict(payload.branch_config)
        override.updated_by_user_id = ctx.user.id

    await db.commit()
    await db.refresh(override)
    return BranchItemOverrideResponse(
        id=override.id,
        branch_id=override.branch_id,
        menu_item_id=override.menu_item_id,
        price_override=override.price_override,
        is_available_override=override.is_available_override,
        prep_time_override_minutes=override.prep_time_override_minutes,
        branch_config=dict(override.branch_config or {}),
        updated_at=override.updated_at,
    )


async def delete_branch_item_override(
    db: AsyncSession,
    ctx: TenantContext,
    item_id: UUID,
) -> None:
    assert ctx.branch is not None
    override = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.tenant_id == ctx.tenant_id,
                BranchMenuItemOverride.brand_id == ctx.branch.brand_id,
                BranchMenuItemOverride.branch_id == ctx.branch.id,
                BranchMenuItemOverride.menu_item_id == item_id,
            )
        )
    ).scalar_one_or_none()
    if override is not None:
        await db.delete(override)
        await db.commit()


async def upsert_branch_option_override(
    db: AsyncSession,
    ctx: TenantContext,
    option_id: UUID,
    payload: BranchOptionOverrideUpsertRequest,
) -> BranchOptionOverrideResponse:
    assert ctx.branch is not None
    option = await _load_option(db, ctx.tenant_id, ctx.branch.brand_id, option_id)
    if option.archived_at is not None:
        raise NotFoundError("Menu option not found", code="menu_option_not_found")
    group = await _load_option_group(db, ctx.tenant_id, ctx.branch.brand_id, option.option_group_id)
    item = await _load_item(db, ctx.tenant_id, ctx.branch.brand_id, group.menu_item_id)

    item_ov = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.branch_id == ctx.branch.id,
                BranchMenuItemOverride.menu_item_id == item.id,
            )
        )
    ).scalar_one_or_none()
    effective_item_price = (
        item_ov.price_override
        if item_ov and item_ov.price_override is not None
        else item.base_price
    )

    if payload.price_adjustment_override is not None:
        _validate_option_price(
            group_type=group.group_type,
            item_base_price=effective_item_price,
            price_adjustment=payload.price_adjustment_override,
        )

    override = (
        await db.execute(
            select(BranchMenuOptionOverride).where(
                BranchMenuOptionOverride.branch_id == ctx.branch.id,
                BranchMenuOptionOverride.menu_option_id == option.id,
            )
        )
    ).scalar_one_or_none()

    fields = payload.model_fields_set
    if override is None:
        override = BranchMenuOptionOverride(
            tenant_id=ctx.tenant_id,
            brand_id=ctx.branch.brand_id,
            branch_id=ctx.branch.id,
            menu_option_id=option.id,
            is_available_override=payload.is_available_override,
            price_adjustment_override=payload.price_adjustment_override,
            updated_by_user_id=ctx.user.id,
        )
        db.add(override)
    else:
        if "is_available_override" in fields:
            override.is_available_override = payload.is_available_override
        if "price_adjustment_override" in fields:
            override.price_adjustment_override = payload.price_adjustment_override
        override.updated_by_user_id = ctx.user.id

    await db.commit()
    await db.refresh(override)
    return BranchOptionOverrideResponse(
        id=override.id,
        branch_id=override.branch_id,
        menu_option_id=override.menu_option_id,
        is_available_override=override.is_available_override,
        price_adjustment_override=override.price_adjustment_override,
        updated_at=override.updated_at,
    )


async def delete_branch_option_override(
    db: AsyncSession,
    ctx: TenantContext,
    option_id: UUID,
) -> None:
    assert ctx.branch is not None
    override = (
        await db.execute(
            select(BranchMenuOptionOverride).where(
                BranchMenuOptionOverride.tenant_id == ctx.tenant_id,
                BranchMenuOptionOverride.brand_id == ctx.branch.brand_id,
                BranchMenuOptionOverride.branch_id == ctx.branch.id,
                BranchMenuOptionOverride.menu_option_id == option_id,
            )
        )
    ).scalar_one_or_none()
    if override is not None:
        await db.delete(override)
        await db.commit()


# --- Selection & Pricing Validator ---


async def validate_branch_item_selection_for_branch(
    db: AsyncSession,
    *,
    branch: Branch,
    item_id: UUID,
    payload: ValidateSelectionRequest,
    require_visible_category: bool = False,
) -> tuple[MenuItem, ValidateSelectionResponse]:
    """Validate selected variants/add-ons and compute authoritative branch pricing."""
    if not branch.is_active or not branch.is_ordering_enabled:
        raise BadRequestError(
            "Ordering is currently disabled for this branch",
            code="branch_ordering_disabled",
        )

    item = await _load_item(db, branch.tenant_id, branch.brand_id, item_id, require_active=True)

    if require_visible_category:
        category = await _load_category(db, branch.tenant_id, branch.brand_id, item.category_id)
        if category.archived_at is not None or not category.is_visible:
            raise BadRequestError(
                "This menu item is currently unavailable",
                code="item_unavailable",
            )

    item_ov = (
        await db.execute(
            select(BranchMenuItemOverride).where(
                BranchMenuItemOverride.branch_id == branch.id,
                BranchMenuItemOverride.menu_item_id == item.id,
            )
        )
    ).scalar_one_or_none()

    eff_price = (
        item_ov.price_override
        if item_ov and item_ov.price_override is not None
        else item.base_price
    )
    eff_avail = (
        item_ov.is_available_override
        if item_ov and item_ov.is_available_override is not None
        else item.is_available
    )
    if not eff_avail:
        raise BadRequestError("This menu item is currently unavailable", code="item_unavailable")

    selected_ids = payload.selected_option_ids
    if len(selected_ids) != len(set(selected_ids)):
        raise BadRequestError(
            "Duplicate option IDs are not allowed in a selection",
            code="duplicate_option_selection",
        )

    groups = list(
        (
            await db.execute(
                select(MenuOptionGroup).where(
                    MenuOptionGroup.tenant_id == branch.tenant_id,
                    MenuOptionGroup.brand_id == branch.brand_id,
                    MenuOptionGroup.menu_item_id == item.id,
                    MenuOptionGroup.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    group_map = {g.id: g for g in groups}

    valid_options: dict[UUID, MenuOption] = {}
    option_overrides: dict[UUID, BranchMenuOptionOverride] = {}
    if groups:
        opts = list(
            (
                await db.execute(
                    select(MenuOption).where(
                        MenuOption.tenant_id == branch.tenant_id,
                        MenuOption.brand_id == branch.brand_id,
                        MenuOption.option_group_id.in_(group_map.keys()),
                        MenuOption.archived_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        valid_options = {o.id: o for o in opts}
        if opts:
            for ov in (
                await db.execute(
                    select(BranchMenuOptionOverride).where(
                        BranchMenuOptionOverride.branch_id == branch.id,
                        BranchMenuOptionOverride.menu_option_id.in_(valid_options.keys()),
                    )
                )
            ).scalars():
                option_overrides[ov.menu_option_id] = ov

    counts_by_group: dict[UUID, int] = defaultdict(int)
    selected_lines: list[ValidatedOptionLine] = []
    options_total = Decimal("0.00")

    for opt_id in selected_ids:
        opt = valid_options.get(opt_id)
        if opt is None:
            raise BadRequestError(
                "One or more selected options do not belong to this menu item",
                code="invalid_option_selection",
            )
        ov = option_overrides.get(opt.id)
        eff_opt_avail = (
            ov.is_available_override
            if ov and ov.is_available_override is not None
            else opt.is_available
        )
        if not eff_opt_avail:
            raise BadRequestError(
                f"Option '{opt.name}' is currently unavailable at this branch",
                code="option_unavailable",
            )
        eff_adj = (
            ov.price_adjustment_override
            if ov and ov.price_adjustment_override is not None
            else opt.price_adjustment
        )
        group = group_map[opt.option_group_id]
        counts_by_group[group.id] += 1
        options_total += eff_adj
        selected_lines.append(
            ValidatedOptionLine(
                option_id=opt.id,
                group_id=group.id,
                group_name=group.name,
                group_type=group.group_type,
                name=opt.name,
                price_adjustment=eff_adj,
            )
        )

    for group in groups:
        count = counts_by_group.get(group.id, 0)
        required_min = max(group.min_selections, 1) if group.is_required else group.min_selections
        if count < required_min:
            raise BadRequestError(
                f"'{group.name}' requires at least {required_min} selection(s)",
                code="min_selections_not_met",
            )
        if count > group.max_selections:
            raise BadRequestError(
                f"'{group.name}' allows at most {group.max_selections} selection(s)",
                code="max_selections_exceeded",
            )

    unit_price = (eff_price + options_total).quantize(Decimal("0.01"))
    if unit_price < 0:
        raise BadRequestError(
            "Computed unit price cannot be negative",
            code="invalid_computed_price",
        )
    line_total = (unit_price * payload.quantity).quantize(Decimal("0.01"))

    return item, ValidateSelectionResponse(
        menu_item_id=item.id,
        item_name=item.name,
        quantity=payload.quantity,
        base_unit_price=eff_price,
        options_total=options_total.quantize(Decimal("0.01")),
        unit_price=unit_price,
        line_total=line_total,
        selected_options=selected_lines,
    )


async def validate_branch_item_selection(
    db: AsyncSession,
    ctx: TenantContext,
    item_id: UUID,
    payload: ValidateSelectionRequest,
) -> ValidateSelectionResponse:
    assert ctx.branch is not None
    _, result = await validate_branch_item_selection_for_branch(
        db, branch=ctx.branch, item_id=item_id, payload=payload
    )
    return result


async def validate_public_item_selection(
    db: AsyncSession,
    branch_id: UUID,
    item_id: UUID,
    payload: ValidateSelectionRequest,
) -> ValidateSelectionResponse:
    branch = await _load_public_branch(db, branch_id)
    _, result = await validate_branch_item_selection_for_branch(
        db,
        branch=branch,
        item_id=item_id,
        payload=payload,
        require_visible_category=True,
    )
    return result
