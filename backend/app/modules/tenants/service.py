from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.identity.models import RestaurantRole
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus
from app.modules.tenants.schemas import (
    BranchCreateRequest,
    BranchResponse,
    BranchUpdateRequest,
    BranchWorkspaceResponse,
    BrandCreateRequest,
    BrandResponse,
    BrandUpdateRequest,
    PublicBranchSummary,
    PublicBrandDetailResponse,
    PublicBrandSummary,
    TenantOverviewResponse,
)


def _brand_to_response(brand: Brand) -> BrandResponse:
    return BrandResponse(
        id=brand.id,
        tenant_id=brand.tenant_id,
        name=brand.name,
        slug=brand.slug,
        description=brand.description,
        logo_url=brand.logo_url,
        contact_email=brand.contact_email,
        contact_phone=brand.contact_phone,
        website_url=brand.website_url,
        cuisine_types=list(brand.cuisine_types or []),
        is_public=brand.is_public,
        is_active=brand.is_active,
        created_at=brand.created_at,
        updated_at=brand.updated_at,
    )


def _branch_to_response(branch: Branch, brand_name: str) -> BranchResponse:
    return BranchResponse(
        id=branch.id,
        tenant_id=branch.tenant_id,
        brand_id=branch.brand_id,
        brand_name=brand_name,
        name=branch.name,
        code=branch.code,
        timezone=branch.timezone,
        address_line=branch.address_line,
        city=branch.city,
        state_region=branch.state_region,
        postal_code=branch.postal_code,
        country_code=branch.country_code,
        contact_email=branch.contact_email,
        contact_phone=branch.contact_phone,
        operating_hours=dict(branch.operating_hours or {}),
        is_ordering_enabled=branch.is_ordering_enabled,
        supports_dine_in=branch.supports_dine_in,
        supports_takeaway=branch.supports_takeaway,
        supports_delivery=branch.supports_delivery,
        branch_config=dict(branch.branch_config or {}),
        is_active=branch.is_active,
        created_at=branch.created_at,
        updated_at=branch.updated_at,
    )


def _compute_allowed_sections(roles: frozenset[RestaurantRole]) -> list[str]:
    sections = ["overview"]
    if roles & {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.KITCHEN_STAFF}:
        sections.append("kitchen")
    if roles & {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER}:
        sections.append("service")
    if roles & {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}:
        sections.append("billing")
    if roles & {RestaurantRole.OWNER, RestaurantRole.MANAGER}:
        sections.extend(["brands", "branches", "brand_menu", "branch_menu", "staff"])
    return sections


async def get_tenant_overview(db: AsyncSession, ctx: TenantContext) -> TenantOverviewResponse:
    brand_count = (
        await db.execute(select(func.count(Brand.id)).where(Brand.tenant_id == ctx.tenant_id))
    ).scalar_one()

    branch_stmt = select(func.count(Branch.id)).where(Branch.tenant_id == ctx.tenant_id)
    allowed_branches = ctx.allowed_branch_ids
    if allowed_branches is not None:
        branch_stmt = branch_stmt.where(Branch.id.in_(allowed_branches))
    branch_count = (await db.execute(branch_stmt)).scalar_one()

    return TenantOverviewResponse(
        id=ctx.tenant.id,
        name=ctx.tenant.name,
        slug=ctx.tenant.slug,
        status=ctx.tenant.status,
        effective_roles=sorted(ctx.effective_roles, key=lambda r: r.value),
        has_tenant_wide_access=ctx.has_tenant_wide_access(),
        brand_count=brand_count,
        accessible_branch_count=branch_count,
    )


