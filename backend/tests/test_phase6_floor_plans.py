from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers, register_and_approve_restaurant


async def _invite_and_accept_staff(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    branch_id: str,
    email: str,
    role: str,
    password: str = "StaffPass123!",
) -> str:
    inv_res = await client.post(
        f"/api/v1/tenants/{tenant_id}/invitations",
        headers=auth_headers(owner_token),
        json={"email": email, "role": role, "branch_id": branch_id},
    )
    assert inv_res.status_code == 201, inv_res.text
    raw_token = inv_res.json()["invite_token"]

    accept_res = await client.post(
        f"/api/v1/invitations/{raw_token}/accept",
        json={
            "full_name": f"{role.title()} User",
            "password": password,
        },
    )
    assert accept_res.status_code == 200, accept_res.text
    return accept_res.json()["auth"]["access_token"]


async def _create_orderable_menu_item(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    brand_id: str,
) -> str:
    cat = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/categories",
        headers=auth_headers(owner_token),
        json={"name": "Mains"},
    )
    assert cat.status_code == 201, cat.text
    cat_id = cat.json()["id"]

    item = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/items",
        headers=auth_headers(owner_token),
        json={
            "category_id": cat_id,
            "name": "Margherita Pizza",
            "base_price": "12.50",
            "prep_time_minutes": 15,
        },
    )
    assert item.status_code == 201, item.text
    return item.json()["id"]


async def _register_customer(client: AsyncClient, *, email: str = "diner@example.com") -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "CustomerPass123!",
            "full_name": "Happy Diner",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_floor_section_table_crud_and_duplicate_checks(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="fp_owner@example.com",
        business_name="Floor Bistro",
        business_slug="floor-bistro",
    )
    tid = setup["tenant_id"]
    bid = setup["branch_id"]
    headers = auth_headers(setup["owner_token"])

    # Create floor
    fl_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/floors",
        headers=headers,
        json={"name": "Ground Floor", "width": 1200, "height": 800},
    )
    assert fl_res.status_code == 201, fl_res.text
    floor_id = fl_res.json()["id"]

    # Create section
    sec_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/sections",
        headers=headers,
        json={
            "floor_id": floor_id,
            "name": "Main Hall",
            "section_type": "indoor",
            "pos_x": 40,
            "pos_y": 40,
            "width": 500,
            "height": 300,
        },
    )
    assert sec_res.status_code == 201, sec_res.text
    section_id = sec_res.json()["id"]

    # Create table T1
    t1_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables",
        headers=headers,
        json={
            "floor_id": floor_id,
            "section_id": section_id,
            "table_number": "T1",
            "capacity": 4,
            "shape": "round",
        },
    )
    assert t1_res.status_code == 201, t1_res.text
    t1_id = t1_res.json()["id"]

    # Case-insensitive duplicate rejected
    dup_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables",
        headers=headers,
        json={
            "floor_id": floor_id,
            "table_number": "t1",
            "capacity": 2,
        },
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "duplicate_table_number"

    # Update table
    upd_res = await client.patch(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{t1_id}",
        headers=headers,
        json={"capacity": 6, "rotation": 45},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["capacity"] == 6
    assert upd_res.json()["rotation"] == 45

    # Archive table allows reusing table number
    arch_res = await client.delete(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{t1_id}",
        headers=headers,
    )
    assert arch_res.status_code == 200
    assert arch_res.json()["archived_at"] is not None

    reuse_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables",
        headers=headers,
        json={"floor_id": floor_id, "table_number": "t1", "capacity": 2},
    )
    assert reuse_res.status_code == 201

    # Archive section clears section_id on table
    arch_sec = await client.delete(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/sections/{section_id}",
        headers=headers,
    )
    assert arch_sec.status_code == 200


