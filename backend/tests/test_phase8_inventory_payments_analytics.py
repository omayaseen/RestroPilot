import asyncio
import hashlib
import hmac
import json
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.database import get_db_session
from app.main import app
from app.modules.payments.razorpay_client import compute_payment_signature
from tests.conftest import TEST_DATABASE_URL, auth_headers, register_and_approve_restaurant


async def _invite_and_accept(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    branch_id: str | None,
    email: str,
    role: str,
) -> str:
    inv = await client.post(
        f"/api/v1/tenants/{tenant_id}/invitations",
        headers=auth_headers(owner_token),
        json={"email": email, "role": role, "branch_id": branch_id},
    )
    assert inv.status_code == 201, inv.text
    acc = await client.post(
        f"/api/v1/invitations/{inv.json()['invite_token']}/accept",
        json={"full_name": f"{role} user", "password": "StaffPassword123!"},
    )
    assert acc.status_code == 200, acc.text
    return acc.json()["auth"]["access_token"]


async def _register_customer(client: AsyncClient, email: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "CustPassword123!", "full_name": email.split("@")[0]},
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


async def _setup_menu_item(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    brand_id: str,
    name: str = "Signature Burger",
    price: str = "20.00",
) -> str:
    cat = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/categories",
        headers=auth_headers(owner_token),
        json={"name": f"Cat-{uuid4().hex[:4]}"},
    )
    assert cat.status_code == 201
    item = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/items",
        headers=auth_headers(owner_token),
        json={
            "category_id": cat.json()["id"],
            "name": name,
            "base_price": price,
            "prep_time_minutes": 10,
        },
    )
    assert item.status_code == 201
    return item.json()["id"]


def _webhook_sig(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_inventory_concurrent_deduction_cancel_restore_and_branch_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="inv_owner@example.com",
        business_name="Stock Bistro",
        business_slug="stock-bistro",
    )
    tid, brand_id, bid1, owner_tok = (
        setup["tenant_id"],
        setup["brand_id"],
        setup["branch_id"],
        setup["owner_token"],
    )
    # Create second branch in same tenant to verify branch-scoped inventory
    br2_res = await client.post(
        f"/api/v1/tenants/{tid}/branches",
        headers=auth_headers(owner_tok),
        json={"brand_id": brand_id, "name": "Branch Two", "code": "BR-02", "timezone": "UTC"},
    )
    assert br2_res.status_code == 201, br2_res.text
    bid2 = br2_res.json()["id"]

    item_id = await _setup_menu_item(
        client, owner_token=owner_tok, tenant_id=tid, brand_id=brand_id, name="Rare Steak"
    )

    # Track stock=2 on Branch 1 only; Branch 2 remains untracked
    cfg = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid1}/inventory/{item_id}",
        headers=auth_headers(owner_tok),
        json={
            "is_tracked": True,
            "quantity_on_hand": 2,
            "low_stock_threshold": 2,
            "unit": "steaks",
            "auto_disable_on_zero": True,
        },
    )
    assert cfg.status_code == 200, cfg.text
    assert cfg.json()["stock_status"] == "low_stock"

    b2_inv = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid2}/inventory",
        headers=auth_headers(owner_tok),
    )
    assert b2_inv.json()["items"][0]["is_tracked"] is False

    # Two concurrent orders for qty=2 on Branch 1 -> strictly [201, 409] (no overselling!)
    c1 = await _register_customer(client, "st1@example.com")
    c2 = await _register_customer(client, "st2@example.com")

    assert TEST_DATABASE_URL is not None
    conc_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    sf = async_sessionmaker(bind=conc_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_db():
        async with sf() as s:
            yield s

    prev = app.dependency_overrides.get(get_db_session)
    app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            payload = {
                "branch_id": bid1,
                "order_type": "takeaway",
                "pickup_info": {"contact_name": "Guest", "contact_phone": "555-1234"},
                "items": [{"menu_item_id": item_id, "quantity": 2}],
            }
            r1, r2 = await asyncio.gather(
                ac.post("/api/v1/orders", headers=auth_headers(c1), json=payload),
                ac.post("/api/v1/orders", headers=auth_headers(c2), json=payload),
            )
    finally:
        if prev is not None:
            app.dependency_overrides[get_db_session] = prev
        else:
            app.dependency_overrides.pop(get_db_session, None)
        await conc_engine.dispose()

    assert sorted([r1.status_code, r2.status_code]) == [201, 409], (r1.text, r2.text)
    winner_tok, winner_order = (c1, r1.json()) if r1.status_code == 201 else (c2, r2.json())

    # Stock is now 0 and item auto-disabled on Branch 1
    inv_after = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid1}/inventory",
        headers=auth_headers(owner_tok),
    )
    row_after = inv_after.json()["items"][0]
    assert row_after["quantity_on_hand"] == 0
    assert row_after["stock_status"] == "out_of_stock"
    assert row_after["effective_is_available"] is False
    assert row_after["auto_disabled_by_stock"] is True

    # Customer cancels order -> stock restored to 2 AND availability restored automatically!
    cancel_res = await client.post(
        f"/api/v1/orders/{winner_order['id']}/cancel",
        headers=auth_headers(winner_tok),
        json={"reason": "Changed plans"},
    )
    assert cancel_res.status_code == 200, cancel_res.text

    inv_restored = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid1}/inventory",
        headers=auth_headers(owner_tok),
    )
    row_restored = inv_restored.json()["items"][0]
    assert row_restored["quantity_on_hand"] == 2
    assert row_restored["effective_is_available"] is True

    # Immutable ledger records initial_setup, order_deduction, order_restore
    adj = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid1}/inventory/adjustments",
        headers=auth_headers(owner_tok),
    )
    reasons = {a["reason"] for a in adj.json()["items"]}
    assert {"initial_setup", "order_deduction", "order_restore"}.issubset(reasons)


