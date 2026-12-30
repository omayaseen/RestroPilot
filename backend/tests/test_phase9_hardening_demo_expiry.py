from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings, validate_production_settings
from app.core.rate_limit import rate_limiter
from app.demo.seed import DEMO_PASSWORD, DEMO_TENANT_SLUG, seed_demo_environment
from app.modules.onboarding.models import RestaurantApplication
from app.modules.orders.expiry import expire_stale_unpaid_online_orders
from app.modules.orders.models import Order, OrderStatus, OrderStatusHistory, PaymentStatus
from tests.conftest import auth_headers, register_and_approve_restaurant


def test_validate_production_settings_enforces_hardening() -> None:
    # Non-production allows defaults
    dev_settings = Settings(app_env="development", debug=True)
    validate_production_settings(dev_settings)

    # Insecure production config must fail fast
    bad_prod = Settings(
        app_env="production",
        debug=True,
        jwt_secret_key="short",
        cors_origins="*",
        razorpay_mode="live_test",
    )
    with pytest.raises(RuntimeError) as exc_info:
        validate_production_settings(bad_prod)
    msg = str(exc_info.value)
    assert "DEBUG must be false" in msg
    assert "JWT_SECRET_KEY" in msg
    assert "CORS_ORIGINS" in msg
    assert "RAZORPAY_KEY_SECRET" in msg
    assert "RAZORPAY_WEBHOOK_SECRET" in msg

    # Strong production config passes
    good_prod = Settings(
        app_env="production",
        debug=False,
        jwt_secret_key="x" * 48,
        cors_origins="https://app.restropilot.example",
        razorpay_mode="mock",
    )
    validate_production_settings(good_prod)


