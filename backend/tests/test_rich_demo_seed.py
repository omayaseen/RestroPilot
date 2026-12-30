"""Verification tests for the rich Kozhikode multi-restaurant demo environment."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.demo.seed import DEMO_PASSWORD, DEMO_PROTECTED_SLUGS, seed_demo_environment
from app.modules.floor_plans.models import DiningTable, Floor
from app.modules.identity.models import RestaurantMembership, RestaurantRole, User
from app.modules.inventory.models import BranchMenuItemInventory
from app.modules.menus.models import MenuItem
from app.modules.onboarding.models import RestaurantApplication
from app.modules.orders.models import Order
from app.modules.qr_ordering.models import TableQrCode
from app.modules.reservations.models import Reservation
from app.modules.tenants.models import Branch, Brand
from tests.conftest import auth_headers


@pytest.mark.asyncio
async def test_rich_kozhikode_demo_counts_isolation_and_reset_guard(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    res = await seed_demo_environment(db_session, reset=True)
    assert res["status"] == "seeded"
    assert res["brands"] == 6
    assert res["branches"] == 12
    assert res["menu_items"] >= 120
    assert res["total_users"] >= 85
    assert res["floors"] >= 12
    assert res["tables"] >= 120
    assert res["qr_codes"] == res["tables"]

    # Idempotency check
    again = await seed_demo_environment(db_session, reset=False)
    assert again["status"] == "already_seeded"

    # Verify DB entity counts directly
    assert (await db_session.scalar(select(func.count(Brand.id)))) == 6
    assert (await db_session.scalar(select(func.count(Branch.id)))) == 12
    assert (await db_session.scalar(select(func.count(MenuItem.id)))) >= 120
    assert (await db_session.scalar(select(func.count(User.id)))) >= 85
    assert (await db_session.scalar(select(func.count(Floor.id)))) >= 12
    assert (await db_session.scalar(select(func.count(DiningTable.id)))) >= 120
    assert (await db_session.scalar(select(func.count(TableQrCode.id)))) >= 120
    assert (await db_session.scalar(select(func.count(Reservation.id)))) >= 30
    assert (await db_session.scalar(select(func.count(Order.id)))) >= 100
    assert (await db_session.scalar(select(func.count(BranchMenuItemInventory.id)))) >= 60

    # Verify role minimums
    role_counts = dict(
        (
            await db_session.execute(
                select(
                    RestaurantMembership.role,
                    func.count(func.distinct(RestaurantMembership.user_id)),
                ).group_by(RestaurantMembership.role)
            )
        ).all()
    )
    assert role_counts[RestaurantRole.OWNER] >= 6
    assert role_counts[RestaurantRole.MANAGER] >= 10
    assert role_counts[RestaurantRole.KITCHEN_STAFF] >= 15
    assert role_counts[RestaurantRole.WAITER] >= 15
    assert role_counts[RestaurantRole.CASHIER] >= 8

    # Verify guest QR orders exist alongside authenticated orders
    guest_orders = await db_session.scalar(
        select(func.count(Order.id)).where(Order.is_guest_order.is_(True))
    )
    assert (guest_orders or 0) >= 10

    # Verify cross-tenant isolation between two seeded owners
    o1_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "owner@demo.restropilot.app", "password": DEMO_PASSWORD},
        )
    ).json()["access_token"]
    o2_me = (
        await client.get(
            "/api/v1/auth/me",
            headers=auth_headers(
                (
                    await client.post(
                        "/api/v1/auth/login",
                        json={
                            "email": "owner.tharavadu@demo.restropilot.app",
                            "password": DEMO_PASSWORD,
                        },
                    )
                ).json()["access_token"]
            ),
        )
    ).json()
    o2_tid = o2_me["memberships"][0]["tenant_id"]

    cross_res = await client.get(
        f"/api/v1/tenants/{o2_tid}/analytics/overview",
        headers=auth_headers(o1_tok),
    )
    assert cross_res.status_code == 403

    # Verify all 6 demo slugs protected from suspension in DEMO_MODE
    settings = get_settings()
    orig_env, orig_demo = settings.app_env, settings.demo_mode
    try:
        settings.demo_mode = True
        admin_tok = (
            await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@demo.restropilot.app", "password": DEMO_PASSWORD},
            )
        ).json()["access_token"]
        apps = (
            (
                await db_session.execute(
                    select(RestaurantApplication).where(
                        RestaurantApplication.business_slug.in_(list(DEMO_PROTECTED_SLUGS))
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(apps) == 6
        susp = await client.post(
            f"/api/v1/admin/applications/{apps[0].id}/suspend",
            headers=auth_headers(admin_tok),
            json={"review_notes": "Should be blocked"},
        )
        assert susp.status_code == 403
        assert susp.json()["error"]["code"] == "demo_protected_resource"

        # Reset refused outside demo/test and in production
        settings.app_env = "production"
        with pytest.raises(RuntimeError, match="production"):
            await seed_demo_environment(db_session, reset=True)

        settings.app_env = "development"
        settings.demo_mode = False
        with pytest.raises(RuntimeError, match="DEMO_MODE"):
            await seed_demo_environment(db_session, reset=True)
    finally:
        settings.app_env = orig_env
        settings.demo_mode = orig_demo
