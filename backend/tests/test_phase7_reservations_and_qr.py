import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db_session
from app.main import app
from app.modules.qr_ordering.models import TableSession
from tests.conftest import TEST_DATABASE_URL, auth_headers, register_and_approve_restaurant


async def _invite_and_accept(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    branch_id: str,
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


async def _publish_tables(
    client: AsyncClient,
    *,
    owner_token: str,
    tenant_id: str,
    branch_id: str,
    tables: list[dict],
) -> tuple[str, list[str]]:
    floor_id = str(uuid4())
    sec_id = str(uuid4())
    table_payloads = []
    table_ids = []
    for idx, spec in enumerate(tables):
        tid = str(uuid4())
        table_ids.append(tid)
        table_payloads.append(
            {
                "id": tid,
                "floor_id": floor_id,
                "section_id": sec_id,
                "table_number": spec["table_number"],
                "capacity": spec["capacity"],
                "shape": "square",
                "pos_x": 80 + idx * 120,
                "pos_y": 80,
                "width": 80,
                "height": 80,
                "is_active": spec.get("is_active", True),
            }
        )

    draft = await client.post(
        f"/api/v1/tenants/{tenant_id}/branches/{branch_id}/floor-plan/draft",
        headers=auth_headers(owner_token),
        json={
            "layout_snapshot": {
                "floors": [{"id": floor_id, "name": "Ground Floor"}],
                "sections": [
                    {
                        "id": sec_id,
                        "floor_id": floor_id,
                        "name": "Main Hall",
                        "section_type": "indoor",
                        "pos_x": 20,
                        "pos_y": 20,
                        "width": 900,
                        "height": 500,
                    }
                ],
                "tables": table_payloads,
                "elements": [],
            }
        },
    )
    assert draft.status_code == 201, draft.text
    pub = await client.post(
        f"/api/v1/tenants/{tenant_id}/branches/{branch_id}/floor-plan/versions/{draft.json()['id']}/publish",
        headers=auth_headers(owner_token),
        json={"expected_edit_revision": draft.json()["edit_revision"]},
    )
    assert pub.status_code == 200, pub.text
    return floor_id, table_ids


async def _create_menu_item(
    client: AsyncClient, *, owner_token: str, tenant_id: str, brand_id: str
) -> str:
    cat = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/categories",
        headers=auth_headers(owner_token),
        json={"name": "Plates"},
    )
    assert cat.status_code == 201
    item = await client.post(
        f"/api/v1/tenants/{tenant_id}/brands/{brand_id}/menu/items",
        headers=auth_headers(owner_token),
        json={
            "category_id": cat.json()["id"],
            "name": "Truffle Pasta",
            "base_price": "18.00",
            "prep_time_minutes": 14,
        },
    )
    assert item.status_code == 201
    return item.json()["id"]


