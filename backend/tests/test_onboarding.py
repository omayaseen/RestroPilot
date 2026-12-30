import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers, create_platform_admin


@pytest.mark.asyncio
async def test_restaurant_application_approval_suspend_reactivate(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await create_platform_admin(db_session)

    # Owner registers and submits pending application
    reg = await client.post(
        "/api/v1/onboarding/register-owner",
        json={
            "email": "owner@ember.com",
            "password": "OwnerPassword123!",
            "full_name": "Priya Owner",
            "business_name": "Ember Hospitality",
            "business_slug": "ember-hospitality",
            "brand_name": "Ember Grill",
            "branch_name": "Flagship",
            "branch_code": "FLG-01",
            "timezone": "UTC",
        },
    )
    assert reg.status_code == 201, reg.text
    owner_token = reg.json()["auth"]["access_token"]
    app_id = reg.json()["application"]["id"]
    assert reg.json()["application"]["status"] == "pending"
    assert reg.json()["auth"]["user"]["memberships"] == []

    # Non-admin cannot access admin endpoints
    non_admin_list = await client.get(
        "/api/v1/admin/applications",
        headers=auth_headers(owner_token),
    )
    assert non_admin_list.status_code == 403
    non_admin_approve = await client.post(
        f"/api/v1/admin/applications/{app_id}/approve",
        headers=auth_headers(owner_token),
    )
    assert non_admin_approve.status_code == 403

    # Owner can view their own pending application
    mine = await client.get(
        "/api/v1/onboarding/applications/me",
        headers=auth_headers(owner_token),
    )
    assert mine.status_code == 200
    assert len(mine.json()) == 1
    assert mine.json()[0]["status"] == "pending"

    # Platform Admin logs in and approves application
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@restropilot.local", "password": "AdminSecret123!"},
    )
    admin_token = admin_login.json()["access_token"]

    approved = await client.post(
        f"/api/v1/admin/applications/{app_id}/approve",
        headers=auth_headers(admin_token),
        json={"review_notes": "Verified business documents"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    tenant_id = approved.json()["tenant_id"]
    assert tenant_id is not None

    # Owner now has owner membership and can access tenant
    me = await client.get("/api/v1/auth/me", headers=auth_headers(owner_token))
    assert me.status_code == 200
    assert me.json()["memberships"][0]["role"] == "owner"
    assert me.json()["memberships"][0]["tenant_id"] == tenant_id

    ok_overview = await client.get(
        f"/api/v1/tenants/{tenant_id}",
        headers=auth_headers(owner_token),
    )
    assert ok_overview.status_code == 200

    # Double-approve rejected
    dup_approve = await client.post(
        f"/api/v1/admin/applications/{app_id}/approve",
        headers=auth_headers(admin_token),
    )
    assert dup_approve.status_code == 409

    # Suspend blocks tenant access immediately
    suspended = await client.post(
        f"/api/v1/admin/applications/{app_id}/suspend",
        headers=auth_headers(admin_token),
        json={"review_notes": "Compliance hold"},
    )
    assert suspended.status_code == 200
    assert suspended.json()["status"] == "suspended"

    blocked_overview = await client.get(
        f"/api/v1/tenants/{tenant_id}",
        headers=auth_headers(owner_token),
    )
    assert blocked_overview.status_code == 403
    assert blocked_overview.json()["error"]["code"] == "tenant_inactive"

    # Reactivate restores access
    reactivated = await client.post(
        f"/api/v1/admin/applications/{app_id}/approve",
        headers=auth_headers(admin_token),
        json={"review_notes": "Cleared hold"},
    )
    assert reactivated.status_code == 200
    assert reactivated.json()["status"] == "approved"

    restored = await client.get(
        f"/api/v1/tenants/{tenant_id}",
        headers=auth_headers(owner_token),
    )
    assert restored.status_code == 200


@pytest.mark.asyncio
async def test_application_rejection_allows_slug_reuse(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await create_platform_admin(db_session)
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@restropilot.local", "password": "AdminSecret123!"},
    )
    admin_token = admin_login.json()["access_token"]

    reg = await client.post(
        "/api/v1/onboarding/register-owner",
        json={
            "email": "rej@example.com",
            "password": "OwnerPassword123!",
            "full_name": "Rej Applicant",
            "business_name": "Nori House",
            "business_slug": "nori-house",
            "brand_name": "Nori",
            "branch_name": "HQ",
            "branch_code": "HQ-1",
        },
    )
    assert reg.status_code == 201
    app_id = reg.json()["application"]["id"]
    owner_token = reg.json()["auth"]["access_token"]

    # Reject requires non-empty notes
    bad_reject = await client.post(
        f"/api/v1/admin/applications/{app_id}/reject",
        headers=auth_headers(admin_token),
        json={"review_notes": "x"},
    )
    assert bad_reject.status_code == 422

    rejected = await client.post(
        f"/api/v1/admin/applications/{app_id}/reject",
        headers=auth_headers(admin_token),
        json={"review_notes": "Missing tax ID"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    # Reapplying with same slug after rejection succeeds
    reapply = await client.post(
        "/api/v1/onboarding/applications",
        headers=auth_headers(owner_token),
        json={
            "business_name": "Nori House",
            "business_slug": "nori-house",
            "brand_name": "Nori",
            "branch_name": "HQ",
            "branch_code": "HQ-1",
        },
    )
    assert reapply.status_code == 201
    assert reapply.json()["status"] == "pending"
