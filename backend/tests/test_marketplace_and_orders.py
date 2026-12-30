import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers, register_and_approve_restaurant


@pytest.mark.asyncio
async def test_marketplace_discovery_cart_quote_orders_snapshots_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@embermkt.com",
        business_name="Ember Market",
        business_slug="ember-market",
        branch_name="Central",
        branch_code="CTR-01",
    )
    t2 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@other-mkt.com",
        business_name="Other Market",
        business_slug="other-market",
    )

    # Configure brand & branch pricing/service modes
    await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={
            "description": "Artisan flame-grilled burgers",
            "cuisine_types": ["Burgers", "Grill"],
            "is_public": True,
        },
    )
    await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={
            "city": "Austin",
            "state_region": "TX",
            "is_ordering_enabled": True,
            "supports_dine_in": True,
            "supports_takeaway": True,
            "supports_delivery": True,
            "branch_config": {
                "currency_code": "USD",
                "tax_rate_percent": 10.0,
                "delivery_fee": "4.00",
                "min_order_amount": "5.00",
            },
        },
    )

    # Public search and filters
    res_q = await client.get("/api/v1/public/brands?q=flame-grilled")
    assert res_q.status_code == 200
    assert [b["slug"] for b in res_q.json()] == ["ember-market"]

    res_city = await client.get("/api/v1/public/brands?city=austin&order_type=delivery")
    assert res_city.status_code == 200
    assert [b["slug"] for b in res_city.json()] == ["ember-market"]

    res_none = await client.get("/api/v1/public/brands?cuisine=sushi")
    assert res_none.status_code == 200
    assert res_none.json() == []

    # Build menu item with variant + add-on
    cat = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/categories",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Burgers"},
    )
    item = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items",
        headers=auth_headers(t1["owner_token"]),
        json={
            "category_id": cat.json()["id"],
            "name": "Classic Smash",
            "description": "Double patty",
            "base_price": "10.00",
            "prep_time_minutes": 12,
        },
    )
    item_id = item.json()["id"]

    grp = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{item_id}/option-groups",
        headers=auth_headers(t1["owner_token"]),
        json={
            "name": "Size",
            "group_type": "variant",
            "is_required": True,
            "min_selections": 1,
            "max_selections": 1,
            "options": [
                {"name": "Single", "price_adjustment": "0.00", "is_default": True},
                {"name": "Double", "price_adjustment": "3.00"},
            ],
        },
    )
    size_opts = {o["name"]: o["id"] for o in grp.json()["options"]}

    # Public validation check
    pub_val = await client.post(
        f"/api/v1/public/branches/{t1['branch_id']}/menu/items/{item_id}/validate-selection",
        json={"quantity": 1, "selected_option_ids": [size_opts["Double"]]},
    )
    assert pub_val.status_code == 200
    assert pub_val.json()["unit_price"] == "13.00"

    # Cart quote detects stale price change
    stale_quote = await client.post(
        f"/api/v1/public/branches/{t1['branch_id']}/cart/quote",
        json={
            "order_type": "delivery",
            "items": [
                {
                    "menu_item_id": item_id,
                    "quantity": 2,
                    "selected_option_ids": [size_opts["Double"]],
                    "expected_unit_price": "11.00",
                }
            ],
        },
    )
    assert stale_quote.status_code == 200
    assert stale_quote.json()["is_valid"] is False
    assert stale_quote.json()["issues"][0]["code"] == "menu_price_changed"
    # Backend still computes authoritative totals: 2*13=26, tax 10%=2.60, deliv=4.00 => 32.60
    assert stale_quote.json()["subtotal"] == "26.00"
    assert stale_quote.json()["tax_amount"] == "2.60"
    assert stale_quote.json()["delivery_fee"] == "4.00"
    assert stale_quote.json()["total_amount"] == "32.60"

    # Register two global customers
    c1_token = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "c1@example.com",
                "password": "CustomerPassword123!",
                "full_name": "Customer One",
            },
        )
    ).json()["access_token"]
    c2_token = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "c2@example.com",
                "password": "CustomerPassword123!",
                "full_name": "Customer Two",
            },
        )
    ).json()["access_token"]

    # Reject client-supplied total_amount tampering (extra="forbid")
    tamper = await client.post(
        "/api/v1/orders",
        headers=auth_headers(c1_token),
        json={
            "branch_id": t1["branch_id"],
            "order_type": "takeaway",
            "total_amount": "0.01",
            "pickup_info": {"contact_name": "C1", "contact_phone": "5551234"},
            "items": [
                {
                    "menu_item_id": item_id,
                    "quantity": 1,
                    "selected_option_ids": [size_opts["Single"]],
                }
            ],
        },
    )
    assert tamper.status_code == 422

    # Place delivery order with idempotency key
    delivery_payload = {
        "branch_id": t1["branch_id"],
        "order_type": "delivery",
        "payment_method": "cash_on_delivery",
        "delivery_address": {
            "recipient_name": "Customer One",
            "phone": "555-0100",
            "address_line": "42 Congress Ave",
            "city": "Austin",
        },
        "customer_notes": "Ring bell twice",
        "items": [
            {
                "menu_item_id": item_id,
                "quantity": 2,
                "selected_option_ids": [size_opts["Double"]],
                "expected_unit_price": "13.00",
                "item_notes": "Extra crisp",
            }
        ],
    }
    order_res = await client.post(
        "/api/v1/orders",
        headers={**auth_headers(c1_token), "Idempotency-Key": "idem-key-123456"},
        json=delivery_payload,
    )
    assert order_res.status_code == 201, order_res.text
    order = order_res.json()
    assert order["order_number"].startswith("RP-")
    assert order["total_amount"] == "32.60"
    assert order["payment_status"] == "pay_on_delivery"
    order_id = order["id"]

    # Duplicate submission with same Idempotency-Key replays the same order
    replay = await client.post(
        "/api/v1/orders",
        headers={**auth_headers(c1_token), "Idempotency-Key": "idem-key-123456"},
        json=delivery_payload,
    )
    assert replay.status_code == 200
    assert replay.headers.get("X-Idempotency-Replayed") == "true"
    assert replay.json()["id"] == order_id

    # Same key with modified payload returns 409 conflict
    modified = {**delivery_payload, "customer_notes": "Changed note"}
    conflict = await client.post(
        "/api/v1/orders",
        headers={**auth_headers(c1_token), "Idempotency-Key": "idem-key-123456"},
        json=modified,
    )
    assert conflict.status_code == 409

    # Dine-in order with table_label works
    dine_in = await client.post(
        "/api/v1/orders",
        headers=auth_headers(c1_token),
        json={
            "branch_id": t1["branch_id"],
            "order_type": "dine_in",
            "dine_in_info": {"table_label": "T-07", "guest_count": 3},
            "items": [
                {
                    "menu_item_id": item_id,
                    "quantity": 1,
                    "selected_option_ids": [size_opts["Single"]],
                }
            ],
        },
    )
    assert dine_in.status_code == 201
    assert dine_in.json()["table_label"] == "T-07"
    assert dine_in.json()["delivery_fee"] == "0.00"
    assert dine_in.json()["total_amount"] == "11.00"

    # Mutate and archive menu item -> existing order snapshot remains immutable
    await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{item_id}",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Renamed Burger", "base_price": "99.00", "archived": True},
    )
    snap = await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers(c1_token))
    assert snap.status_code == 200
    assert snap.json()["items"][0]["item_name_snapshot"] == "Classic Smash"
    assert snap.json()["items"][0]["unit_price_snapshot"] == "13.00"
    assert snap.json()["total_amount"] == "32.60"

    # Cross-customer & cross-tenant isolation
    assert (
        await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers(c2_token))
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}/orders/{order_id}",
            headers=auth_headers(t1["owner_token"]),
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/tenants/{t2['tenant_id']}/branches/{t2['branch_id']}/orders/{order_id}",
            headers=auth_headers(t2["owner_token"]),
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}/orders",
            headers=auth_headers(t2["owner_token"]),
        )
    ).status_code == 403
