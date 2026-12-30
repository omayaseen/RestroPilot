from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.staff.models import StaffInvitation
from tests.conftest import auth_headers, register_and_approve_restaurant


@pytest.mark.asyncio
async def test_invitation_lifecycle_expiry_and_guards(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@inv.com",
        business_name="Invite Kitchen",
        business_slug="invite-kitchen",
    )

    # Branch-required role without branch_id is rejected
    missing_branch = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(t1["owner_token"]),
        json={"email": "chef@inv.com", "role": "kitchen_staff", "branch_id": None},
    )
    assert missing_branch.status_code == 400

    # Invalid token preview returns 404
    assert (await client.get("/api/v1/invitations/not-a-real-token")).status_code == 404

    # Create invitation; ensure raw token is NOT stored in DB
    inv_res = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(t1["owner_token"]),
        json={
            "email": "chef@inv.com",
            "role": "kitchen_staff",
            "branch_id": t1["branch_id"],
            "expires_in_hours": 24,
        },
    )
    assert inv_res.status_code == 201
    raw_token = inv_res.json()["invite_token"]
    inv_id = inv_res.json()["id"]

    stored = (
        await db_session.execute(
            select(StaffInvitation).where(StaffInvitation.email == "chef@inv.com")
        )
    ).scalar_one()
    assert stored.token_hash != raw_token

    # Revoke blocks acceptance
    revoked = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations/{inv_id}/revoke",
        headers=auth_headers(t1["owner_token"]),
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    accept_revoked = await client.post(
        f"/api/v1/invitations/{raw_token}/accept",
        json={"full_name": "Chef", "password": "ChefPassword123!"},
    )
    assert accept_revoked.status_code == 410
    assert accept_revoked.json()["error"]["code"] == "invitation_revoked"

    # Expired invitation returns 410 and marks status expired
    inv_exp = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(t1["owner_token"]),
        json={
            "email": "exp@inv.com",
            "role": "waiter",
            "branch_id": t1["branch_id"],
            "expires_in_hours": 1,
        },
    )
    assert inv_exp.status_code == 201
    exp_token = inv_exp.json()["invite_token"]
    exp_row = (
        await db_session.execute(
            select(StaffInvitation).where(StaffInvitation.email == "exp@inv.com")
        )
    ).scalar_one()
    exp_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()

    preview_exp = await client.get(f"/api/v1/invitations/{exp_token}")
    assert preview_exp.status_code == 200
    assert preview_exp.json()["status"] == "expired"

    accept_exp = await client.post(
        f"/api/v1/invitations/{exp_token}/accept",
        json={"full_name": "Late Waiter", "password": "WaiterPassword123!"},
    )
    assert accept_exp.status_code == 410
    assert accept_exp.json()["error"]["code"] == "invitation_expired"

    # Existing global customer invited: unauth accept requires sign-in, wrong email gets 403
    cust_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "existing@inv.com",
            "password": "CustPassword123!",
            "full_name": "Existing Customer",
        },
    )
    cust_token = cust_reg.json()["access_token"]

    inv_exist = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(t1["owner_token"]),
        json={
            "email": "existing@inv.com",
            "role": "cashier",
            "branch_id": t1["branch_id"],
        },
    )
    assert inv_exist.status_code == 201
    exist_token = inv_exist.json()["invite_token"]

    unauth_accept = await client.post(
        f"/api/v1/invitations/{exist_token}/accept",
        json={"full_name": "Spoof", "password": "SpoofPassword123!"},
    )
    assert unauth_accept.status_code == 409
    assert unauth_accept.json()["error"]["code"] == "account_exists_login_required"

    wrong_email_accept = await client.post(
        f"/api/v1/invitations/{exist_token}/accept",
        headers=auth_headers(t1["owner_token"]),
        json={},
    )
    assert wrong_email_accept.status_code == 403
    assert wrong_email_accept.json()["error"]["code"] == "email_mismatch"

    ok_accept = await client.post(
        f"/api/v1/invitations/{exist_token}/accept",
        headers=auth_headers(cust_token),
        json={},
    )
    assert ok_accept.status_code == 200
    assert ok_accept.json()["role"] == "cashier"

    # Double acceptance rejected
    double_accept = await client.post(
        f"/api/v1/invitations/{exist_token}/accept",
        headers=auth_headers(cust_token),
        json={},
    )
    assert double_accept.status_code == 409
    assert double_accept.json()["error"]["code"] == "invitation_already_accepted"
