import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers, register_and_approve_restaurant


async def _invite_and_accept(
    client: AsyncClient,
    *,
    tenant_id: str,
    inviter_token: str,
    email: str,
    role: str,
    branch_id: str | None,
) -> str:
    inv = await client.post(
        f"/api/v1/tenants/{tenant_id}/invitations",
        headers=auth_headers(inviter_token),
        json={"email": email, "role": role, "branch_id": branch_id},
    )
    assert inv.status_code == 201, inv.text
    raw_token = inv.json()["invite_token"]

    acc = await client.post(
        f"/api/v1/invitations/{raw_token}/accept",
        json={"full_name": f"{role} user", "password": "StaffPassword123!"},
    )
    assert acc.status_code == 200, acc.text
    return acc.json()["auth"]["access_token"]


@pytest.mark.asyncio
async def test_all_roles_and_cross_tenant_branch_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner1@t1.com",
        business_name="Tenant One Bistro",
        business_slug="tenant-one-bistro",
        branch_name="T1 Branch A",
        branch_code="T1-A",
    )
    t2 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner2@t2.com",
        business_name="Tenant Two Diner",
        business_slug="tenant-two-diner",
        branch_name="T2 Branch X",
        branch_code="T2-X",
    )

    # Create second branch in Tenant 1
    b2_res = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches",
        headers=auth_headers(t1["owner_token"]),
        json={
            "brand_id": t1["brand_id"],
            "name": "T1 Branch B",
            "code": "T1-B",
            "timezone": "UTC",
        },
    )
    assert b2_res.status_code == 201
    t1_branch_b = b2_res.json()["id"]

    # Cross-tenant payload tampering: Owner 1 tries to create a branch using Tenant 2's brand_id
    cross_brand = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches",
        headers=auth_headers(t1["owner_token"]),
        json={
            "brand_id": t2["brand_id"],
            "name": "Injected",
            "code": "INJ-1",
            "timezone": "UTC",
        },
    )
    assert cross_brand.status_code == 404

    # Cross-tenant URL tampering: Owner 1 tries to access Tenant 2's overview & branches
    assert (
        await client.get(
            f"/api/v1/tenants/{t2['tenant_id']}",
            headers=auth_headers(t1["owner_token"]),
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}/branches/{t2['branch_id']}/overview",
            headers=auth_headers(t1["owner_token"]),
        )
    ).status_code == 404

    # Platform Admin is strictly separate from restaurant staff roles
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}",
            headers=auth_headers(t1["admin_token"]),
        )
    ).status_code == 403

    # Onboard all non-owner roles inside T1 Branch A
    manager_token = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=t1["owner_token"],
        email="manager@t1.com",
        role="manager",
        branch_id=t1["branch_id"],
    )
    kitchen_token = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="kitchen@t1.com",
        role="kitchen_staff",
        branch_id=t1["branch_id"],
    )
    waiter_token = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="waiter@t1.com",
        role="waiter",
        branch_id=t1["branch_id"],
    )
    cashier_token = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=manager_token,
        email="cashier@t1.com",
        role="cashier",
        branch_id=t1["branch_id"],
    )

    base = f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}"

    # Kitchen staff permissions
    assert (
        await client.get(f"{base}/kitchen", headers=auth_headers(kitchen_token))
    ).status_code == 200
    assert (
        await client.get(f"{base}/service", headers=auth_headers(kitchen_token))
    ).status_code == 403
    assert (
        await client.get(f"{base}/billing", headers=auth_headers(kitchen_token))
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}/staff",
            headers=auth_headers(kitchen_token),
        )
    ).status_code == 403

    # Waiter permissions
    assert (
        await client.get(f"{base}/service", headers=auth_headers(waiter_token))
    ).status_code == 200
    assert (
        await client.get(f"{base}/kitchen", headers=auth_headers(waiter_token))
    ).status_code == 403
    assert (
        await client.get(f"{base}/billing", headers=auth_headers(waiter_token))
    ).status_code == 403

    # Cashier permissions
    assert (
        await client.get(f"{base}/billing", headers=auth_headers(cashier_token))
    ).status_code == 200
    assert (
        await client.get(f"{base}/kitchen", headers=auth_headers(cashier_token))
    ).status_code == 403
    assert (
        await client.get(f"{base}/service", headers=auth_headers(cashier_token))
    ).status_code == 403

    # Branch manager permissions & cross-branch denial
    assert (
        await client.get(f"{base}/kitchen", headers=auth_headers(manager_token))
    ).status_code == 200
    assert (
        await client.get(f"{base}/service", headers=auth_headers(manager_token))
    ).status_code == 200
    assert (
        await client.get(f"{base}/billing", headers=auth_headers(manager_token))
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1_branch_b}/overview",
            headers=auth_headers(manager_token),
        )
    ).status_code == 403

    # Privilege escalation: branch manager cannot invite owner, tenant-wide manager, or other branch
    esc_owner = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(manager_token),
        json={"email": "evil-owner@t1.com", "role": "owner", "branch_id": None},
    )
    assert esc_owner.status_code == 403

    esc_mgr = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(manager_token),
        json={"email": "evil-mgr@t1.com", "role": "manager", "branch_id": None},
    )
    assert esc_mgr.status_code == 403

    esc_other_branch = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/invitations",
        headers=auth_headers(manager_token),
        json={"email": "evil-waiter@t1.com", "role": "waiter", "branch_id": t1_branch_b},
    )
    assert esc_other_branch.status_code == 403

    # Branch manager cannot create new brands or branches
    assert (
        await client.post(
            f"/api/v1/tenants/{t1['tenant_id']}/brands",
            headers=auth_headers(manager_token),
            json={"name": "Rogue", "slug": "rogue"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/tenants/{t1['tenant_id']}/branches",
            headers=auth_headers(manager_token),
            json={
                "brand_id": t1["brand_id"],
                "name": "Rogue Branch",
                "code": "ROG-1",
                "timezone": "UTC",
            },
        )
    ).status_code == 403