@pytest.mark.asyncio
async def test_versioning_validation_concurrency_restore_and_swap(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="ver_owner@example.com",
        business_name="Version Bistro",
        business_slug="version-bistro",
    )
    tid = setup["tenant_id"]
    bid = setup["branch_id"]
    headers = auth_headers(setup["owner_token"])

    floor_id = str(uuid4())
    floor_2_id = str(uuid4())
    sec_id = str(uuid4())
    t1_id = str(uuid4())
    t2_id = str(uuid4())

    # Create draft v1
    draft_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
        headers=headers,
        json={"title": "Initial Layout"},
    )
    assert draft_res.status_code == 201, draft_res.text
    v1_id = draft_res.json()["id"]
    rev = draft_res.json()["edit_revision"]

    # Reject invalid snapshot: duplicate table number (case-insensitive)
    bad_dup = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}",
        headers=headers,
        json={
            "expected_edit_revision": rev,
            "layout_snapshot": {
                "floors": [{"id": floor_id, "name": "Ground"}],
                "sections": [],
                "tables": [
                    {
                        "id": t1_id,
                        "floor_id": floor_id,
                        "table_number": "A1",
                        "capacity": 4,
                        "pos_x": 100,
                        "pos_y": 100,
                        "width": 80,
                        "height": 80,
                    },
                    {
                        "id": t2_id,
                        "floor_id": floor_id,
                        "table_number": "a1",
                        "capacity": 2,
                        "pos_x": 220,
                        "pos_y": 100,
                        "width": 80,
                        "height": 80,
                    },
                ],
                "elements": [],
            },
        },
    )
    assert bad_dup.status_code == 422

    # Reject invalid snapshot: cross-floor section assignment
    bad_sec = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}",
        headers=headers,
        json={
            "expected_edit_revision": rev,
            "layout_snapshot": {
                "floors": [
                    {"id": floor_id, "name": "Ground"},
                    {"id": floor_2_id, "name": "Rooftop"},
                ],
                "sections": [
                    {
                        "id": sec_id,
                        "floor_id": floor_id,
                        "name": "Indoor",
                        "pos_x": 0,
                        "pos_y": 0,
                        "width": 300,
                        "height": 200,
                    }
                ],
                "tables": [
                    {
                        "id": t1_id,
                        "floor_id": floor_2_id,
                        "section_id": sec_id,
                        "table_number": "R1",
                        "capacity": 4,
                        "pos_x": 100,
                        "pos_y": 100,
                        "width": 80,
                        "height": 80,
                    }
                ],
                "elements": [],
            },
        },
    )
    assert bad_sec.status_code == 422

    # Valid snapshot save
    valid_snapshot = {
        "floors": [{"id": floor_id, "name": "Ground Floor", "width": 1200, "height": 800}],
        "sections": [
            {
                "id": sec_id,
                "floor_id": floor_id,
                "name": "Main Hall",
                "section_type": "indoor",
                "pos_x": 40,
                "pos_y": 40,
                "width": 600,
                "height": 400,
            }
        ],
        "tables": [
            {
                "id": t1_id,
                "floor_id": floor_id,
                "section_id": sec_id,
                "table_number": "T1",
                "capacity": 4,
                "shape": "square",
                "pos_x": 100,
                "pos_y": 100,
                "width": 80,
                "height": 80,
            },
            {
                "id": t2_id,
                "floor_id": floor_id,
                "section_id": sec_id,
                "table_number": "T2",
                "capacity": 6,
                "shape": "rectangle",
                "pos_x": 260,
                "pos_y": 100,
                "width": 120,
                "height": 80,
            },
        ],
        "elements": [
            {
                "id": str(uuid4()),
                "floor_id": floor_id,
                "element_type": "kitchen",
                "label": "Open Kitchen",
                "pos_x": 800,
                "pos_y": 40,
                "width": 300,
                "height": 180,
            }
        ],
    }

    save_ok = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}",
        headers=headers,
        json={"expected_edit_revision": rev, "layout_snapshot": valid_snapshot},
    )
    assert save_ok.status_code == 200, save_ok.text
    assert save_ok.json()["edit_revision"] == rev + 1

    # Optimistic concurrency conflict with stale expected_edit_revision
    stale_save = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}",
        headers=headers,
        json={"expected_edit_revision": rev, "layout_snapshot": valid_snapshot},
    )
    assert stale_save.status_code == 409
    assert stale_save.json()["error"]["code"] == "concurrent_floor_plan_update"

    # Publish v1
    pub_v1 = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}/publish",
        headers=headers,
        json={"expected_edit_revision": rev + 1},
    )
    assert pub_v1.status_code == 200, pub_v1.text
    assert pub_v1.json()["status"] == "published"
    assert pub_v1.json()["is_active_published"] is True

    # Editing published version is rejected
    edit_pub = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}",
        headers=headers,
        json={"expected_edit_revision": rev + 1, "layout_snapshot": valid_snapshot},
    )
    assert edit_pub.status_code == 409
    assert edit_pub.json()["error"]["code"] == "version_not_editable"

    # Create draft v2 and SWAP table labels T1 <-> T2
    d2_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
        headers=headers,
        json={"source_version_id": v1_id},
    )
    assert d2_res.status_code == 201
    v2_id = d2_res.json()["id"]
    swapped = d2_res.json()["layout_snapshot"]
    for t in swapped["tables"]:
        t["table_number"] = "T2" if t["id"] == t1_id else "T1"

    save_v2 = await client.put(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v2_id}",
        headers=headers,
        json={
            "expected_edit_revision": d2_res.json()["edit_revision"],
            "layout_snapshot": swapped,
        },
    )
    assert save_v2.status_code == 200

    pub_v2 = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v2_id}/publish",
        headers=headers,
        json={"expected_edit_revision": save_v2.json()["edit_revision"]},
    )
    assert pub_v2.status_code == 200, pub_v2.text
    assert pub_v2.json()["version_number"] == 2

    # Restore v1 immediately as v3
    restore_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{v1_id}/restore",
        headers=headers,
        json={"publish_immediately": True},
    )
    assert restore_res.status_code == 201, restore_res.text
    assert restore_res.json()["version_number"] == 3
    assert restore_res.json()["is_active_published"] is True
    assert restore_res.json()["restored_from_version_id"] == v1_id

    live_res = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=headers,
    )
    assert live_res.status_code == 200
    t_map = {t["table_id"]: t["table_number"] for t in live_res.json()["tables"]}
    assert t_map[t1_id] == "T1"
    assert t_map[t2_id] == "T2"