@pytest.mark.asyncio
async def test_reservation_availability_hours_multitable_overlap_and_buffer(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="res_owner@example.com",
        business_name="Reserve Bistro",
        business_slug="reserve-bistro",
    )
    tid, bid, owner_tok = setup["tenant_id"], setup["branch_id"], setup["owner_token"]

    # Configure operating hours: closed Mondays, open Tue-Sun 11:00-22:00, 90m dur, 15m buffer
    tomorrow = date.today() + timedelta(days=1)
    weekday_name = tomorrow.strftime("%A").lower()
    closed_day = (tomorrow + timedelta(days=1)).strftime("%A").lower()
    hours = {
        weekday_name: {"is_open": True, "open_time": "11:00", "close_time": "22:00"},
        closed_day: {"is_open": False},
    }
    patch_br = await client.patch(
        f"/api/v1/tenants/{tid}/branches/{bid}",
        headers=auth_headers(owner_tok),
        json={
            "operating_hours": hours,
            "branch_config": {
                "reservation_duration_minutes": 90,
                "reservation_buffer_minutes": 15,
                "reservation_slot_interval_minutes": 30,
                "reservation_max_party_size": 12,
                "reservation_auto_confirm": True,
            },
        },
    )
    assert patch_br.status_code == 200, patch_br.text

    _, table_ids = await _publish_tables(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        tables=[
            {"table_number": "T1", "capacity": 4},
            {"table_number": "T2", "capacity": 4},
            {"table_number": "T3", "capacity": 6, "is_active": False},  # inactive excluded
        ],
    )
    t1_id, t2_id, t3_inactive = table_ids

    # Closed day returns is_closed=True and no slots
    av_closed = await client.get(
        f"/api/v1/public/branches/{bid}/reservations/availability",
        params={"date": (tomorrow + timedelta(days=1)).isoformat(), "party_size": 2},
    )
    assert av_closed.status_code == 200
    assert av_closed.json()["is_closed"] is True
    assert av_closed.json()["slots"] == []

    # Open day for party of 6 combines T1 + T2 (and excludes inactive T3)
    av_six = await client.get(
        f"/api/v1/public/branches/{bid}/reservations/availability",
        params={"date": tomorrow.isoformat(), "party_size": 6},
    )
    assert av_six.status_code == 200
    slot_18 = next(s for s in av_six.json()["slots"] if s["start_time"] == "18:00")
    assert slot_18["is_available"] is True
    combo_ids = set(slot_18["combinations"][0]["table_ids"])
    assert combo_ids == {t1_id, t2_id}
    assert t3_inactive not in combo_ids

    # Customer cannot book inactive table T3
    cust_tok = await _register_customer(client, "guest1@example.com")
    bad_tbl = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "reservation_date": tomorrow.isoformat(),
            "start_time": "18:00",
            "party_size": 4,
            "preferred_table_ids": [t3_inactive],
            "customer_name": "Inactive Tester",
            "customer_phone": "555-1111",
        },
    )
    assert bad_tbl.status_code == 400

    # Outside operating hours rejected
    bad_time = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "reservation_date": tomorrow.isoformat(),
            "start_time": "21:30",
            "party_size": 2,
            "customer_name": "Late Guest",
            "customer_phone": "555-1112",
        },
    )
    assert bad_time.status_code == 400
    assert bad_time.json()["error"]["code"] == "outside_operating_hours"

    # Book T1 at 18:00 (ends 19:30, buffer until 19:45)
    b1 = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "reservation_date": tomorrow.isoformat(),
            "start_time": "18:00",
            "party_size": 4,
            "preferred_table_ids": [t1_id],
            "customer_name": "Alice Guest",
            "customer_phone": "555-2222",
        },
    )
    assert b1.status_code == 201, b1.text
    assert b1.json()["status"] == "confirmed"  # auto_confirm=True

    # Buffer overlap rejected: 19:30 touches 19:45 buffer window
    b_buf = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "reservation_date": tomorrow.isoformat(),
            "start_time": "19:30",
            "party_size": 4,
            "preferred_table_ids": [t1_id],
            "customer_name": "Buffer Guest",
            "customer_phone": "555-3333",
        },
    )
    assert b_buf.status_code == 409
    assert b_buf.json()["error"]["code"] == "table_already_reserved"

    # 20:00 succeeds after buffer clears
    b_ok = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "reservation_date": tomorrow.isoformat(),
            "start_time": "20:00",
            "party_size": 4,
            "preferred_table_ids": [t1_id],
            "customer_name": "After Buffer",
            "customer_phone": "555-4444",
        },
    )
    assert b_ok.status_code == 201, b_ok.text


@pytest.mark.asyncio
async def test_concurrent_reservations_only_one_wins(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="conc_owner@example.com",
        business_name="Race Bistro",
        business_slug="race-bistro",
    )
    tid, bid, owner_tok = setup["tenant_id"], setup["branch_id"], setup["owner_token"]
    await _publish_tables(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        tables=[{"table_number": "SOLO", "capacity": 4}],
    )
    c1 = await _register_customer(client, "racer1@example.com")
    c2 = await _register_customer(client, "racer2@example.com")
    target_date = (date.today() + timedelta(days=2)).isoformat()

    # Use real separate DB sessions per concurrent request to test PostgreSQL FOR UPDATE lock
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
                "branch_id": bid,
                "reservation_date": target_date,
                "start_time": "19:00",
                "party_size": 4,
                "customer_name": "Racer",
                "customer_phone": "555-9999",
            }
            r1, r2 = await asyncio.gather(
                ac.post("/api/v1/reservations", headers=auth_headers(c1), json=payload),
                ac.post("/api/v1/reservations", headers=auth_headers(c2), json=payload),
            )
    finally:
        if prev is not None:
            app.dependency_overrides[get_db_session] = prev
        else:
            app.dependency_overrides.pop(get_db_session, None)
        await conc_engine.dispose()

    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [201, 409], (r1.text, r2.text)