async def list_brands(db: AsyncSession, ctx: TenantContext) -> list[BrandResponse]:
    brands = (
        (
            await db.execute(
                select(Brand).where(Brand.tenant_id == ctx.tenant_id).order_by(Brand.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [_brand_to_response(b) for b in brands]


async def get_brand(db: AsyncSession, ctx: TenantContext, brand_id: UUID) -> BrandResponse:
    brand = (
        await db.execute(
            select(Brand).where(Brand.id == brand_id, Brand.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none()
    if brand is None:
        raise NotFoundError("Brand not found in this restaurant", code="brand_not_found")
    return _brand_to_response(brand)


async def create_brand(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BrandCreateRequest,
) -> BrandResponse:
    brand = Brand(
        tenant_id=ctx.tenant_id,
        name=payload.name,
        slug=payload.slug,
        description=payload.description.strip() if payload.description else None,
        logo_url=payload.logo_url,
        contact_email=payload.contact_email.strip().lower() if payload.contact_email else None,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        website_url=payload.website_url,
        cuisine_types=payload.cuisine_types,
        is_public=payload.is_public,
        is_active=True,
    )
    db.add(brand)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A brand with this slug already exists in your restaurant",
            code="brand_slug_taken",
        ) from exc

    await db.refresh(brand)
    return _brand_to_response(brand)


async def update_brand(
    db: AsyncSession,
    ctx: TenantContext,
    brand_id: UUID,
    payload: BrandUpdateRequest,
) -> BrandResponse:
    brand = (
        await db.execute(
            select(Brand).where(Brand.id == brand_id, Brand.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none()
    if brand is None:
        raise NotFoundError("Brand not found in this restaurant", code="brand_not_found")

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        brand.name = payload.name
    if "slug" in fields and payload.slug is not None:
        brand.slug = payload.slug
    if "description" in fields:
        brand.description = payload.description.strip() if payload.description else None
    if "logo_url" in fields:
        brand.logo_url = payload.logo_url
    if "contact_email" in fields:
        brand.contact_email = (
            payload.contact_email.strip().lower() if payload.contact_email else None
        )
    if "contact_phone" in fields:
        brand.contact_phone = payload.contact_phone.strip() if payload.contact_phone else None
    if "website_url" in fields:
        brand.website_url = payload.website_url
    if "cuisine_types" in fields and payload.cuisine_types is not None:
        brand.cuisine_types = payload.cuisine_types
    if "is_public" in fields and payload.is_public is not None:
        brand.is_public = payload.is_public
    if "is_active" in fields and payload.is_active is not None:
        brand.is_active = payload.is_active

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A brand with this slug already exists in your restaurant",
            code="brand_slug_taken",
        ) from exc

    await db.refresh(brand)
    return _brand_to_response(brand)


async def list_branches(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    brand_id: UUID | None = None,
    include_inactive: bool = True,
) -> list[BranchResponse]:
    stmt = (
        select(Branch, Brand)
        .join(Brand, (Brand.id == Branch.brand_id) & (Brand.tenant_id == Branch.tenant_id))
        .where(Branch.tenant_id == ctx.tenant_id)
        .order_by(Brand.name.asc(), Branch.name.asc())
    )
    allowed_branches = ctx.allowed_branch_ids
    if allowed_branches is not None:
        stmt = stmt.where(Branch.id.in_(allowed_branches))
    if brand_id is not None:
        stmt = stmt.where(Branch.brand_id == brand_id)
    if not include_inactive:
        stmt = stmt.where(Branch.is_active.is_(True))

    rows = (await db.execute(stmt)).all()
    return [_branch_to_response(branch, brand.name) for branch, brand in rows]


async def get_branch(db: AsyncSession, ctx: TenantContext) -> BranchResponse:
    assert ctx.branch is not None
    brand = await db.get(Brand, ctx.branch.brand_id)
    brand_name = brand.name if brand else ""
    return _branch_to_response(ctx.branch, brand_name)


async def create_branch(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BranchCreateRequest,
) -> BranchResponse:
    if not ctx.has_tenant_wide_access({RestaurantRole.OWNER, RestaurantRole.MANAGER}):
        raise ForbiddenError(
            "Only tenant owners or tenant-wide managers can create branches",
            code="insufficient_role",
        )

    brand = (
        await db.execute(
            select(Brand).where(
                Brand.id == payload.brand_id,
                Brand.tenant_id == ctx.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if brand is None:
        raise NotFoundError(
            "Brand not found in this restaurant",
            code="brand_not_found",
        )

    branch = Branch(
        tenant_id=ctx.tenant_id,
        brand_id=brand.id,
        name=payload.name,
        code=payload.code,
        timezone=payload.timezone,
        address_line=payload.address_line.strip() if payload.address_line else None,
        city=payload.city.strip() if payload.city else None,
        state_region=payload.state_region.strip() if payload.state_region else None,
        postal_code=payload.postal_code.strip() if payload.postal_code else None,
        country_code=payload.country_code,
        contact_email=payload.contact_email.strip().lower() if payload.contact_email else None,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        operating_hours={day: hours.model_dump() for day, hours in payload.operating_hours.items()},
        is_ordering_enabled=payload.is_ordering_enabled,
        supports_dine_in=payload.supports_dine_in,
        supports_takeaway=payload.supports_takeaway,
        supports_delivery=payload.supports_delivery,
        branch_config=dict(payload.branch_config),
        is_active=True,
    )
    db.add(branch)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A branch with this code already exists in your restaurant",
            code="branch_code_taken",
        ) from exc

    await db.refresh(branch)
    return _branch_to_response(branch, brand.name)


async def update_branch(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BranchUpdateRequest,
) -> BranchResponse:
    assert ctx.branch is not None
    branch = ctx.branch
    fields = payload.model_fields_set

    if "is_active" in fields and payload.is_active is not None:
        if not ctx.has_tenant_wide_access({RestaurantRole.OWNER, RestaurantRole.MANAGER}):
            raise ForbiddenError(
                "Only owners or tenant-wide managers can activate or deactivate branches",
                code="insufficient_role",
            )
        branch.is_active = payload.is_active
        if not payload.is_active and "is_ordering_enabled" not in fields:
            branch.is_ordering_enabled = False

    if "name" in fields and payload.name is not None:
        branch.name = payload.name
    if "code" in fields and payload.code is not None:
        branch.code = payload.code
    if "timezone" in fields and payload.timezone is not None:
        branch.timezone = payload.timezone
    if "address_line" in fields:
        branch.address_line = payload.address_line.strip() if payload.address_line else None
    if "city" in fields:
        branch.city = payload.city.strip() if payload.city else None
    if "state_region" in fields:
        branch.state_region = payload.state_region.strip() if payload.state_region else None
    if "postal_code" in fields:
        branch.postal_code = payload.postal_code.strip() if payload.postal_code else None
    if "country_code" in fields:
        branch.country_code = payload.country_code
    if "contact_email" in fields:
        branch.contact_email = (
            payload.contact_email.strip().lower() if payload.contact_email else None
        )
    if "contact_phone" in fields:
        branch.contact_phone = payload.contact_phone.strip() if payload.contact_phone else None
    if "operating_hours" in fields and payload.operating_hours is not None:
        branch.operating_hours = {
            day: hours.model_dump() for day, hours in payload.operating_hours.items()
        }
    if "is_ordering_enabled" in fields and payload.is_ordering_enabled is not None:
        branch.is_ordering_enabled = payload.is_ordering_enabled
    if "supports_dine_in" in fields and payload.supports_dine_in is not None:
        branch.supports_dine_in = payload.supports_dine_in
    if "supports_takeaway" in fields and payload.supports_takeaway is not None:
        branch.supports_takeaway = payload.supports_takeaway
    if "supports_delivery" in fields and payload.supports_delivery is not None:
        branch.supports_delivery = payload.supports_delivery
    if "branch_config" in fields and payload.branch_config is not None:
        branch.branch_config = dict(payload.branch_config)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A branch with this code already exists in your restaurant",
            code="branch_code_taken",
        ) from exc

    await db.refresh(branch)
    brand = await db.get(Brand, branch.brand_id)
    return _branch_to_response(branch, brand.name if brand else "")


async def set_branch_active(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    is_active: bool,
) -> BranchResponse:
    if not ctx.has_tenant_wide_access({RestaurantRole.OWNER, RestaurantRole.MANAGER}):
        raise ForbiddenError(
            "Only owners or tenant-wide managers can activate or deactivate branches",
            code="insufficient_role",
        )
    assert ctx.branch is not None
    ctx.branch.is_active = is_active
    if not is_active:
        ctx.branch.is_ordering_enabled = False
    await db.commit()
    await db.refresh(ctx.branch)
    brand = await db.get(Brand, ctx.branch.brand_id)
    return _branch_to_response(ctx.branch, brand.name if brand else "")


def _public_branch_pricing_fields(branch: Branch) -> dict[str, object]:
    cfg = branch.branch_config or {}
    currency = str(cfg.get("currency_code") or "USD").strip().upper()[:3] or "USD"

    def _to_dec(raw: object, default: str = "0.00") -> Decimal:
        try:
            val = Decimal(str(raw))
            return val if val >= 0 else Decimal(default)
        except (InvalidOperation, TypeError, ValueError):
            return Decimal(default)

    tax_rate = float(_to_dec(cfg.get("tax_rate_percent", 0)))
    delivery_fee = f"{_to_dec(cfg.get('delivery_fee', '0.00')).quantize(Decimal('0.01')):.2f}"
    prep_raw = cfg.get("default_prep_time_minutes", 15)
    try:
        prep_minutes = max(0, int(prep_raw))
    except (TypeError, ValueError):
        prep_minutes = 15
    min_raw = cfg.get("min_order_amount")
    min_amount: str | None = None
    if min_raw is not None and str(min_raw).strip() != "":
        min_amount = f"{_to_dec(min_raw).quantize(Decimal('0.01')):.2f}"

    return {
        "currency_code": currency,
        "tax_rate_percent": tax_rate,
        "delivery_fee": delivery_fee,
        "default_prep_time_minutes": prep_minutes,
        "min_order_amount": min_amount,
    }


async def list_public_brands(
    db: AsyncSession,
    *,
    q: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    available_only: bool = False,
    order_type: str | None = None,
) -> list[PublicBrandSummary]:
    brands = list(
        (
            await db.execute(
                select(Brand)
                .join(Tenant, Tenant.id == Brand.tenant_id)
                .where(
                    Tenant.status == TenantStatus.ACTIVE,
                    Brand.is_active.is_(True),
                    Brand.is_public.is_(True),
                )
                .order_by(Brand.name.asc())
            )
        )
        .scalars()
        .all()
    )
    if not brands:
        return []

    brand_ids = [b.id for b in brands]
    active_branches = list(
        (
            await db.execute(
                select(Branch)
                .where(Branch.brand_id.in_(brand_ids), Branch.is_active.is_(True))
                .order_by(Branch.name.asc())
            )
        )
        .scalars()
        .all()
    )
    branches_by_brand: dict[UUID, list[Branch]] = {bid: [] for bid in brand_ids}
    for branch in active_branches:
        branches_by_brand[branch.brand_id].append(branch)

    q_norm = q.strip().lower() if q and q.strip() else None
    cuisine_norm = cuisine.strip().lower() if cuisine and cuisine.strip() else None
    city_norm = city.strip().lower() if city and city.strip() else None
    order_type_norm = order_type.strip().lower() if order_type and order_type.strip() else None

    results: list[PublicBrandSummary] = []
    for brand in brands:
        b_branches = branches_by_brand.get(brand.id, [])
        cuisines = list(brand.cuisine_types or [])
        ordering_count = sum(1 for br in b_branches if br.is_ordering_enabled)
        cities = sorted({br.city.strip() for br in b_branches if br.city and br.city.strip()})
        order_types: list[str] = []
        if any(br.supports_dine_in for br in b_branches):
            order_types.append("dine_in")
        if any(br.supports_takeaway for br in b_branches):
            order_types.append("takeaway")
        if any(br.supports_delivery for br in b_branches):
            order_types.append("delivery")

        if q_norm:
            haystack = " ".join([brand.name, brand.description or "", *cuisines]).lower()
            if q_norm not in haystack:
                continue
        if cuisine_norm:
            if not any(cuisine_norm in c.lower() for c in cuisines):
                continue
        if city_norm:
            city_match = any(
                city_norm in ((br.city or "") + " " + (br.state_region or "")).lower()
                for br in b_branches
            )
            if not city_match:
                continue
        if available_only and ordering_count == 0:
            continue
        if order_type_norm and order_type_norm not in order_types:
            continue

        results.append(
            PublicBrandSummary(
                id=brand.id,
                name=brand.name,
                slug=brand.slug,
                description=brand.description,
                logo_url=brand.logo_url,
                cuisine_types=cuisines,
                contact_email=brand.contact_email,
                contact_phone=brand.contact_phone,
                website_url=brand.website_url,
                active_branch_count=len(b_branches),
                ordering_branch_count=ordering_count,
                cities=cities,
                supported_order_types=order_types,
            )
        )
    return results


async def get_public_brand_detail(db: AsyncSession, brand_slug: str) -> PublicBrandDetailResponse:
    stmt = (
        select(Brand)
        .join(Tenant, Tenant.id == Brand.tenant_id)
        .where(
            Brand.slug == brand_slug.strip().lower(),
            Tenant.status == TenantStatus.ACTIVE,
            Brand.is_active.is_(True),
            Brand.is_public.is_(True),
        )
    )
    brand = (await db.execute(stmt)).scalar_one_or_none()
    if brand is None:
        raise NotFoundError("Brand not found", code="brand_not_found")

    branches = (
        (
            await db.execute(
                select(Branch)
                .where(
                    Branch.tenant_id == brand.tenant_id,
                    Branch.brand_id == brand.id,
                    Branch.is_active.is_(True),
                )
                .order_by(Branch.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return PublicBrandDetailResponse(
        id=brand.id,
        name=brand.name,
        slug=brand.slug,
        description=brand.description,
        logo_url=brand.logo_url,
        cuisine_types=list(brand.cuisine_types or []),
        contact_email=brand.contact_email,
        contact_phone=brand.contact_phone,
        website_url=brand.website_url,
        branches=[
            PublicBranchSummary(
                id=b.id,
                name=b.name,
                code=b.code,
                timezone=b.timezone,
                address_line=b.address_line,
                city=b.city,
                state_region=b.state_region,
                postal_code=b.postal_code,
                country_code=b.country_code,
                contact_phone=b.contact_phone,
                operating_hours=dict(b.operating_hours or {}),
                is_ordering_enabled=b.is_ordering_enabled,
                supports_dine_in=b.supports_dine_in,
                supports_takeaway=b.supports_takeaway,
                supports_delivery=b.supports_delivery,
                **_public_branch_pricing_fields(b),
            )
            for b in branches
        ],
    )


def build_branch_workspace_response(
    ctx: TenantContext,
    *,
    section: str,
    message: str,
) -> BranchWorkspaceResponse:
    assert ctx.branch is not None
    return BranchWorkspaceResponse(
        tenant_id=ctx.tenant.id,
        tenant_name=ctx.tenant.name,
        branch_id=ctx.branch.id,
        branch_name=ctx.branch.name,
        branch_code=ctx.branch.code,
        section=section,
        effective_roles=sorted(ctx.effective_roles, key=lambda r: r.value),
        allowed_sections=_compute_allowed_sections(ctx.effective_roles),
        message=message,
    )