@pytest.mark.asyncio
async def test_live_status_derivation_historical_order_integrity_and_roles(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="live_owner@example.com",
        business_name="Live Bistro",
        business_slug="live-bistro",
    )
    tid = setup["tenant_id"]
    brand_id = setup["brand_id"]
    bid = setup["branch_id"]
    owner_token = setup["owner_token"]
    owner_headers = auth_headers(owner_token)

    manager_token = await _invite_and_accept_staff(
        client,
        owner_token=owner_token,
        tenant_id=tid,
        branch_id=bid,
        email="mgr@example.com",
        role="manager",
    )
    waiter_token = await _invite_and_accept_staff(
        client,
        owner_token=owner_token,
        tenant_id=tid,
        branch_id=bid,
        email="waiter@example.com",
        role="waiter",
    )
    kitchen_token = await _invite_and_accept_staff(
        client,
        owner_token=owner_token,
        tenant_id=tid,
        branch_id=bid,
        email="chef@example.com",
        role="kitchen_staff",
    )
    cashier_token = await _invite_and_accept_staff(
        client,
        owner_token=owner_token,
        tenant_id=tid,
        branch_id=bid,
        email="cashier@example.com",
        role="cashier",
    )

    # Publish a 1-table floor plan
    floor_id = str(uuid4())
    t1_id = str(uuid4())
    draft = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
        headers=owner_headers,
        json={
            "layout_snapshot": {
                "floors": [{"id": floor_id, "name": "Ground"}],
                "sections": [],
                "tables": [
                    {
                        "id": t1_id,
                        "floor_id": floor_id,
                        "table_number": "T10",
                        "capacity": 4,
                        "pos_x": 100,
                        "pos_y": 100,
                        "width": 80,
                        "height": 80,
                    }
                ],
                "elements": [],
            }
        },
    )
    assert draft.status_code == 201
    pub = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{draft.json()['id']}/publish",
        headers=owner_headers,
        json={"expected_edit_revision": draft.json()["edit_revision"]},
    )
    assert pub.status_code == 200

    # Role permission matrix checks
    for tok in (manager_token, waiter_token, kitchen_token, cashier_token):
        # All branch members can read live floor plan
        r_live = await client.get(
            f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
            headers=auth_headers(tok),
        )
        assert r_live.status_code == 200
        # Only Owner can create drafts or edit tables
        r_draft = await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
            headers=auth_headers(tok),
            json={},
        )
        assert r_draft.status_code == 403

    # Kitchen & Cashier cannot manually change table operational status
    for tok in (kitchen_token, cashier_token):
        r_status = await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{t1_id}/status",
            headers=auth_headers(tok),
            json={"status": "cleaning"},
        )
        assert r_status.status_code == 403

    # Waiter can set cleaning -> available
    w_clean = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{t1_id}/status",
        headers=auth_headers(waiter_token),
        json={"status": "cleaning"},
    )
    assert w_clean.status_code == 200
    assert w_clean.json()["live_status"] == "cleaning"

    w_avail = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{t1_id}/status",
        headers=auth_headers(waiter_token),
        json={"status": "available"},
    )
    assert w_avail.status_code == 200
    assert w_avail.json()["live_status"] == "available"

    # Place dine-in order referencing table T10 by table_id
    item_id = await _create_orderable_menu_item(
        client, owner_token=owner_token, tenant_id=tid, brand_id=brand_id
    )
    customer_token = await _register_customer(client)
    order_res = await client.post(
        "/api/v1/orders",
        headers=auth_headers(customer_token),
        json={
            "branch_id": bid,
            "order_type": "dine_in",
            "dine_in_info": {"table_id": t1_id, "table_label": "T10", "guest_count": 3},
            "items": [{"menu_item_id": item_id, "quantity": 1, "selected_option_ids": []}],
        },
    )
    assert order_res.status_code == 201, order_res.text
    order = order_res.json()
    order_id = order["id"]
    assert order["table_id"] == t1_id
    assert order["table_label"] == "T10"

    # Live status is occupied while order is placed
    live1 = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(waiter_token),
    )
    assert live1.json()["tables"][0]["live_status"] == "occupied"

    # Accept -> Preparing -> Ready => awaiting_service
    ver = order["version"]
    for target in ("accepted", "preparing", "ready"):
        tr = await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/transition",
            headers=auth_headers(manager_token),
            json={"target_status": target, "expected_version": ver},
        )
        assert tr.status_code == 200, tr.text
        ver = tr.json()["version"]

    live2 = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(waiter_token),
    )
    assert live2.json()["tables"][0]["live_status"] == "awaiting_service"

    # Mark served while unpaid => awaiting_payment
    srv = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/mark-served",
        headers=auth_headers(waiter_token),
        json={"expected_version": ver},
    )
    assert srv.status_code == 200, srv.text
    ver = srv.json()["version"]

    live3 = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(cashier_token),
    )
    assert live3.json()["tables"][0]["live_status"] == "awaiting_payment"

    # Confirm payment + complete => available
    paid = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/confirm-payment",
        headers=auth_headers(cashier_token),
        json={"expected_version": ver},
    )
    assert paid.status_code == 200
    ver = paid.json()["version"]

    comp = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/orders/{order_id}/transition",
        headers=auth_headers(cashier_token),
        json={"target_status": "completed", "expected_version": ver},
    )
    assert comp.status_code == 200

    live4 = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(owner_token),
    )
    assert live4.json()["tables"][0]["live_status"] == "available"

    # Publish a layout that removes T10 (soft-archive) -> historical order keeps table_id/label
    d_remove = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
        headers=owner_headers,
        json={
            "layout_snapshot": {
                "floors": [{"id": floor_id, "name": "Ground"}],
                "sections": [],
                "tables": [],
                "elements": [],
            }
        },
    )
    assert d_remove.status_code == 201
    p_remove = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{d_remove.json()['id']}/publish",
        headers=owner_headers,
        json={"expected_edit_revision": d_remove.json()["edit_revision"]},
    )
    assert p_remove.status_code == 200

    hist_order = await client.get(
        f"/api/v1/orders/{order_id}",
        headers=auth_headers(customer_token),
    )
    assert hist_order.status_code == 200
    assert hist_order.json()["table_id"] == t1_id
    assert hist_order.json()["table_label"] == "T10"


@pytest.mark.asyncio
async def test_cross_tenant_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    a = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="tenant_a_fp@example.com",
        business_name="Tenant A FP",
        business_slug="tenant-a-fp",
    )
    b = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="tenant_b_fp@example.com",
        business_name="Tenant B FP",
        business_slug="tenant-b-fp",
    )

    # Tenant B cannot read or mutate Tenant A's floor plan
    r_get = await client.get(
        f"/api/v1/tenants/{a['tenant_id']}/branches/{a['branch_id']}/floor-plan/live",
        headers=auth_headers(b["owner_token"]),
    )
    assert r_get.status_code == 403

    r_post = await client.post(
        f"/api/v1/tenants/{a['tenant_id']}/branches/{a['branch_id']}/floor-plan/draft",
        headers=auth_headers(b["owner_token"]),
        json={},
    )
    assert r_post.status_code == 403