@pytest.mark.asyncio
async def test_reservation_roles_floor_integration_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    setup = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="ops_res_owner@example.com",
        business_name="Ops Bistro",
        business_slug="ops-bistro",
    )
    other = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="other_owner@example.com",
        business_name="Other Bistro",
        business_slug="other-bistro",
    )
    tid, bid, owner_tok = setup["tenant_id"], setup["branch_id"], setup["owner_token"]
    mgr_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        email="m@op.com",
        role="manager",
    )
    waiter_tok = await _invite_and_accept(
        client, owner_token=owner_tok, tenant_id=tid, branch_id=bid, email="w@op.com", role="waiter"
    )
    kitchen_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        email="k@op.com",
        role="kitchen_staff",
    )
    cashier_tok = await _invite_and_accept(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        email="c@op.com",
        role="cashier",
    )

    floor_id, table_ids = await _publish_tables(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        tables=[
            {"table_number": "R1", "capacity": 4},
            {"table_number": "R2", "capacity": 4},
        ],
    )
    r1_id, r2_id = table_ids

    # Customer 1 books a reservation soon (within default 120m upcoming window)
    now_utc = datetime.now(UTC)
    soon_local = (now_utc + timedelta(minutes=30)).replace(second=0, microsecond=0)
    # Round to clean minute that stays within default 09:00-22:00 hours
    res_date = soon_local.date().isoformat()
    start_str = "18:00"
    cust1 = await _register_customer(client, "cust1@op.com")
    cust2 = await _register_customer(client, "cust2@op.com")

    # Use staff reservation right now (in-slot window check bypassed by setting explicit hours)
    await client.patch(
        f"/api/v1/tenants/{tid}/branches/{bid}",
        headers=auth_headers(owner_tok),
        json={
            "operating_hours": {
                date.today().strftime("%A").lower(): {
                    "is_open": True,
                    "open_time": "00:00",
                    "close_time": "23:59",
                },
                (date.today() + timedelta(days=1)).strftime("%A").lower(): {
                    "is_open": True,
                    "open_time": "00:00",
                    "close_time": "23:59",
                },
            }
        },
    )
    start_soon = (datetime.now(UTC) + timedelta(minutes=30)).strftime("%H:%M")
    if (datetime.now(UTC) + timedelta(minutes=130)).date() != datetime.now(UTC).date():
        res_date = (datetime.now(UTC) + timedelta(days=1)).date().isoformat()
        start_str = "12:00"
    else:
        res_date = datetime.now(UTC).date().isoformat()
        start_str = start_soon

    created = await client.post(
        "/api/v1/reservations",
        headers=auth_headers(cust1),
        json={
            "branch_id": bid,
            "reservation_date": res_date,
            "start_time": start_str,
            "party_size": 4,
            "preferred_table_ids": [r1_id],
            "customer_name": "VIP Guest",
            "customer_phone": "555-7777",
        },
    )
    assert created.status_code == 201, created.text
    res_id = created.json()["id"]

    # Ownership & cross-tenant isolation
    assert (
        await client.get(f"/api/v1/reservations/{res_id}", headers=auth_headers(cust2))
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/tenants/{tid}/branches/{bid}/reservations",
            headers=auth_headers(other["owner_token"]),
        )
    ).status_code == 403

    # Kitchen & Cashier denied reservation access
    for tok in (kitchen_tok, cashier_tok):
        assert (
            await client.get(
                f"/api/v1/tenants/{tid}/branches/{bid}/reservations",
                headers=auth_headers(tok),
            )
        ).status_code == 403

    # Waiter can view and seat, but cannot confirm/cancel/reassign
    assert (
        await client.get(
            f"/api/v1/tenants/{tid}/branches/{bid}/reservations",
            headers=auth_headers(waiter_tok),
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/reservations/{res_id}/confirm",
            headers=auth_headers(waiter_tok),
        )
    ).status_code == 403

    # Manager confirms reservation
    conf = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/reservations/{res_id}/confirm",
        headers=auth_headers(mgr_tok),
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "confirmed"

    # Reassign table R1 -> R2
    reass = await client.patch(
        f"/api/v1/tenants/{tid}/branches/{bid}/reservations/{res_id}/tables",
        headers=auth_headers(mgr_tok),
        json={"table_ids": [r2_id]},
    )
    assert reass.status_code == 200, reass.text
    assert reass.json()["tables"][0]["table_number_snapshot"] == "R2"

    # If reservation is today within 120m window, R2 shows 'reserved' on live floor plan
    if res_date == datetime.now(UTC).date().isoformat():
        live_res = await client.get(
            f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
            headers=auth_headers(waiter_tok),
        )
        t_map = {t["table_id"]: t for t in live_res.json()["tables"]}
        assert t_map[r2_id]["live_status"] == "reserved"
        # Incompatible manual unavailable rejected
        bad_unavail = await client.post(
            f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{r2_id}/status",
            headers=auth_headers(mgr_tok),
            json={"status": "unavailable"},
        )
        assert bad_unavail.status_code == 409

    # Waiter seats reservation -> R2 becomes occupied
    seat = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/reservations/{res_id}/seat",
        headers=auth_headers(waiter_tok),
    )
    assert seat.status_code == 200, seat.text
    assert seat.json()["status"] == "seated"

    live_seated = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(waiter_tok),
    )
    t_map = {t["table_id"]: t for t in live_seated.json()["tables"]}
    assert t_map[r2_id]["live_status"] == "occupied"

    # Cannot manually mark occupied seated table as available
    bad_avail = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/tables/{r2_id}/status",
        headers=auth_headers(waiter_tok),
        json={"status": "available"},
    )
    assert bad_avail.status_code == 409

    # Manager completes reservation -> R2 returns to available
    comp = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/reservations/{res_id}/complete",
        headers=auth_headers(mgr_tok),
    )
    assert comp.status_code == 200, comp.text
    assert comp.json()["status"] == "completed"

    live_done = await client.get(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/live",
        headers=auth_headers(owner_tok),
    )
    t_map = {t["table_id"]: t for t in live_done.json()["tables"]}
    assert t_map[r2_id]["live_status"] == "available"

    # Archiving R2 via new floor plan publish preserves historical reservation snapshot
    d_arch = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/draft",
        headers=auth_headers(owner_tok),
        json={
            "layout_snapshot": {
                "floors": [{"id": floor_id, "name": "Ground"}],
                "sections": [],
                "tables": [],
                "elements": [],
            }
        },
    )
    assert d_arch.status_code == 201
    p_arch = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/floor-plan/versions/{d_arch.json()['id']}/publish",
        headers=auth_headers(owner_tok),
        json={"expected_edit_revision": d_arch.json()["edit_revision"]},
    )
    assert p_arch.status_code == 200

    hist = await client.get(f"/api/v1/reservations/{res_id}", headers=auth_headers(cust1))
    assert hist.status_code == 200
    assert hist.json()["tables"][0]["table_number_snapshot"] == "R2"


