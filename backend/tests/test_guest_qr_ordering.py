"""Integration tests for account-free Guest QR Table Ordering."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.qr_ordering.models import TableSession
from tests.conftest import auth_headers, register_and_approve_restaurant


async def _setup_qr_restaurant(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    slug_suffix: str,
) -> dict:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email=f"qr_guest_{slug_suffix}@example.com",
        business_name=f"Guest Bistro {slug_suffix}",
        business_slug=f"guest-bistro-{slug_suffix}",
    )
    tid = setup["tenant_id"]
    brand_id = setup["brand_id"]
    bid = setup["branch_id"]
    owner_tok = setup["owner_token"]

    # Create floor + table
    floor = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/floors",
        headers=auth_headers(owner_tok),
        json={"name": "Ground Floor"},
    )
    assert floor.status_code == 201, floor.text
    table = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables",
        headers=auth_headers(owner_tok),
        json={
            "floor_id": floor.json()["id"],
            "table_number": "T1",
            "capacity": 4,
            "shape": "rectangle",
            "pos_x": 120,
            "pos_y": 120,
            "width": 100,
            "height": 80,
        },
    )
    assert table.status_code == 201, table.text
    table_id = table.json()["id"]

    # Generate QR code
    qr = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/qr/tables/{table_id}/generate",
        headers=auth_headers(owner_tok),
    )
    assert qr.status_code == 201, qr.text
    qr_token = qr.json()["token"]

    # Create menu category + tracked item
    cat = await client.post(
        f"/api/v1/tenants/{tid}/brands/{brand_id}/menu/categories",
        headers=auth_headers(owner_tok),
        json={"name": f"Mains-{uuid4().hex[:4]}"},
    )
    assert cat.status_code == 201, cat.text
    item = await client.post(
        f"/api/v1/tenants/{tid}/brands/{brand_id}/menu/items",
        headers=auth_headers(owner_tok),
        json={
            "category_id": cat.json()["id"],
            "name": "Wood-Fired Pizza",
            "base_price": "16.00",
            "prep_time_minutes": 12,
        },
    )
    assert item.status_code == 201, item.text
    item_id = item.json()["id"]

    inv = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/inventory/{item_id}",
        headers=auth_headers(owner_tok),
        json={
            "is_tracked": True,
            "quantity_on_hand": 5,
            "low_stock_threshold": 2,
            "unit": "pizzas",
            "auto_disable_on_zero": True,
        },
    )
    assert inv.status_code == 200, inv.text

    return {
        **setup,
        "table_id": table_id,
        "qr_token": qr_token,
        "item_id": item_id,
    }


@pytest.mark.asyncio
async def test_guest_qr_multi_order_session_idempotency_and_kds(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    s = await _setup_qr_restaurant(client, db_session, slug_suffix="main")
    tid, bid, owner_tok = s["tenant_id"], s["branch_id"], s["owner_token"]
    qr_token, item_id = s["qr_token"], s["item_id"]

    # Open session anonymously (no Authorization header)
    sess_res = await client.post(f"/api/v1/public/qr/{qr_token}/session")
    assert sess_res.status_code == 201, sess_res.text
    session_token = sess_res.json()["session_token"]
    session_id = sess_res.json()["session"]["id"]

    # Order #1 without authentication (idempotent)
    idem_key = f"guest-key-{uuid4().hex}"
    payload_1 = {
        "branch_id": bid,
        "qr_session_token": session_token,
        "guest_name": "Alex Table 1",
        "items": [{"menu_item_id": item_id, "quantity": 1}],
        "customer_notes": "Extra crispy crust",
    }
    o1 = await client.post(
        "/api/v1/public/qr/orders",
        headers={"Idempotency-Key": idem_key},
        json=payload_1,
    )
    assert o1.status_code == 201, o1.text
    o1_data = o1.json()
    assert o1_data["customer_user_id"] is None
    assert o1_data["is_guest_order"] is True
    assert o1_data["guest_name"] == "Alex Table 1"
    assert o1_data["table_label"] == "T1"
    assert o1_data["table_session_id"] == session_id

    # Idempotency replay returns 200 with header and does not double-deduct stock
    replay = await client.post(
        "/api/v1/public/qr/orders",
        headers={"Idempotency-Key": idem_key},
        json=payload_1,
    )
    assert replay.status_code == 200, replay.text
    assert replay.headers.get("x-idempotency-replayed") == "true"
    assert replay.json()["id"] == o1_data["id"]

    # Order #2 in the same active table session without guest_name (optional)
    o2 = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": bid,
            "qr_session_token": session_token,
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert o2.status_code == 201, o2.text
    assert o2.json()["table_session_id"] == session_id
    assert o2.json()["is_guest_order"] is True
    assert o2.json()["guest_name"] is None

    # Guest can read own session order receipt
    receipt = await client.get(f"/api/v1/public/qr/sessions/{session_token}/orders/{o1_data['id']}")
    assert receipt.status_code == 200, receipt.text
    assert receipt.json()["order_number"] == o1_data["order_number"]

    # Inventory deducted by exactly 2 (5 -> 3)
    inv_res = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/inventory",
        headers=auth_headers(owner_tok),
    )
    assert inv_res.status_code == 200
    assert inv_res.json()["items"][0]["quantity_on_hand"] == 3

    # Both guest orders appear in staff KDS incoming queue
    kds = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/kds",
        headers=auth_headers(owner_tok),
    )
    assert kds.status_code == 200, kds.text
    kds_ids = {o["id"] for o in kds.json()["incoming"]}
    assert o1_data["id"] in kds_ids
    assert o2.json()["id"] in kds_ids

    # Guest cannot access normal authenticated order/staff/admin endpoints
    assert (
        await client.post(
            "/api/v1/orders",
            json={
                "branch_id": bid,
                "order_type": "takeaway",
                "pickup_info": {"contact_name": "Anon", "contact_phone": "555-0000"},
                "items": [{"menu_item_id": item_id, "quantity": 1}],
            },
        )
    ).status_code == 401
    assert (await client.get(f"/api/v1/tenants/{tid}/branches/{bid}/orders")).status_code == 401
    assert (await client.get("/api/v1/admin/applications")).status_code == 401


@pytest.mark.asyncio
async def test_guest_qr_security_revoked_closed_expired_and_cross_branch(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    s1 = await _setup_qr_restaurant(client, db_session, slug_suffix="sec1")
    s2 = await _setup_qr_restaurant(client, db_session, slug_suffix="sec2")

    sess1 = (await client.post(f"/api/v1/public/qr/{s1['qr_token']}/session")).json()
    sess2 = (await client.post(f"/api/v1/public/qr/{s2['qr_token']}/session")).json()

    # Cross-branch QR misuse rejected with 403
    cross = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": s2["branch_id"],
            "qr_session_token": sess1["session_token"],
            "items": [{"menu_item_id": s2["item_id"], "quantity": 1}],
        },
    )
    assert cross.status_code == 403, cross.text

    # Valid order in s1 cannot be read using s2 session token
    ok1 = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": s1["branch_id"],
            "qr_session_token": sess1["session_token"],
            "items": [{"menu_item_id": s1["item_id"], "quantity": 1}],
        },
    )
    assert ok1.status_code == 201
    leaked = await client.get(
        f"/api/v1/public/qr/sessions/{sess2['session_token']}/orders/{ok1.json()['id']}"
    )
    assert leaked.status_code == 404

    # Closing session blocks further guest orders (410)
    close_res = await client.post(
        f"/api/v1/tenants/{s1['tenant_id']}/branches/{s1['branch_id']}/qr/sessions/{sess1['session']['id']}/close",
        headers=auth_headers(s1["owner_token"]),
    )
    assert close_res.status_code == 200
    after_close = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": s1["branch_id"],
            "qr_session_token": sess1["session_token"],
            "items": [{"menu_item_id": s1["item_id"], "quantity": 1}],
        },
    )
    assert after_close.status_code == 410, after_close.text

    # Expired session rejected (410)
    sess_row = await db_session.get(TableSession, UUID(sess2["session"]["id"]))
    assert sess_row is not None
    sess_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()
    after_expire = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": s2["branch_id"],
            "qr_session_token": sess2["session_token"],
            "items": [{"menu_item_id": s2["item_id"], "quantity": 1}],
        },
    )
    assert after_expire.status_code == 410, after_expire.text

    # Revoked QR code blocks session orders (410)
    fresh = (await client.post(f"/api/v1/public/qr/{s1['qr_token']}/session")).json()
    rev = await client.post(
        f"/api/v1/tenants/{s1['tenant_id']}/branches/{s1['branch_id']}/qr/tables/{s1['table_id']}/revoke",
        headers=auth_headers(s1["owner_token"]),
    )
    assert rev.status_code == 200
    after_revoke = await client.post(
        "/api/v1/public/qr/orders",
        json={
            "branch_id": s1["branch_id"],
            "qr_session_token": fresh["session_token"],
            "items": [{"menu_item_id": s1["item_id"], "quantity": 1}],
        },
    )
    assert after_revoke.status_code == 410, after_revoke.text
