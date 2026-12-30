import asyncio

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.realtime import BranchSocketClient, realtime_broker
from app.modules.identity.models import RestaurantRole
from tests.conftest import auth_headers, register_and_approve_restaurant


class _FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_json(self, payload: dict) -> None:
        self.sent.append(payload)


async def _invite_and_accept(
    client: AsyncClient,
    *,
    tenant_id: str,
    inviter_token: str,
    email: str,
    role: str,
    branch_id: str | None,
) -> tuple[str, str]:
    inv = await client.post(
        f"/api/v1/tenants/{tenant_id}/invitations",
        headers=auth_headers(inviter_token),
        json={"email": email, "role": role, "branch_id": branch_id},
    )
    assert inv.status_code == 201, inv.text
    acc = await client.post(
        f"/api/v1/invitations/{inv.json()['invite_token']}/accept",
        json={"full_name": f"{role} user", "password": "StaffPassword123!"},
    )
    assert acc.status_code == 200, acc.text
    return acc.json()["auth"]["access_token"], acc.json()["auth"]["user"]["id"]


async def _create_simple_item(client: AsyncClient, tenant: dict) -> str:
    cat = await client.post(
        f"/api/v1/tenants/{tenant['tenant_id']}/brands/{tenant['brand_id']}/menu/categories",
        headers=auth_headers(tenant["owner_token"]),
        json={"name": "Mains"},
    )
    assert cat.status_code == 201
    item = await client.post(
        f"/api/v1/tenants/{tenant['tenant_id']}/brands/{tenant['brand_id']}/menu/items",
        headers=auth_headers(tenant["owner_token"]),
        json={
            "category_id": cat.json()["id"],
            "name": "Grilled Salmon",
            "base_price": "20.00",
            "prep_time_minutes": 15,
        },
    )
    assert item.status_code == 201
    return item.json()["id"]