@pytest.mark.asyncio
async def test_security_headers_and_rate_limiting(client: AsyncClient) -> None:
    live_res = await client.get("/api/v1/health/live")
    assert live_res.status_code == 200
    assert live_res.headers.get("x-content-type-options") == "nosniff"
    assert live_res.headers.get("x-frame-options") == "DENY"
    assert live_res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert live_res.headers.get("permissions-policy") is not None

    settings = get_settings()
    orig_enabled = settings.rate_limit_enabled
    orig_auth_limit = settings.rate_limit_auth_per_minute
    rate_limiter.reset()
    try:
        settings.rate_limit_enabled = True
        settings.rate_limit_auth_per_minute = 5
        for _ in range(5):
            r = await client.post(
                "/api/v1/auth/login",
                json={"email": "missing@example.com", "password": "wrongpassword"},
            )
            assert r.status_code == 401
        blocked = await client.post(
            "/api/v1/auth/login",
            json={"email": "missing@example.com", "password": "wrongpassword"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers
        assert blocked.json()["error"]["code"] == "rate_limit_exceeded"
    finally:
        settings.rate_limit_enabled = orig_enabled
        settings.rate_limit_auth_per_minute = orig_auth_limit
        rate_limiter.reset()


@pytest.mark.asyncio
async def test_expire_stale_unpaid_online_orders_restores_inventory_once(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="expiry_owner@example.com",
        business_name="Expiry Cafe",
        business_slug="expiry-cafe",
    )
    tid, brand_id, bid, owner_tok = (
        setup["tenant_id"],
        setup["brand_id"],
        setup["branch_id"],
        setup["owner_token"],
    )

    cat = await client.post(
        f"/api/v1/tenants/{tid}/brands/{brand_id}/menu/categories",
        headers=auth_headers(owner_tok),
        json={"name": f"Cat-{uuid4().hex[:4]}"},
    )
    assert cat.status_code == 201
    item = await client.post(
        f"/api/v1/tenants/{tid}/brands/{brand_id}/menu/items",
        headers=auth_headers(owner_tok),
        json={
            "category_id": cat.json()["id"],
            "name": "Limited Tart",
            "base_price": "12.00",
            "prep_time_minutes": 8,
        },
    )
    assert item.status_code == 201
    item_id = item.json()["id"]

    cfg = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/inventory/{item_id}",
        headers=auth_headers(owner_tok),
        json={
            "is_tracked": True,
            "quantity_on_hand": 3,
            "low_stock_threshold": 1,
            "unit": "tarts",
            "auto_disable_on_zero": True,
        },
    )
    assert cfg.status_code == 200

    cust_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "expiry_cust@example.com",
            "password": "CustPassword123!",
            "full_name": "Expiry Customer",
        },
    )
    assert cust_res.status_code == 201
    cust_tok = cust_res.json()["access_token"]

    order_ids: list[str] = []
    for _ in range(3):
        o = await client.post(
            "/api/v1/orders",
            headers=auth_headers(cust_tok),
            json={
                "branch_id": bid,
                "order_type": "takeaway",
                "payment_method": "pending_online",
                "pickup_info": {"contact_name": "Expiry Guest", "contact_phone": "555-0000"},
                "items": [{"menu_item_id": item_id, "quantity": 1}],
            },
        )
        assert o.status_code == 201, o.text
        order_ids.append(o.json()["id"])

    stale_unpaid_id, fresh_unpaid_id, stale_paid_id = order_ids
    old_ts = datetime.now(UTC) - timedelta(minutes=60)

    stale_unpaid = await db_session.get(Order, UUID(stale_unpaid_id))
    stale_paid = await db_session.get(Order, UUID(stale_paid_id))
    assert stale_unpaid is not None and stale_paid is not None
    stale_unpaid.created_at = old_ts
    stale_paid.created_at = old_ts
    stale_paid.payment_status = PaymentStatus.PAID
    await db_session.commit()

    # First sweep cancels only the stale unpaid order and restores 1 unit
    expired_first = await expire_stale_unpaid_online_orders(db_session, expiry_minutes=30)
    assert expired_first == 1

    await db_session.refresh(stale_unpaid)
    fresh_unpaid = await db_session.get(Order, UUID(fresh_unpaid_id))
    await db_session.refresh(stale_paid)
    assert fresh_unpaid is not None
    assert stale_unpaid.status == OrderStatus.CANCELLED
    assert fresh_unpaid.status == OrderStatus.PLACED
    assert stale_paid.status == OrderStatus.PLACED

    history_rows = (
        (
            await db_session.execute(
                select(OrderStatusHistory).where(
                    OrderStatusHistory.order_id == stale_unpaid.id,
                    OrderStatusHistory.changed_by_role == "system",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(history_rows) == 1
    assert history_rows[0].to_status == OrderStatus.CANCELLED

    inv_after_first = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/inventory",
        headers=auth_headers(owner_tok),
    )
    assert inv_after_first.json()["items"][0]["quantity_on_hand"] == 1
    assert inv_after_first.json()["items"][0]["effective_is_available"] is True

    # Second sweep is strictly idempotent: expires 0 orders and stock remains 1
    expired_second = await expire_stale_unpaid_online_orders(db_session, expiry_minutes=30)
    assert expired_second == 0

    inv_after_second = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/inventory",
        headers=auth_headers(owner_tok),
    )
    assert inv_after_second.json()["items"][0]["quantity_on_hand"] == 1


@pytest.mark.asyncio
async def test_demo_seed_info_and_suspension_protection(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    first = await seed_demo_environment(db_session, reset=True)
    second = await seed_demo_environment(db_session, reset=False)
    assert first["status"] == "seeded"
    assert second["status"] == "already_seeded"
    assert first["tenant_id"] == second["tenant_id"]
    assert first["accounts"] == 7

    settings = get_settings()
    orig_demo = settings.demo_mode
    try:
        settings.demo_mode = False
        hidden = await client.get("/api/v1/demo/info")
        assert hidden.status_code == 200
        assert hidden.json()["demo_mode"] is False
        assert hidden.json()["accounts"] == []

        settings.demo_mode = True
        visible = await client.get("/api/v1/demo/info")
        assert visible.status_code == 200
        assert visible.json()["demo_mode"] is True
        assert len(visible.json()["accounts"]) == 7
        assert len(visible.json()["sample_qr_paths"]) >= 1

        admin_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@demo.restropilot.app", "password": DEMO_PASSWORD},
        )
        assert admin_login.status_code == 200, admin_login.text
        admin_tok = admin_login.json()["access_token"]

        demo_app = (
            await db_session.execute(
                select(RestaurantApplication).where(
                    RestaurantApplication.business_slug == DEMO_TENANT_SLUG
                )
            )
        ).scalar_one()

        suspend_res = await client.post(
            f"/api/v1/admin/applications/{demo_app.id}/suspend",
            headers=auth_headers(admin_tok),
            json={"review_notes": "Attempted suspension in demo mode"},
        )
        assert suspend_res.status_code == 403, suspend_res.text
        assert suspend_res.json()["error"]["code"] == "demo_protected_resource"
    finally:
        settings.demo_mode = orig_demo