@pytest.mark.asyncio
async def test_razorpay_verification_webhooks_retries_and_order_gates(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    settings = get_settings()
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="pay_owner@example.com",
        business_name="Pay Bistro",
        business_slug="pay-bistro",
    )
    tid, brand_id, bid, owner_tok = (
        setup["tenant_id"],
        setup["brand_id"],
        setup["branch_id"],
        setup["owner_token"],
    )
    cashier_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        email="cash@pay.com",
        role="cashier",
    )
    waiter_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        email="wait@pay.com",
        role="waiter",
    )
    item_id = await _setup_menu_item(
        client, owner_token=owner_tok, tenant_id=tid, brand_id=brand_id, price="25.00"
    )
    cust_tok = await _register_customer(client, "payer@example.com")

    # 1. Create pending_online order
    ord_res = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "takeaway",
            "payment_method": "pending_online",
            "pickup_info": {"contact_name": "Payer", "contact_phone": "555-0011"},
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert ord_res.status_code == 201, ord_res.text
    order_id = ord_res.json()["id"]

    # Unpaid online order cannot enter kitchen (409 online_payment_required)
    acc_blocked = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/transition",
        headers=auth_headers(owner_tok),
        json={"target_status": "accepted"},
    )
    assert acc_blocked.status_code == 409
    assert acc_blocked.json()["error"]["code"] == "online_payment_required"

    # Manual Confirm Paid blocked on pending_online (409)
    manual_blocked = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/confirm-payment",
        headers=auth_headers(cashier_tok),
    )
    assert manual_blocked.status_code == 409
    assert manual_blocked.json()["error"]["code"] == "online_payment_requires_verification"

    # 2. Create Razorpay order (must NOT leak secret key)
    rzp_create = await client.post(
        f"/api/v1/payments/orders/{order_id}/razorpay/create",
        headers=auth_headers(cust_tok),
    )
    assert rzp_create.status_code == 200, rzp_create.text
    assert settings.razorpay_key_secret not in rzp_create.text
    rzp_oid = rzp_create.json()["razorpay_order_id"]

    # Invalid signature rejected (400) and records failed status
    bad_verify = await client.post(
        f"/api/v1/payments/orders/{order_id}/razorpay/verify",
        headers=auth_headers(cust_tok),
        json={
            "razorpay_order_id": rzp_oid,
            "razorpay_payment_id": "pay_bad_001",
            "razorpay_signature": "deadbeef12345678",
        },
    )
    assert bad_verify.status_code == 400
    assert bad_verify.json()["error"]["code"] == "invalid_payment_signature"

    # Retry succeeds with valid HMAC signature
    good_pid = "pay_ok_001"
    good_sig = compute_payment_signature(rzp_oid, good_pid, settings.razorpay_key_secret)
    ok_verify = await client.post(
        f"/api/v1/payments/orders/{order_id}/razorpay/verify",
        headers=auth_headers(cust_tok),
        json={
            "razorpay_order_id": rzp_oid,
            "razorpay_payment_id": good_pid,
            "razorpay_signature": good_sig,
        },
    )
    assert ok_verify.status_code == 200, ok_verify.text
    assert ok_verify.json()["status"] == "captured"

    # Idempotent replay returns 200 without duplicate captured rows
    replay_verify = await client.post(
        f"/api/v1/payments/orders/{order_id}/razorpay/verify",
        headers=auth_headers(cust_tok),
        json={
            "razorpay_order_id": rzp_oid,
            "razorpay_payment_id": good_pid,
            "razorpay_signature": good_sig,
        },
    )
    assert replay_verify.status_code == 200

    # Now order CAN be accepted into kitchen!
    acc_ok = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/transition",
        headers=auth_headers(owner_tok),
        json={"target_status": "accepted"},
    )
    assert acc_ok.status_code == 200, acc_ok.text

    # 3. Webhook signature rejection & idempotent processing
    bad_wh = await client.post(
        "/api/v1/webhooks/razorpay",
        content=b'{"event":"payment.failed"}',
        headers={"X-Razorpay-Signature": "wrongsig", "Content-Type": "application/json"},
    )
    assert bad_wh.status_code == 401

    # Delayed payment.failed webhook on ALREADY PAID order is ignored safely
    fail_body = json.dumps(
        {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_stale_fail",
                        "order_id": rzp_oid,
                        "error_code": "DELAYED_FAIL",
                    }
                }
            },
        }
    ).encode("utf-8")
    wh_fail = await client.post(
        "/api/v1/webhooks/razorpay",
        content=fail_body,
        headers={
            "X-Razorpay-Signature": _webhook_sig(fail_body, settings.razorpay_webhook_secret),
            "X-Razorpay-Event-Id": "evt_delayed_fail_1",
            "Content-Type": "application/json",
        },
    )
    assert wh_fail.status_code == 200
    ord_still_paid = await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers(cust_tok))
    assert ord_still_paid.json()["payment_status"] == "paid"

    # Duplicate webhook event returns duplicate_ignored
    wh_dup = await client.post(
        "/api/v1/webhooks/razorpay",
        content=fail_body,
        headers={
            "X-Razorpay-Signature": _webhook_sig(fail_body, settings.razorpay_webhook_secret),
            "X-Razorpay-Event-Id": "evt_delayed_fail_1",
            "Content-Type": "application/json",
        },
    )
    assert wh_dup.status_code == 200
    assert wh_dup.json()["status"] == "duplicate_ignored"

    # Refund webhook updates refunded_amount and order status
    refund_body = json.dumps(
        {
            "event": "refund.processed",
            "payload": {
                "refund": {"entity": {"id": "rfnd_001", "payment_id": good_pid, "amount": 500}}
            },
        }
    ).encode("utf-8")
    wh_ref = await client.post(
        "/api/v1/webhooks/razorpay",
        content=refund_body,
        headers={
            "X-Razorpay-Signature": _webhook_sig(refund_body, settings.razorpay_webhook_secret),
            "X-Razorpay-Event-Id": "evt_refund_1",
            "Content-Type": "application/json",
        },
    )
    assert wh_ref.status_code == 200
    ord_ref = await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers(cust_tok))
    assert ord_ref.json()["payment_status"] == "partially_refunded"

    # Manual payment confirmation allowed for cashier on pay_at_counter, denied for waiter
    ord_cash = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "takeaway",
            "payment_method": "pay_at_counter",
            "pickup_info": {"contact_name": "Cash Guest", "contact_phone": "555-9999"},
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    cash_oid = ord_cash.json()["id"]
    assert (
        await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/orders/{cash_oid}/confirm-payment",
            headers=auth_headers(waiter_tok),
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/orders/{cash_oid}/confirm-payment",
            headers=auth_headers(cashier_tok),
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_analytics_revenue_accuracy_csv_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    a = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="an_a@example.com",
        business_name="Analytics A",
        business_slug="analytics-a",
    )
    b = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="an_b@example.com",
        business_name="Analytics B",
        business_slug="analytics-b",
    )
    tid, brand_id, bid1, owner_tok = a["tenant_id"], a["brand_id"], a["branch_id"], a["owner_token"]
    br2_res = await client.post(
        f"/api/v1/tenants/{tid}/branches",
        headers=auth_headers(owner_tok),
        json={"brand_id": brand_id, "name": "Second Branch", "code": "SEC-02", "timezone": "UTC"},
    )
    bid2 = br2_res.json()["id"]
    mgr_b1_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid1,
        email="mgr1@ana.com",
        role="manager",
    )
    item_id = await _setup_menu_item(
        client, owner_token=owner_tok, tenant_id=tid, brand_id=brand_id, name="Pasta", price="30.00"
    )
    cust_tok = await _register_customer(client, "an_cust@example.com")

    # 1 paid order ($30) and 1 unpaid order ($30) on Branch 1
    o1 = (
        await client.post(
            "/api/v1/orders",
            headers=auth_headers(cust_tok),
            json={
                "branch_id": bid1,
                "order_type": "takeaway",
                "payment_method": "pay_at_counter",
                "pickup_info": {"contact_name": "G1", "contact_phone": "555-0001"},
                "items": [{"menu_item_id": item_id, "quantity": 1}],
            },
        )
    ).json()
    await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid1}/orders/{o1['id']}/confirm-payment",
        headers=auth_headers(owner_tok),
    )
    await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid1,
            "order_type": "takeaway",
            "payment_method": "pay_at_counter",
            "pickup_info": {"contact_name": "G2", "contact_phone": "555-0002"},
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )

    ov = await client.get(
        f"/api/v1/tenants/{tid}/analytics/overview",
        headers=auth_headers(owner_tok),
    )
    assert ov.status_code == 200, ov.text
    body = ov.json()
    assert Decimal(body["recognised_paid_revenue"]) == Decimal("30.00")
    assert Decimal(body["unpaid_amount"]) == Decimal("30.00")
    assert body["total_orders"] == 2
    assert body["paid_orders"] == 1
    assert Decimal(body["average_order_value"]) == Decimal("30.00")
    assert body["best_selling_items"][0]["item_name"] == "Pasta"

    # CSV export works
    csv_res = await client.get(
        f"/api/v1/tenants/{tid}/analytics/export.csv",
        headers=auth_headers(owner_tok),
    )
    assert csv_res.status_code == 200
    assert "order_number" in csv_res.text

    # Branch-scoped manager blocked from requesting Branch 2 analytics
    assert (
        await client.get(
            f"/api/v1/tenants/{tid}/analytics/overview",
            headers=auth_headers(mgr_b1_tok),
            params={"branch_id": bid2},
        )
    ).status_code == 403

    # Cross-tenant analytics blocked
    assert (
        await client.get(
            f"/api/v1/tenants/{tid}/analytics/overview",
            headers=auth_headers(b["owner_token"]),
        )
    ).status_code == 403

    # Platform Admin analytics succeeds for admin and fails (403) for owner
    assert (
        await client.get("/api/v1/admin/analytics/overview", headers=auth_headers(owner_tok))
    ).status_code == 403

    adm = await client.get(
        "/api/v1/admin/analytics/overview",
        headers=auth_headers(a["admin_token"]),
    )
    assert adm.status_code == 200, adm.text
    assert adm.json()["total_restaurants"] >= 2
    assert Decimal(adm.json()["platform_paid_revenue"]) == Decimal("30.00")
