"""Comprehensive deterministic Kozhikode/Calicut demo environment seeder for RestroPilot."""

import hashlib
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.demo.catalog_data import OPTION_GROUPS, RESTAURANT_CATALOG, resolve_image_url
from app.demo.floor_blueprints import get_branch_floors
from app.modules.floor_plans.models import (
    DiningSection,
    DiningSectionType,
    DiningTable,
    Floor,
    FloorPlanVersion,
    FloorPlanVersionStatus,
    TableShape,
)
from app.modules.identity.models import RestaurantMembership, RestaurantRole, User
from app.modules.inventory.models import (
    BranchMenuItemInventory,
    InventoryAdjustment,
    InventoryAdjustmentReason,
)
from app.modules.menus.models import (
    BranchMenuItemOverride,
    MenuCategory,
    MenuItem,
    MenuOption,
    MenuOptionGroup,
    OptionGroupType,
)
from app.modules.onboarding.models import RestaurantApplication, RestaurantApplicationStatus
from app.modules.orders.models import (
    Order,
    OrderItem,
    OrderItemOption,
    OrderStatus,
    OrderStatusHistory,
    OrderType,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.payments.models import (
    PaymentProvider,
    PaymentTransaction,
    PaymentTransactionStatus,
)
from app.modules.qr_ordering.models import TableQrCode, TableSession, TableSessionStatus
from app.modules.reservations.models import (
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationTable,
)
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus

DEMO_PASSWORD = "DemoPass123!"
DEMO_TENANT_SLUG = "malabar-spice-pavilion"
DEMO_PROTECTED_SLUGS: frozenset[str] = frozenset(r["slug"] for r in RESTAURANT_CATALOG)

# Flagship Quick Demo Sign-In accounts (7 core roles)
DEMO_ACCOUNTS: list[dict[str, str]] = [
    {
        "role_label": "Platform Admin",
        "email": "admin@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Arjun Menon (Platform Admin)",
        "redirect": "/admin/applications",
    },
    {
        "role_label": "Restaurant Owner",
        "email": "owner@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Faisal Rahman (Owner)",
        "redirect": "/workspace",
    },
    {
        "role_label": "Branch Manager",
        "email": "manager@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Nisha Nair (Manager)",
        "redirect": "/workspace",
    },
    {
        "role_label": "Kitchen Staff",
        "email": "kitchen@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Chef Rajesh Kurup",
        "redirect": "/workspace",
    },
    {
        "role_label": "Waiter",
        "email": "waiter@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Ameen Shareef (Waiter)",
        "redirect": "/workspace",
    },
    {
        "role_label": "Cashier",
        "email": "cashier@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Meera Thomas (Cashier)",
        "redirect": "/workspace",
    },
    {
        "role_label": "Customer",
        "email": "customer@demo.restropilot.app",
        "password": DEMO_PASSWORD,
        "full_name": "Sneha Varma (Customer)",
        "redirect": "/",
    },
]

DEMO_OWNER_ACCOUNTS: list[dict[str, str]] = [
    {
        "role_label": r["brand_name"],
        "email": r["owner_email"],
        "password": DEMO_PASSWORD,
        "full_name": r["owner_name"],
        "redirect": "/workspace",
    }
    for r in RESTAURANT_CATALOG
]

DEMO_QR_TOKENS: dict[str, str] = {
    "MSP-T1": "demo_qr_msp_t1",
    "MSP-T2": "demo_qr_msp_t2",
    "MSP-T3": "demo_qr_msp_t3",
    "MSP-T4": "demo_qr_msp_t4",
    "TO-K1": "demo_qr_to_k1",
    "QAM-M1": "demo_qr_qam_m1",
    "KRB-C1": "demo_qr_krb_c1",
    "SSW-S1": "demo_qr_ssw_s1",
}

_DEMO_IMAGES_DIR = Path(__file__).resolve().parents[3] / "frontend" / "public" / "images" / "demo"

_KERALA_FIRST_NAMES = [
    "Aarav",
    "Diya",
    "Rohan",
    "Nandini",
    "Karthik",
    "Aishwarya",
    "Siddharth",
    "Malavika",
    "Adithya",
    "Revathi",
    "Nikhil",
    "Gopika",
    "Varun",
    "Keerthana",
    "Rishabh",
    "Aparna",
    "Shyam",
    "Haritha",
    "Jithin",
    "Sreelakshmi",
    "Akhil",
    "Parvathy",
    "Pranav",
    "Devika",
    "Sujith",
    "Anjali",
    "Naveen",
    "Athira",
    "Rahul",
    "Shruti",
    "Deepak",
]

_KERALA_LAST_NAMES = [
    "Nair",
    "Menon",
    "Pillai",
    "Kurup",
    "Varma",
    "Rahman",
    "Hameed",
    "Basheer",
    "Mathew",
    "Thomas",
    "Joseph",
    "Krishnan",
    "Rao",
    "Panicker",
    "Bhat",
    "Shenoy",
]


def _uid(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"restropilot-kozhikode-demo:{key}")


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _hours(open_t: str, close_t: str) -> dict[str, Any]:
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    return {d: {"is_open": True, "open_time": open_t, "close_time": close_t} for d in days}


def _safe_image_url(image_key: str, fallback_url: str) -> str:
    """Return local /images/... path only if file exists on disk; otherwise fallback."""
    url = resolve_image_url(image_key)
    if url.startswith("/images/demo/"):
        fname = url.split("/")[-1]
        if (_DEMO_IMAGES_DIR / fname).exists():
            return url
        return fallback_url
    return url


def _brand_fallback_url(slug: str) -> str:
    mapping = {
        "malabar-spice-pavilion": "/images/cedar-salmon.jpg",
        "tharavadu-oottupura": "/images/cedar-salmon.jpg",
        "qasr-al-mandi": "/images/wagyu-burger.jpg",
        "beypore-bay-kitchen": "/images/wagyu-burger.jpg",
        "kozhikode-roastery": "/images/harvest-bowl.svg",
        "spice-silk-wok": "/images/nori-ramen-cover.jpg",
    }
    return mapping.get(slug, "/images/cedar-salmon.jpg")


async def _truncate_all(db: AsyncSession) -> None:
    await db.execute(
        text(
            "TRUNCATE TABLE payment_webhook_events, payment_transactions, "
            "inventory_adjustments, branch_menu_item_inventory, "
            "order_status_history, order_item_options, order_items, orders, "
            "reservation_tables, table_sessions, table_qr_codes, reservations, "
            "floor_plan_versions, dining_tables, dining_sections, floors, "
            "branch_menu_option_overrides, branch_menu_item_overrides, "
            "menu_options, menu_option_groups, menu_items, menu_categories, "
            "staff_invitations, restaurant_applications, refresh_tokens, "
            "restaurant_memberships, branches, brands, tenants, users RESTART IDENTITY CASCADE"
        )
    )


async def seed_demo_environment(
    db: AsyncSession,
    *,
    reset: bool = False,
) -> dict[str, Any]:
    """Seed rich, deterministic Kozhikode/Calicut multi-restaurant demo data."""
    settings = get_settings()
    if reset:
        if settings.app_env == "production":
            raise RuntimeError("Demo database reset is forbidden when APP_ENV=production.")
        if not settings.demo_mode and settings.app_env != "test":
            raise RuntimeError("Demo reset requires DEMO_MODE=true (or APP_ENV=test).")
        await _truncate_all(db)
        await db.commit()

    existing_tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == DEMO_TENANT_SLUG))
    ).scalar_one_or_none()
    if existing_tenant is not None and not reset:
        return {
            "status": "already_seeded",
            "tenant_id": str(existing_tenant.id),
            "accounts": len(DEMO_ACCOUNTS),
        }

    pw_hash = hash_password(DEMO_PASSWORD)
    now = datetime.now(UTC)
    today = now.date()

    # ------------------------------------------------------------------
    # 1. Users (1 Admin, 6 Owners, 12 Managers, 16 Kitchen, 16 Waiters,
    #    10 Cashiers, 32 Customers = 93 total accounts)
    # ------------------------------------------------------------------
    user_map: dict[str, User] = {}

    def _add_user(
        key: str, email: str, full_name: str, phone: str, *, is_admin: bool = False
    ) -> User:
        u = User(
            id=_uid(f"user:{key}"),
            email=email,
            password_hash=pw_hash,
            full_name=full_name,
            phone=phone,
            is_active=True,
            is_platform_admin=is_admin,
        )
        db.add(u)
        user_map[key] = u
        return u

    admin_user = _add_user(
        "admin",
        "admin@demo.restropilot.app",
        "Arjun Menon (Platform Admin)",
        "+91-94470-00001",
        is_admin=True,
    )

    owners: dict[str, User] = {}
    for idx, spec in enumerate(RESTAURANT_CATALOG):
        owners[spec["slug"]] = _add_user(
            f"owner:{spec['slug']}",
            spec["owner_email"],
            spec["owner_name"],
            f"+91-94470-1000{idx + 1}",
        )

    managers: list[User] = []
    for i in range(12):
        email = "manager@demo.restropilot.app" if i == 0 else f"manager{i + 1}@demo.restropilot.app"
        fname = (
            "Nisha Nair (Manager)"
            if i == 0
            else f"{_KERALA_FIRST_NAMES[i]} {_KERALA_LAST_NAMES[i % 16]} (Manager)"
        )
        managers.append(_add_user(f"manager:{i}", email, fname, f"+91-94470-200{i + 1:02d}"))

    kitchen_staff: list[User] = []
    for i in range(16):
        email = "kitchen@demo.restropilot.app" if i == 0 else f"kitchen{i + 1}@demo.restropilot.app"
        fname = (
            "Chef Rajesh Kurup"
            if i == 0
            else f"Chef {_KERALA_FIRST_NAMES[(i + 5) % 31]} {_KERALA_LAST_NAMES[(i + 3) % 16]}"
        )
        kitchen_staff.append(_add_user(f"kitchen:{i}", email, fname, f"+91-94470-300{i + 1:02d}"))

    waiters: list[User] = []
    for i in range(16):
        email = "waiter@demo.restropilot.app" if i == 0 else f"waiter{i + 1}@demo.restropilot.app"
        fname = (
            "Ameen Shareef (Waiter)"
            if i == 0
            else f"{_KERALA_FIRST_NAMES[(i + 10) % 31]} {_KERALA_LAST_NAMES[(i + 6) % 16]} (Waiter)"
        )
        waiters.append(_add_user(f"waiter:{i}", email, fname, f"+91-94470-400{i + 1:02d}"))

    cashiers: list[User] = []
    for i in range(10):
        email = "cashier@demo.restropilot.app" if i == 0 else f"cashier{i + 1}@demo.restropilot.app"
        kname = f"{_KERALA_FIRST_NAMES[(i + 15) % 31]} {_KERALA_LAST_NAMES[(i + 9) % 16]}"
        fname = "Meera Thomas (Cashier)" if i == 0 else f"{kname} (Cashier)"
        cashiers.append(_add_user(f"cashier:{i}", email, fname, f"+91-94470-500{i + 1:02d}"))

    customers: list[User] = []
    for i in range(32):
        email = (
            "customer@demo.restropilot.app" if i == 0 else f"customer{i + 1}@demo.restropilot.app"
        )
        fname = (
            "Sneha Varma"
            if i == 0
            else f"{_KERALA_FIRST_NAMES[i - 1]} {_KERALA_LAST_NAMES[(i * 3) % 16]}"
        )
        customers.append(_add_user(f"customer:{i}", email, fname, f"+91-98470-600{i + 1:02d}"))

    await db.flush()

    # ------------------------------------------------------------------
    # 2. Tenants, Brands, Branches, Applications, Memberships, Menus,
    #    Floor Plans & QR Codes
    # ------------------------------------------------------------------
    counts = {
        "brands": 0,
        "branches": 0,
        "menu_items": 0,
        "floors": 0,
        "tables": 0,
        "qr_codes": 0,
        "reservations": 0,
        "orders": 0,
        "inventory_items": 0,
    }

    primary_tenant_id: UUID | None = None
    primary_branch_id: UUID | None = None

    branch_records: list[dict[str, Any]] = []
    branch_counter = 0

    for spec in RESTAURANT_CATALOG:
        slug = spec["slug"]
        owner = owners[slug]
        tenant = Tenant(
            id=_uid(f"tenant:{slug}"),
            name=spec["tenant_name"],
            slug=slug,
            status=TenantStatus.ACTIVE,
        )
        db.add(tenant)
        await db.flush()
        if slug == DEMO_TENANT_SLUG:
            primary_tenant_id = tenant.id

        fallback_cover = _brand_fallback_url(slug)
        cover_url = _safe_image_url(spec["cover_key"], fallback_cover)

        brand = Brand(
            id=_uid(f"brand:{slug}"),
            tenant_id=tenant.id,
            name=spec["brand_name"],
            slug=slug,
            description=spec["description"],
            logo_url=cover_url,
            cuisine_types=spec["cuisines"],
            contact_email=spec["email"],
            contact_phone=spec["phone"],
            is_public=True,
            is_active=True,
        )
        db.add(brand)
        await db.flush()
        counts["brands"] += 1

        # Owner membership (tenant-wide)
        db.add(
            RestaurantMembership(
                id=_uid(f"mem:owner:{slug}"),
                user_id=owner.id,
                tenant_id=tenant.id,
                branch_id=None,
                role=RestaurantRole.OWNER,
                is_active=True,
            )
        )

        # Approved onboarding application
        db.add(
            RestaurantApplication(
                id=_uid(f"app:{slug}"),
                applicant_user_id=owner.id,
                business_name=spec["tenant_name"],
                business_slug=slug,
                brand_name=spec["brand_name"],
                branch_name=spec["branches"][0]["name"],
                branch_code=spec["branches"][0]["code"],
                timezone="Asia/Kolkata",
                city="Kozhikode",
                country_code="IN",
                status=RestaurantApplicationStatus.APPROVED,
                reviewed_by_user_id=admin_user.id,
                reviewed_at=now - timedelta(days=20),
                review_notes="Approved Kozhikode demo partner",
                tenant_id=tenant.id,
            )
        )

        # Branches
        tenant_branches: list[Branch] = []
        for b_idx, bspec in enumerate(spec["branches"]):
            branch = Branch(
                id=_uid(f"branch:{bspec['code']}"),
                tenant_id=tenant.id,
                brand_id=brand.id,
                name=bspec["name"],
                code=bspec["code"],
                timezone="Asia/Kolkata",
                address_line=bspec["address"],
                city=bspec["city"],
                state_region="Kerala",
                postal_code=bspec["postal"],
                country_code="IN",
                contact_phone=bspec["phone"],
                operating_hours=_hours(bspec["open"], bspec["close"]),
                is_ordering_enabled=True,
                supports_dine_in=bspec["supports_dine_in"],
                supports_takeaway=bspec["supports_takeaway"],
                supports_delivery=bspec["supports_delivery"],
                branch_config={
                    "currency_code": "INR",
                    "tax_rate_percent": 5.0,
                    "delivery_fee": bspec["delivery_fee"],
                    "min_order_amount": bspec["min_order"],
                    "default_prep_time_minutes": 18,
                    "reservation_duration_minutes": 90,
                    "reservation_buffer_minutes": 15,
                    "reservation_slot_interval_minutes": 30,
                    "max_party_size": 12,
                },
                is_active=True,
            )
            db.add(branch)
            await db.flush()
            tenant_branches.append(branch)
            counts["branches"] += 1
            if bspec["code"] == "MSP-BCH":
                primary_branch_id = branch.id

            # Staff memberships distributed realistically across all 12 branches
            mgr = managers[branch_counter % len(managers)]
            db.add(
                RestaurantMembership(
                    id=_uid(f"mem:mgr:{bspec['code']}"),
                    user_id=mgr.id,
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    role=RestaurantRole.MANAGER,
                    is_active=True,
                )
            )
            # Multi-branch manager access for flagship brands
            if b_idx == 1 and slug in ("malabar-spice-pavilion", "qasr-al-mandi"):
                flagship_mgr = managers[branch_counter - 1]
                db.add(
                    RestaurantMembership(
                        id=_uid(f"mem:mgr_multi:{bspec['code']}"),
                        user_id=flagship_mgr.id,
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        role=RestaurantRole.MANAGER,
                        is_active=True,
                    )
                )

            k_staff = kitchen_staff[branch_counter % len(kitchen_staff)]
            db.add(
                RestaurantMembership(
                    id=_uid(f"mem:kit:{bspec['code']}"),
                    user_id=k_staff.id,
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    role=RestaurantRole.KITCHEN_STAFF,
                    is_active=True,
                )
            )
            # Extra kitchen staff on first 4 branches so all 16 get active memberships
            if branch_counter < 4:
                db.add(
                    RestaurantMembership(
                        id=_uid(f"mem:kit2:{bspec['code']}"),
                        user_id=kitchen_staff[12 + branch_counter].id,
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        role=RestaurantRole.KITCHEN_STAFF,
                        is_active=True,
                    )
                )

            w_staff = waiters[branch_counter % len(waiters)]
            db.add(
                RestaurantMembership(
                    id=_uid(f"mem:wait:{bspec['code']}"),
                    user_id=w_staff.id,
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    role=RestaurantRole.WAITER,
                    is_active=True,
                )
            )
            if branch_counter < 4:
                db.add(
                    RestaurantMembership(
                        id=_uid(f"mem:wait2:{bspec['code']}"),
                        user_id=waiters[12 + branch_counter].id,
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        role=RestaurantRole.WAITER,
                        is_active=True,
                    )
                )

            c_staff = cashiers[branch_counter % len(cashiers)]
            db.add(
                RestaurantMembership(
                    id=_uid(f"mem:cash:{bspec['code']}"),
                    user_id=c_staff.id,
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    role=RestaurantRole.CASHIER,
                    is_active=True,
                )
            )

            branch_records.append(
                {
                    "slug": slug,
                    "tenant": tenant,
                    "brand": brand,
                    "branch": branch,
                    "owner": owner,
                    "manager": mgr,
                    "cashier": c_staff,
                    "waiter": w_staff,
                    "items": [],
                    "tables": {},
                    "qrs": {},
                    "b_idx": b_idx,
                }
            )
            branch_counter += 1

        await db.flush()

        # Categories & Menu Items
        brand_items: list[tuple[MenuItem, Decimal, MenuOption | None, str | None]] = []
        for c_idx, (cat_name, cat_desc, item_rows) in enumerate(spec["categories"]):
            cat = MenuCategory(
                id=_uid(f"cat:{slug}:{c_idx}"),
                tenant_id=tenant.id,
                brand_id=brand.id,
                name=cat_name,
                description=cat_desc,
                sort_order=c_idx,
                is_visible=True,
            )
            db.add(cat)
            await db.flush()

            for i_idx, (iname, idesc, iprice, iprep, img_key, labels, opt_keys) in enumerate(
                item_rows
            ):
                price_dec = Decimal(iprice)
                img_url = _safe_image_url(img_key, cover_url)
                item = MenuItem(
                    id=_uid(f"item:{slug}:{c_idx}:{i_idx}"),
                    tenant_id=tenant.id,
                    brand_id=brand.id,
                    category_id=cat.id,
                    name=iname,
                    description=idesc,
                    image_urls=[img_url],
                    base_price=price_dec,
                    prep_time_minutes=iprep,
                    dietary_labels=labels,
                    is_available=True,
                    sort_order=i_idx,
                )
                db.add(item)
                await db.flush()
                counts["menu_items"] += 1

                first_addon: MenuOption | None = None
                first_addon_grp: str | None = None
                for g_idx, gkey in enumerate(opt_keys):
                    gspec = OPTION_GROUPS[gkey]
                    grp = MenuOptionGroup(
                        id=_uid(f"optgrp:{slug}:{c_idx}:{i_idx}:{gkey}"),
                        tenant_id=tenant.id,
                        brand_id=brand.id,
                        menu_item_id=item.id,
                        name=gspec["name"],
                        group_type=(
                            OptionGroupType.VARIANT
                            if gspec["group_type"] == "variant"
                            else OptionGroupType.ADDON
                        ),
                        is_required=gspec["is_required"],
                        min_selections=gspec["min_selections"],
                        max_selections=gspec["max_selections"],
                        sort_order=g_idx,
                    )
                    db.add(grp)
                    await db.flush()
                    for o_idx, (oname, oprice) in enumerate(gspec["options"]):
                        opt = MenuOption(
                            id=_uid(f"opt:{slug}:{c_idx}:{i_idx}:{gkey}:{o_idx}"),
                            tenant_id=tenant.id,
                            brand_id=brand.id,
                            option_group_id=grp.id,
                            name=oname,
                            price_adjustment=Decimal(oprice),
                            is_available=True,
                            sort_order=o_idx,
                        )
                        db.add(opt)
                        if gspec["group_type"] == "addon" and first_addon is None and o_idx == 0:
                            first_addon = opt
                            first_addon_grp = gspec["name"]

                brand_items.append((item, price_dec, first_addon, first_addon_grp))

        # Attach items to branch records + subtle secondary-branch price overrides
        for rec in branch_records:
            if rec["slug"] == slug:
                rec["items"] = brand_items
                if rec["b_idx"] == 1 and brand_items:
                    ov_item, ov_price, _, _ = brand_items[0]
                    db.add(
                        BranchMenuItemOverride(
                            id=_uid(f"ov:{rec['branch'].code}:price"),
                            tenant_id=tenant.id,
                            brand_id=brand.id,
                            branch_id=rec["branch"].id,
                            menu_item_id=ov_item.id,
                            price_override=(ov_price + Decimal("15.00")).quantize(Decimal("0.01")),
                            updated_by_user_id=owner.id,
                        )
                    )

        # Floor Plans, Sections, Tables, Published v1 & Active QR Codes per Branch
        for rec in branch_records:
            if rec["slug"] != slug:
                continue
            branch = rec["branch"]
            bcode = branch.code
            floor_specs = get_branch_floors(bcode)
            snap_floors: list[dict[str, Any]] = []
            snap_sections: list[dict[str, Any]] = []
            snap_tables: list[dict[str, Any]] = []
            snap_elements: list[dict[str, Any]] = []

            for f_idx, fspec in enumerate(floor_specs):
                floor = Floor(
                    id=_uid(f"floor:{bcode}:{f_idx}"),
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    name=fspec["name"],
                    width=int(fspec["width"]),
                    height=int(fspec["height"]),
                    canvas_settings={"grid_size": 20, "show_grid": True},
                    display_order=f_idx,
                )
                db.add(floor)
                await db.flush()
                counts["floors"] += 1
                snap_floors.append(
                    {
                        "id": str(floor.id),
                        "name": floor.name,
                        "width": floor.width,
                        "height": floor.height,
                        "canvas_settings": floor.canvas_settings,
                        "display_order": f_idx,
                        "is_active": True,
                    }
                )

                sec_map: dict[str, DiningSection] = {}
                for s_idx, sspec in enumerate(fspec["sections"]):
                    sec = DiningSection(
                        id=_uid(f"sec:{bcode}:{f_idx}:{s_idx}"),
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        floor_id=floor.id,
                        name=sspec["name"],
                        section_type=DiningSectionType(sspec["section_type"]),
                        pos_x=sspec["pos_x"],
                        pos_y=sspec["pos_y"],
                        width=sspec["width"],
                        height=sspec["height"],
                        visual_props=sspec["visual_props"],
                    )
                    db.add(sec)
                    await db.flush()
                    sec_map[sspec["key"]] = sec
                    snap_sections.append(
                        {
                            "id": str(sec.id),
                            "floor_id": str(floor.id),
                            "name": sec.name,
                            "section_type": sspec["section_type"],
                            "pos_x": sec.pos_x,
                            "pos_y": sec.pos_y,
                            "width": sec.width,
                            "height": sec.height,
                            "visual_props": sec.visual_props,
                            "is_active": True,
                        }
                    )

                for e_idx, espec in enumerate(fspec["elements"]):
                    snap_elements.append(
                        {
                            "id": str(_uid(f"el:{bcode}:{f_idx}:{e_idx}")),
                            "floor_id": str(floor.id),
                            "element_type": espec["element_type"],
                            "label": espec["label"],
                            "pos_x": espec["pos_x"],
                            "pos_y": espec["pos_y"],
                            "width": espec["width"],
                            "height": espec["height"],
                            "rotation": espec["rotation"],
                            "visual_props": {},
                        }
                    )

                for tspec in fspec["tables"]:
                    tnum = tspec["table_number"]
                    sec_obj = sec_map.get(tspec["section_key"])
                    tbl = DiningTable(
                        id=_uid(f"tbl:{bcode}:{tnum}"),
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        floor_id=floor.id,
                        section_id=sec_obj.id if sec_obj else None,
                        table_number=tnum,
                        capacity=tspec["capacity"],
                        shape=TableShape(tspec["shape"]),
                        pos_x=tspec["pos_x"],
                        pos_y=tspec["pos_y"],
                        width=tspec["width"],
                        height=tspec["height"],
                        rotation=tspec["rotation"],
                        description=tspec["description"] or None,
                    )
                    db.add(tbl)
                    await db.flush()
                    rec["tables"][tnum] = tbl
                    counts["tables"] += 1
                    snap_tables.append(
                        {
                            "id": str(tbl.id),
                            "floor_id": str(floor.id),
                            "section_id": str(tbl.section_id) if tbl.section_id else None,
                            "table_number": tnum,
                            "capacity": tbl.capacity,
                            "shape": tbl.shape.value,
                            "pos_x": tbl.pos_x,
                            "pos_y": tbl.pos_y,
                            "width": tbl.width,
                            "height": tbl.height,
                            "rotation": tbl.rotation,
                            "description": tbl.description,
                            "visual_props": {},
                            "is_active": True,
                        }
                    )

                    # Memorable QR tokens only on each brand's flagship branch
                    memorable_key = f"{bcode.split('-')[0]}-{tnum}" if rec["b_idx"] == 0 else ""
                    raw_tok = DEMO_QR_TOKENS.get(
                        memorable_key, f"demo_qr_{bcode.lower().replace('-', '_')}_{tnum.lower()}"
                    )
                    qr = TableQrCode(
                        id=_uid(f"qr:{bcode}:{tnum}"),
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        table_id=tbl.id,
                        token=raw_tok,
                        token_hash=_sha256(raw_tok),
                        is_active=True,
                        created_by_user_id=owner.id,
                    )
                    db.add(qr)
                    rec["qrs"][tnum] = qr
                    counts["qr_codes"] += 1

            snapshot = {
                "floors": snap_floors,
                "sections": snap_sections,
                "tables": snap_tables,
                "elements": snap_elements,
            }
            db.add(
                FloorPlanVersion(
                    id=_uid(f"fpv:{bcode}:v1"),
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    version_number=1,
                    status=FloorPlanVersionStatus.PUBLISHED,
                    is_active_published=True,
                    edit_revision=2,
                    title=f"{branch.name} — Published Layout",
                    layout_snapshot=snapshot,
                    created_by_user_id=owner.id,
                    published_by_user_id=owner.id,
                    published_at=now - timedelta(days=14),
                )
            )
            if rec["b_idx"] == 0:
                db.add(
                    FloorPlanVersion(
                        id=_uid(f"fpv:{bcode}:v2_draft"),
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        version_number=2,
                        status=FloorPlanVersionStatus.DRAFT,
                        is_active_published=False,
                        edit_revision=1,
                        title="Seasonal Seating Draft",
                        layout_snapshot=snapshot,
                        created_by_user_id=owner.id,
                    )
                )

    # Pending Restaurant Application for Platform Admin QA
    db.add(
        RestaurantApplication(
            id=_uid("app:pending:kallai"),
            applicant_user_id=customers[1].id,
            business_name="Kallai River Kitchen",
            business_slug="kallai-river-kitchen",
            brand_name="Kallai River Kitchen",
            branch_name="Kallai Wharf",
            branch_code="KRK-01",
            timezone="Asia/Kolkata",
            city="Kozhikode",
            country_code="IN",
            contact_phone="+91-495-230-9900",
            notes="Riverside heritage seafood grill preparing to launch in Kozhikode.",
            status=RestaurantApplicationStatus.PENDING,
        )
    )

    await db.flush()

    # ------------------------------------------------------------------
    # 3. Branch Inventory (6 items tracked per branch: healthy, low, OOS)
    # ------------------------------------------------------------------
    unit_choices = ["plates", "portions", "bowls", "pieces", "cups", "platters"]
    for b_idx, rec in enumerate(branch_records):
        items = rec["items"]
        tracked_slice = items[:6]
        for idx, (item_obj, _price, _, _) in enumerate(tracked_slice):
            if idx == 1:
                qty, thr = 3, 6  # low stock
            elif idx == 5 and b_idx % 2 == 0:
                qty, thr = 0, 5  # out of stock + auto-disabled
            else:
                qty, thr = 28 + (idx * 7), 8
            inv = BranchMenuItemInventory(
                id=_uid(f"inv:{rec['branch'].code}:{item_obj.id}"),
                tenant_id=rec["tenant"].id,
                brand_id=rec["brand"].id,
                branch_id=rec["branch"].id,
                menu_item_id=item_obj.id,
                is_tracked=True,
                quantity_on_hand=qty,
                low_stock_threshold=thr,
                unit=unit_choices[(idx + b_idx) % len(unit_choices)],
                auto_disable_on_zero=True,
                updated_by_user_id=rec["owner"].id,
            )
            db.add(inv)
            await db.flush()
            counts["inventory_items"] += 1

            opening = qty + 12
            db.add(
                InventoryAdjustment(
                    id=_uid(f"invadj:{rec['branch'].code}:{idx}:init"),
                    tenant_id=rec["tenant"].id,
                    branch_id=rec["branch"].id,
                    inventory_id=inv.id,
                    menu_item_id=item_obj.id,
                    reason=InventoryAdjustmentReason.INITIAL_SETUP,
                    quantity_delta=opening,
                    quantity_before=0,
                    quantity_after=opening,
                    note="Opening stock setup",
                    performed_by_user_id=rec["owner"].id,
                    performed_by_name_snapshot=rec["owner"].full_name,
                    created_at=now - timedelta(days=10),
                )
            )
            db.add(
                InventoryAdjustment(
                    id=_uid(f"invadj:{rec['branch'].code}:{idx}:use"),
                    tenant_id=rec["tenant"].id,
                    branch_id=rec["branch"].id,
                    inventory_id=inv.id,
                    menu_item_id=item_obj.id,
                    reason=InventoryAdjustmentReason.ORDER_DEDUCTION,
                    quantity_delta=-12,
                    quantity_before=opening,
                    quantity_after=qty,
                    note="Recent kitchen sales consumption",
                    performed_by_user_id=None,
                    performed_by_name_snapshot="Kitchen POS",
                    created_at=now - timedelta(hours=6),
                )
            )
            if qty == 0:
                db.add(
                    BranchMenuItemOverride(
                        id=_uid(f"ov:oos:{rec['branch'].code}:{item_obj.id}"),
                        tenant_id=rec["tenant"].id,
                        brand_id=rec["brand"].id,
                        branch_id=rec["branch"].id,
                        menu_item_id=item_obj.id,
                        is_available_override=False,
                        updated_by_user_id=rec["owner"].id,
                    )
                )

    # ------------------------------------------------------------------
    # 4. Reservations (36 realistic across all statuses & branches)
    # ------------------------------------------------------------------
    res_statuses = [
        ReservationStatus.CONFIRMED,
        ReservationStatus.PENDING,
        ReservationStatus.SEATED,
        ReservationStatus.COMPLETED,
        ReservationStatus.CANCELLED,
        ReservationStatus.NO_SHOW,
    ]
    res_seq = 1
    for b_idx, rec in enumerate(branch_records):
        table_keys = list(rec["tables"].keys())
        for r_i in range(3):
            st = res_statuses[(b_idx + r_i) % len(res_statuses)]
            cust = customers[(b_idx * 2 + r_i) % len(customers)]
            if st == ReservationStatus.SEATED:
                start_dt = (now - timedelta(minutes=25)).replace(second=0, microsecond=0)
            elif st == ReservationStatus.CONFIRMED:
                start_dt = (now + timedelta(minutes=50 + r_i * 30)).replace(second=0, microsecond=0)
            elif st == ReservationStatus.PENDING:
                start_dt = datetime.combine(today + timedelta(days=1), time(19, 0), tzinfo=UTC)
            else:
                start_dt = datetime.combine(
                    today - timedelta(days=1 + r_i), time(20, 0), tzinfo=UTC
                )
            end_dt = start_dt + timedelta(minutes=90)
            tbl = rec["tables"][table_keys[(r_i + 2) % len(table_keys)]]
            res = Reservation(
                id=_uid(f"res:{rec['branch'].code}:{r_i}"),
                tenant_id=rec["tenant"].id,
                brand_id=rec["brand"].id,
                branch_id=rec["branch"].id,
                customer_user_id=cust.id,
                reference_code=f"RES-CLT-{1000 + res_seq}",
                source=ReservationSource.CUSTOMER if r_i % 2 == 0 else ReservationSource.STAFF,
                status=st,
                reservation_date=start_dt.date(),
                start_time=start_dt.time(),
                end_time=end_dt.time(),
                starts_at=start_dt,
                ends_at=end_dt,
                party_size=min(tbl.capacity, 2 + ((b_idx + r_i) % 5)),
                customer_name=cust.full_name,
                customer_email=cust.email,
                customer_phone=cust.phone or "+91-98470-00000",
                special_requests=(
                    "Window seat for family dinner" if r_i == 0 else "Birthday dessert plate"
                ),
                brand_name_snapshot=rec["brand"].name,
                branch_name_snapshot=rec["branch"].name,
                confirmed_at=(
                    now - timedelta(hours=4)
                    if st
                    in (
                        ReservationStatus.CONFIRMED,
                        ReservationStatus.SEATED,
                        ReservationStatus.COMPLETED,
                    )
                    else None
                ),
                last_modified_by_user_id=rec["manager"].id,
                last_modified_by_name_snapshot=rec["manager"].full_name,
            )
            db.add(res)
            await db.flush()
            db.add(
                ReservationTable(
                    id=_uid(f"restbl:{rec['branch'].code}:{r_i}"),
                    tenant_id=rec["tenant"].id,
                    branch_id=rec["branch"].id,
                    reservation_id=res.id,
                    table_id=tbl.id,
                    table_number_snapshot=tbl.table_number,
                    table_capacity_snapshot=tbl.capacity,
                )
            )
            counts["reservations"] += 1
            res_seq += 1

    # ------------------------------------------------------------------
    # 5. Open Table Sessions & 120+ Orders + PaymentTransactions
    # ------------------------------------------------------------------
    order_seq = 1

    def _add_order(
        rec: dict[str, Any],
        key: str,
        *,
        order_type: OrderType,
        status: OrderStatus,
        pay_method: PaymentMethod,
        pay_status: PaymentStatus,
        item_tuple: tuple[MenuItem, Decimal, MenuOption | None, str | None],
        qty: int,
        created_at: datetime,
        customer: User | None = None,
        is_guest: bool = False,
        guest_name: str | None = None,
        table: DiningTable | None = None,
        table_session_id: UUID | None = None,
        add_second_item: bool = False,
    ) -> Order:
        nonlocal order_seq
        item_obj, unit_price, opt_obj, opt_grp_name = item_tuple
        use_opt = opt_obj is not None
        opts_total = opt_obj.price_adjustment if use_opt and opt_obj else Decimal("0.00")
        eff_unit = unit_price + opts_total
        line1 = (eff_unit * qty).quantize(Decimal("0.01"))
        second_tuple = rec["items"][-1] if add_second_item and len(rec["items"]) > 1 else None
        line2 = second_tuple[1] if second_tuple else Decimal("0.00")
        subtotal = (line1 + line2).quantize(Decimal("0.01"))
        tax = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
        del_fee = Decimal("40.00") if order_type == OrderType.DELIVERY else Decimal("0.00")
        total = subtotal + tax + del_fee

        order = Order(
            id=_uid(f"ord:{key}"),
            tenant_id=rec["tenant"].id,
            brand_id=rec["brand"].id,
            branch_id=rec["branch"].id,
            customer_user_id=None if is_guest else (customer.id if customer else customers[0].id),
            is_guest_order=is_guest,
            guest_name=guest_name if is_guest else None,
            order_number=f"RP-CLT-{2000 + order_seq}",
            order_type=order_type,
            status=status,
            version=1,
            status_updated_at=created_at,
            payment_method=pay_method,
            payment_status=pay_status,
            paid_at=created_at
            if pay_status in (PaymentStatus.PAID, PaymentStatus.REFUNDED)
            else None,
            paid_by_user_id=(
                rec["cashier"].id
                if pay_status == PaymentStatus.PAID and pay_method != PaymentMethod.PENDING_ONLINE
                else None
            ),
            currency_code="INR",
            subtotal=subtotal,
            tax_rate_percent=Decimal("5.00"),
            tax_amount=tax,
            delivery_fee=del_fee,
            discount_amount=Decimal("0.00"),
            total_amount=total,
            brand_name_snapshot=rec["brand"].name,
            branch_name_snapshot=rec["branch"].name,
            branch_code_snapshot=rec["branch"].code,
            table_id=table.id if table else None,
            table_label=table.table_number if table else None,
            table_session_id=table_session_id,
            dine_in_info=(
                {"table_label": table.table_number, "via_qr": bool(table_session_id)}
                if table and order_type == OrderType.DINE_IN
                else {}
            ),
            created_at=created_at,
            updated_at=created_at,
        )
        db.add(order)

        oi1 = OrderItem(
            id=_uid(f"oi1:{key}"),
            tenant_id=rec["tenant"].id,
            order_id=order.id,
            menu_item_id=item_obj.id,
            item_name_snapshot=item_obj.name,
            item_description_snapshot=item_obj.description,
            item_version_snapshot=1,
            base_unit_price_snapshot=unit_price,
            options_total_snapshot=opts_total,
            unit_price_snapshot=eff_unit,
            quantity=qty,
            line_total=line1,
            created_at=created_at,
        )
        db.add(oi1)
        if use_opt and opt_obj and opt_grp_name:
            db.add(
                OrderItemOption(
                    id=_uid(f"oio:{key}"),
                    tenant_id=rec["tenant"].id,
                    order_item_id=oi1.id,
                    menu_option_id=opt_obj.id,
                    group_name_snapshot=opt_grp_name,
                    group_type_snapshot=OptionGroupType.ADDON,
                    option_name_snapshot=opt_obj.name,
                    price_adjustment_snapshot=opt_obj.price_adjustment,
                    created_at=created_at,
                )
            )
        if second_tuple:
            db.add(
                OrderItem(
                    id=_uid(f"oi2:{key}"),
                    tenant_id=rec["tenant"].id,
                    order_id=order.id,
                    menu_item_id=second_tuple[0].id,
                    item_name_snapshot=second_tuple[0].name,
                    item_description_snapshot=second_tuple[0].description,
                    item_version_snapshot=1,
                    base_unit_price_snapshot=second_tuple[1],
                    options_total_snapshot=Decimal("0.00"),
                    unit_price_snapshot=second_tuple[1],
                    quantity=1,
                    line_total=line2,
                    created_at=created_at,
                )
            )

        actor_name = guest_name or (customer.full_name if customer else "Table Guest")
        db.add(
            OrderStatusHistory(
                id=_uid(f"osh:{key}"),
                tenant_id=rec["tenant"].id,
                order_id=order.id,
                from_status=None,
                to_status=status,
                changed_by_user_id=None if is_guest else (customer.id if customer else None),
                changed_by_name_snapshot=actor_name,
                changed_by_role="guest" if is_guest else "customer",
                note="Guest QR table order" if is_guest else "Demo seeded order",
                created_at=created_at,
            )
        )

        # Matching PaymentTransaction records for financial integrity
        if pay_status in (PaymentStatus.PAID, PaymentStatus.FAILED, PaymentStatus.REFUNDED):
            tx_status = (
                PaymentTransactionStatus.CAPTURED
                if pay_status == PaymentStatus.PAID
                else PaymentTransactionStatus.FAILED
                if pay_status == PaymentStatus.FAILED
                else PaymentTransactionStatus.REFUNDED
            )
            db.add(
                PaymentTransaction(
                    id=_uid(f"ptx:{key}"),
                    tenant_id=rec["tenant"].id,
                    branch_id=rec["branch"].id,
                    order_id=order.id,
                    customer_user_id=None if is_guest else (customer.id if customer else None),
                    provider=(
                        PaymentProvider.RAZORPAY
                        if pay_method == PaymentMethod.PENDING_ONLINE
                        else PaymentProvider.MANUAL
                    ),
                    payment_method=pay_method,
                    status=tx_status,
                    amount=total,
                    currency_code="INR",
                    refunded_amount=total
                    if pay_status == PaymentStatus.REFUNDED
                    else Decimal("0.00"),
                    refund_status="processed" if pay_status == PaymentStatus.REFUNDED else None,
                    provider_order_id=(
                        f"order_clt_{key}" if pay_method == PaymentMethod.PENDING_ONLINE else None
                    ),
                    provider_payment_id=(
                        f"pay_clt_{key}" if pay_method == PaymentMethod.PENDING_ONLINE else None
                    ),
                    failure_reason="Simulated UPI timeout"
                    if pay_status == PaymentStatus.FAILED
                    else None,
                    verified_at=created_at if pay_status == PaymentStatus.PAID else None,
                    created_at=created_at,
                )
            )
        counts["orders"] += 1
        order_seq += 1
        return order

    for b_idx, rec in enumerate(branch_records):
        items = rec["items"]
        tkeys = list(rec["tables"].keys())
        first_tbl_key = tkeys[0]
        second_tbl_key = tkeys[1] if len(tkeys) > 1 else tkeys[0]
        third_tbl_key = tkeys[2] if len(tkeys) > 2 else tkeys[0]

        # Open QR Table Session with active Guest QR order (drives occupied table state)
        sess_raw = f"demo_sess_{rec['branch'].code.lower()}_open"
        sess = TableSession(
            id=_uid(f"sess:{rec['branch'].code}:open"),
            tenant_id=rec["tenant"].id,
            branch_id=rec["branch"].id,
            table_id=rec["tables"][second_tbl_key].id,
            table_number_snapshot=second_tbl_key,
            qr_code_id=rec["qrs"][second_tbl_key].id,
            session_token=sess_raw,
            session_token_hash=_sha256(sess_raw),
            status=TableSessionStatus.OPEN,
            guest_count=3,
            opened_at=now - timedelta(minutes=22),
            expires_at=now + timedelta(hours=5),
        )
        db.add(sess)
        await db.flush()

        # 3 Active Today Orders (KDS Incoming / Preparing / Ready)
        _add_order(
            rec,
            f"{rec['branch'].code}:live_guest",
            order_type=OrderType.DINE_IN,
            status=OrderStatus.PLACED,
            pay_method=PaymentMethod.PAY_AT_COUNTER,
            pay_status=PaymentStatus.PAY_AT_COUNTER,
            item_tuple=items[0],
            qty=2,
            created_at=now - timedelta(minutes=6 + b_idx),
            is_guest=True,
            guest_name=f"Table {second_tbl_key} Family",
            table=rec["tables"][second_tbl_key],
            table_session_id=sess.id,
            add_second_item=True,
        )
        _add_order(
            rec,
            f"{rec['branch'].code}:live_prep",
            order_type=OrderType.TAKEAWAY,
            status=OrderStatus.PREPARING,
            pay_method=PaymentMethod.PENDING_ONLINE,
            pay_status=PaymentStatus.PAID,
            item_tuple=items[1 % len(items)],
            qty=1,
            created_at=now - timedelta(minutes=14),
            customer=customers[b_idx % len(customers)],
        )
        _add_order(
            rec,
            f"{rec['branch'].code}:live_ready",
            order_type=OrderType.DINE_IN,
            status=OrderStatus.READY,
            pay_method=PaymentMethod.PAY_AT_COUNTER,
            pay_status=PaymentStatus.PAY_AT_COUNTER,
            item_tuple=items[2 % len(items)],
            qty=2,
            created_at=now - timedelta(minutes=21),
            customer=customers[(b_idx + 1) % len(customers)],
            table=rec["tables"][first_tbl_key],
        )

        # 7 Historical orders spread over past 14 days (includes paid, failed, cancelled, refunded)
        for h_idx in range(7):
            days_ago = 1 + (h_idx * 2)
            created_at = now - timedelta(days=days_ago, hours=(h_idx + b_idx) % 5)
            cust = customers[(b_idx * 3 + h_idx) % len(customers)]
            item_pick = items[(h_idx + b_idx) % len(items)]
            if h_idx == 5:
                otype, ost, pm, ps = (
                    OrderType.TAKEAWAY,
                    OrderStatus.CANCELLED,
                    PaymentMethod.PENDING_ONLINE,
                    PaymentStatus.REFUNDED,
                )
            elif h_idx == 6:
                otype, ost, pm, ps = (
                    OrderType.DELIVERY,
                    OrderStatus.PLACED,
                    PaymentMethod.PENDING_ONLINE,
                    PaymentStatus.FAILED,
                )
                created_at = now - timedelta(minutes=10)  # recent failed payment
            else:
                otype = (
                    OrderType.DINE_IN
                    if h_idx % 3 == 0
                    else OrderType.TAKEAWAY
                    if h_idx % 3 == 1
                    else OrderType.DELIVERY
                )
                ost = (
                    OrderStatus.DELIVERED if otype == OrderType.DELIVERY else OrderStatus.COMPLETED
                )
                pm = (
                    PaymentMethod.PENDING_ONLINE
                    if h_idx % 2 == 0
                    else PaymentMethod.CASH_ON_DELIVERY
                    if otype == OrderType.DELIVERY
                    else PaymentMethod.PAY_AT_COUNTER
                )
                ps = PaymentStatus.PAID

            _add_order(
                rec,
                f"{rec['branch'].code}:hist:{h_idx}",
                order_type=otype,
                status=ost,
                pay_method=pm,
                pay_status=ps,
                item_tuple=item_pick,
                qty=1 + (h_idx % 3),
                created_at=created_at,
                customer=cust,
                table=rec["tables"][third_tbl_key] if otype == OrderType.DINE_IN else None,
                add_second_item=(h_idx % 2 == 0),
            )

    await db.commit()
    return {
        "status": "seeded",
        "tenant_id": str(primary_tenant_id),
        "branch_id": str(primary_branch_id),
        "accounts": len(DEMO_ACCOUNTS),
        "total_users": len(user_map),
        "brands": counts["brands"],
        "branches": counts["branches"],
        "menu_items": counts["menu_items"],
        "floors": counts["floors"],
        "tables": counts["tables"],
        "qr_codes": counts["qr_codes"],
        "reservations": counts["reservations"],
        "orders": counts["orders"],
        "inventory_items": counts["inventory_items"],
        "qr_paths": [f"/dine/{tok}" for tok in DEMO_QR_TOKENS.values()],
    }