async def _place_order(
    client: AsyncClient,
    *,
    customer_token: str,
    branch_id: str,
    item_id: str,
    order_type: str,
) -> dict:
    payload: dict = {
        "branch_id": branch_id,
        "order_type": order_type,
        "items": [{"menu_item_id": item_id, "quantity": 1}],
    }
    if order_type == "dine_in":
        payload["dine_in_info"] = {"table_label": "T-12", "guest_count": 2}
    elif order_type == "takeaway":
        payload["pickup_info"] = {"contact_name": "Cust", "contact_phone": "555-0100"}
    else:
        payload["delivery_address"] = {
            "recipient_name": "Cust",
            "phone": "555-0100",
            "address_line": "10 Market St",
            "city": "Austin",
        }
    res = await client.post("/api/v1/orders", headers=auth_headers(customer_token), json=payload)
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_order_lifecycle_roles_concurrency_history_and_realtime_broker(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@ops.com",
        business_name="Ops Grill",
        business_slug="ops-grill",
    )
    t2 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@other-ops.com",
        business_name="Other Ops",
        business_slug="other-ops",
    )
    await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={"supports_delivery": True, "branch_config": {"tax_rate_percent": 10}},
    )
    item_id = await _create_simple_item(client, t1)

    manager_token, _ = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=t1["owner_token"],
        email="mgr@ops.com",
        role="manager",
        branch_id=t1["branch_id"],
    )
    kitchen_token, kitchen_uid = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="chef@ops.com",
        role="kitchen_staff",
        branch_id=t1["branch_id"],
    )
    waiter_token, waiter_uid = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="waiter@ops.com",
        role="waiter",
        branch_id=t1["branch_id"],
    )
    cashier_token, _ = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="cashier@ops.com",
        role="cashier",
        branch_id=t1["branch_id"],
    )
    cust_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "cust@ops.com",
            "password": "CustomerPassword123!",
            "full_name": "Order Customer",
        },
    )
    cust_token = cust_reg.json()["access_token"]
    cust_uid = cust_reg.json()["user"]["id"]

    # Register fake sockets to verify broker tenant/waiter/customer routing after DB commits
    from uuid import UUID

    kitchen_ws = _FakeWebSocket()
    waiter_ws = _FakeWebSocket()
    other_branch_ws = _FakeWebSocket()
    cust_ws = _FakeWebSocket()

    k_client = BranchSocketClient(
        websocket=kitchen_ws,
        user_id=UUID(kitchen_uid),
        roles=frozenset({RestaurantRole.KITCHEN_STAFF}),
    )
    w_client = BranchSocketClient(
        websocket=waiter_ws, user_id=UUID(waiter_uid), roles=frozenset({RestaurantRole.WAITER})
    )
    other_client = BranchSocketClient(
        websocket=other_branch_ws,
        user_id=UUID(kitchen_uid),
        roles=frozenset({RestaurantRole.OWNER}),
    )
    await realtime_broker.connect_branch(
        tenant_id=UUID(t1["tenant_id"]), branch_id=UUID(t1["branch_id"]), client=k_client
    )
    await realtime_broker.connect_branch(
        tenant_id=UUID(t1["tenant_id"]), branch_id=UUID(t1["branch_id"]), client=w_client
    )
    await realtime_broker.connect_branch(
        tenant_id=UUID(t2["tenant_id"]), branch_id=UUID(t2["branch_id"]), client=other_client
    )
    await realtime_broker.connect_customer(customer_user_id=UUID(cust_uid), websocket=cust_ws)

    base = f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}/orders"
    try:
        # 1. Dine-in lifecycle: placed -> accepted -> preparing -> ready -> served -> completed
        dine_in = await _place_order(
            client,
            customer_token=cust_token,
            branch_id=t1["branch_id"],
            item_id=item_id,
            order_type="dine_in",
        )
        assert dine_in["status"] == "placed"
        assert dine_in["version"] == 1
        assert len(dine_in["status_history"]) == 1
        assert any(e["event"] == "order.created" for e in kitchen_ws.sent)
        assert any(e["event"] == "order.created" for e in waiter_ws.sent)
        assert other_branch_ws.sent == []  # strict tenant isolation

        # Invalid jump: placed -> ready rejected
        bad_jump = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(kitchen_token),
            json={"target_status": "ready"},
        )
        assert bad_jump.status_code == 409

        # Kitchen accepts -> preparing -> ready
        acc = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(kitchen_token),
            json={"target_status": "accepted", "expected_version": 1},
        )
        assert acc.status_code == 200 and acc.json()["version"] == 2

        # Customer cannot cancel after restaurant accepts
        cust_cancel_late = await client.post(
            f"/api/v1/orders/{dine_in['id']}/cancel",
            headers=auth_headers(cust_token),
            json={"reason": "Changed mind"},
        )
        assert cust_cancel_late.status_code == 409

        # Stale optimistic concurrency version rejected with 409
        stale = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(kitchen_token),
            json={"target_status": "preparing", "expected_version": 1},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "concurrent_order_update"

        prep = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(kitchen_token),
            json={"target_status": "preparing", "expected_version": 2},
        )
        assert prep.status_code == 200

        ready = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(kitchen_token),
            json={"target_status": "ready", "expected_version": 3},
        )
        assert ready.status_code == 200

        # Waiter cannot move to preparing, CAN mark dine-in served and complete
        assert (
            await client.post(
                f"{base}/{dine_in['id']}/confirm-payment",
                headers=auth_headers(waiter_token),
            )
        ).status_code == 403

        served = await client.post(
            f"{base}/{dine_in['id']}/mark-served",
            headers=auth_headers(waiter_token),
            json={"expected_version": 4},
        )
        assert served.status_code == 200 and served.json()["served_at"] is not None

        # Cashier confirms payment manually
        paid = await client.post(
            f"{base}/{dine_in['id']}/confirm-payment",
            headers=auth_headers(cashier_token),
            json={"expected_version": 5},
        )
        assert paid.status_code == 200 and paid.json()["payment_status"] == "paid"

        done = await client.post(
            f"{base}/{dine_in['id']}/transition",
            headers=auth_headers(waiter_token),
            json={"target_status": "completed", "expected_version": 6},
        )
        assert done.status_code == 200 and done.json()["status"] == "completed"
        assert len(done.json()["status_history"]) == 7

        # 2. Delivery lifecycle: placed->accepted->preparing->ready->out_for_delivery->delivered
        waiter_ws.sent.clear()
        delivery = await _place_order(
            client,
            customer_token=cust_token,
            branch_id=t1["branch_id"],
            item_id=item_id,
            order_type="delivery",
        )
        # Waiter socket must NOT receive delivery events, waiter REST gets 403 on delivery order
        assert waiter_ws.sent == []
        assert (
            await client.get(f"{base}/{delivery['id']}", headers=auth_headers(waiter_token))
        ).status_code == 403

        for target in ["accepted", "preparing", "ready"]:
            r = await client.post(
                f"{base}/{delivery['id']}/transition",
                headers=auth_headers(kitchen_token),
                json={"target_status": target},
            )
            assert r.status_code == 200

        # Delivery cannot skip out_for_delivery directly to completed
        assert (
            await client.post(
                f"{base}/{delivery['id']}/transition",
                headers=auth_headers(cashier_token),
                json={"target_status": "completed"},
            )
        ).status_code == 409

        assert (
            await client.post(
                f"{base}/{delivery['id']}/transition",
                headers=auth_headers(cashier_token),
                json={"target_status": "out_for_delivery"},
            )
        ).status_code == 200
        assert (
            await client.post(
                f"{base}/{delivery['id']}/transition",
                headers=auth_headers(cashier_token),
                json={"target_status": "delivered"},
            )
        ).status_code == 200

        # 3. Rejection requires reason and is restricted to owner/manager
        reject_target = await _place_order(
            client,
            customer_token=cust_token,
            branch_id=t1["branch_id"],
            item_id=item_id,
            order_type="takeaway",
        )
        assert (
            await client.post(
                f"{base}/{reject_target['id']}/transition",
                headers=auth_headers(kitchen_token),
                json={"target_status": "rejected", "note": "Out of fish"},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{base}/{reject_target['id']}/transition",
                headers=auth_headers(manager_token),
                json={"target_status": "rejected", "note": ""},
            )
        ).status_code == 400
        assert (
            await client.post(
                f"{base}/{reject_target['id']}/transition",
                headers=auth_headers(manager_token),
                json={"target_status": "rejected", "note": "Sold out for tonight"},
            )
        ).status_code == 200

        # 4. Concurrent update race: two simultaneous accepts with expected_version=1
        race_order = await _place_order(
            client,
            customer_token=cust_token,
            branch_id=t1["branch_id"],
            item_id=item_id,
            order_type="takeaway",
        )
        r1, r2 = await asyncio.gather(
            client.post(
                f"{base}/{race_order['id']}/transition",
                headers=auth_headers(kitchen_token),
                json={"target_status": "accepted", "expected_version": 1},
            ),
            client.post(
                f"{base}/{race_order['id']}/transition",
                headers=auth_headers(manager_token),
                json={"target_status": "accepted", "expected_version": 1},
            ),
        )
        assert sorted([r1.status_code, r2.status_code]) == [200, 409]

        # 5. Customer cancel allowed while placed
        cancel_order = await _place_order(
            client,
            customer_token=cust_token,
            branch_id=t1["branch_id"],
            item_id=item_id,
            order_type="takeaway",
        )
        c_res = await client.post(
            f"/api/v1/orders/{cancel_order['id']}/cancel",
            headers=auth_headers(cust_token),
            json={"reason": "Ordered wrong branch"},
        )
        assert c_res.status_code == 200 and c_res.json()["status"] == "cancelled"

        # 6. Filtering, pagination, KDS, and stats endpoints
        kds = await client.get(f"{base}/kds", headers=auth_headers(kitchen_token))
        assert kds.status_code == 200
        assert len(kds.json()["incoming"]) == 1  # race_order

        filtered = await client.get(
            f"{base}?status=completed&order_type=dine_in&page=1&page_size=10",
            headers=auth_headers(manager_token),
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1

        stats = await client.get(f"{base}/stats", headers=auth_headers(manager_token))
        assert stats.status_code == 200
        assert stats.json()["completed_orders"] == 2
        assert stats.json()["rejected_or_cancelled_orders"] == 2
        assert stats.json()["paid_revenue"] == "22.00"

        # Waiter cannot access KDS or stats
        assert (
            await client.get(f"{base}/kds", headers=auth_headers(waiter_token))
        ).status_code == 403
        assert (
            await client.get(f"{base}/stats", headers=auth_headers(waiter_token))
        ).status_code == 403

        # Cross-tenant staff access blocked
        assert (
            await client.get(f"{base}/kds", headers=auth_headers(t2["owner_token"]))
        ).status_code == 403

        # Customer socket received updates for its own orders
        assert any(e["event"] == "order.accepted" for e in cust_ws.sent)
        assert any(e["event"] == "order.delivered" for e in cust_ws.sent)
        assert any(e["event"] == "order.cancelled" for e in cust_ws.sent)
    finally:
        await realtime_broker.disconnect_branch(
            tenant_id=UUID(t1["tenant_id"]), branch_id=UUID(t1["branch_id"]), client=k_client
        )
        await realtime_broker.disconnect_branch(
            tenant_id=UUID(t1["tenant_id"]), branch_id=UUID(t1["branch_id"]), client=w_client
        )
        await realtime_broker.disconnect_branch(
            tenant_id=UUID(t2["tenant_id"]), branch_id=UUID(t2["branch_id"]), client=other_client
        )
        await realtime_broker.disconnect_customer(
            customer_user_id=UUID(cust_uid), websocket=cust_ws
        )