@pytest.mark.asyncio
async def test_qr_tokens_sessions_multi_order_revocation_and_expiry(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    a = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="qr_a@example.com",
        business_name="QR Bistro A",
        business_slug="qr-bistro-a",
    )
    b = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="qr_b@example.com",
        business_name="QR Bistro B",
        business_slug="qr-bistro-b",
    )
    tid, brand_id, bid, owner_tok = a["tenant_id"], a["brand_id"], a["branch_id"], a["owner_token"]
    item_id = await _create_menu_item(
        client, owner_token=owner_tok, tenant_id=tid, brand_id=brand_id
    )
    _, table_ids = await _publish_tables(
        client,
        owner_token=owner_tok,
        tenant_id=tid,
        branch_id=bid,
        tables=[{"table_number": "Q1", "capacity": 4}],
    )
    q1_id = table_ids[0]

    # Generate QR code
    qr_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/qr/tables/{q1_id}/generate",
        headers=auth_headers(owner_tok),
    )
    assert qr_res.status_code == 201, qr_res.text
    qr_tok = qr_res.json()["token"]

    # Public scan resolves verified context
    ctx_res = await client.get(f"/api/v1/public/qr/{qr_tok}")
    assert ctx_res.status_code == 200, ctx_res.text
    assert ctx_res.json()["table_number"] == "Q1"
    assert ctx_res.json()["branch_id"] == bid

    # Customer opens session and places TWO orders in the same table session
    cust_tok = await _register_customer(client, "qrdiner@example.com")
    sess_res = await client.post(f"/api/v1/public/qr/{qr_tok}/session")
    assert sess_res.status_code == 201, sess_res.text
    sess_token = sess_res.json()["session_token"]
    sess_id = sess_res.json()["session"]["id"]

    # Attempting to use Branch A's QR session against Branch B fails with 403
    cross_res = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": b["branch_id"],
            "order_type": "dine_in",
            "qr_session_token": sess_token,
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert cross_res.status_code == 403
    assert cross_res.json()["error"]["code"] == "qr_branch_mismatch"

    # Place order 1 (spoofed table_label is ignored; backend forces Q1)
    o1 = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "dine_in",
            "qr_session_token": sess_token,
            "dine_in_info": {"table_label": "SPOOFED-99", "guest_count": 2},
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert o1.status_code == 201, o1.text
    assert o1.json()["table_id"] == q1_id
    assert o1.json()["table_label"] == "Q1"
    assert o1.json()["table_session_id"] == sess_id

    # Place order 2 in the SAME session without dine_in_info
    o2 = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "dine_in",
            "qr_session_token": sess_token,
            "items": [{"menu_item_id": item_id, "quantity": 2}],
        },
    )
    assert o2.status_code == 201, o2.text
    assert o2.json()["table_session_id"] == sess_id

    sess_info = await client.get(f"/api/v1/public/qr/sessions/{sess_token}")
    assert sess_info.status_code == 200
    assert sess_info.json()["session"]["order_count"] == 2

    # Close session -> stale session cannot place another order (410)
    close_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/qr/sessions/{sess_id}/close",
        headers=auth_headers(owner_tok),
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"

    stale_ord = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "dine_in",
            "qr_session_token": sess_token,
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert stale_ord.status_code == 410
    assert stale_ord.json()["error"]["code"] == "qr_session_closed"

    # Re-open new session and force expiry in DB -> rejected with 410 qr_session_expired
    sess2_res = await client.post(f"/api/v1/public/qr/{qr_tok}/session")
    assert sess2_res.status_code == 201
    sess2_tok = sess2_res.json()["session_token"]
    sess2_id = sess2_res.json()["session"]["id"]

    db_sess2 = (
        await db_session.execute(select(TableSession).where(TableSession.id == sess2_id))
    ).scalar_one()
    db_sess2.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()

    exp_ord = await client.post(
        "/api/v1/orders",
        headers=auth_headers(cust_tok),
        json={
            "branch_id": bid,
            "order_type": "dine_in",
            "qr_session_token": sess2_tok,
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    )
    assert exp_ord.status_code == 410
    assert exp_ord.json()["error"]["code"] == "qr_session_expired"

    # Revoking QR code blocks future scans (410)
    rev_res = await client.post(
        f"/api/v1/tenants/{tid}/branches/{bid}/qr/tables/{q1_id}/revoke",
        headers=auth_headers(owner_tok),
    )
    assert rev_res.status_code == 200
    assert (await client.get(f"/api/v1/public/qr/{qr_tok}")).status_code == 410
