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
    acc = await client.post(
        f"/api/v1/invitations/{inv.json()['invite_token']}/accept",
        json={"full_name": f"{role} user", "password": "StaffPassword123!"},
    )
    assert acc.status_code == 200, acc.text
    return acc.json()["auth"]["access_token"]


@pytest.mark.asyncio
async def test_brand_and_branch_crud_and_public_profile(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@brands.com",
        business_name="Ember Group",
        business_slug="ember-group",
        brand_name="Ember Grill",
        branch_name="Downtown",
        branch_code="DT-01",
    )
    t2 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@otherbrands.com",
        business_name="Other Group",
        business_slug="other-group",
    )

    # Update brand profile
    upd_brand = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={
            "description": "Wood-fired dining experience",
            "logo_url": "https://example.com/ember.png",
            "contact_email": "hello@ember.com",
            "contact_phone": "+15550111",
            "website_url": "https://ember.com",
            "cuisine_types": ["Grill", "Mediterranean", "grill"],
            "is_public": True,
        },
    )
    assert upd_brand.status_code == 200, upd_brand.text
    brand_data = upd_brand.json()
    assert brand_data["description"] == "Wood-fired dining experience"
    assert brand_data["cuisine_types"] == ["Grill", "Mediterranean"]  # deduplicated

    # Public catalog reflects updated brand
    pub_list = await client.get("/api/v1/public/brands")
    assert pub_list.status_code == 200
    assert any(b["slug"] == "ember-group" for b in pub_list.json())

    pub_detail = await client.get("/api/v1/public/brands/ember-group")
    assert pub_detail.status_code == 200
    assert pub_detail.json()["contact_email"] == "hello@ember.com"
    assert len(pub_detail.json()["branches"]) == 1

    # Invalid operating hours rejected
    bad_hours = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={
            "operating_hours": {
                "monday": {"is_open": True, "open_time": "22:00", "close_time": "09:00"}
            }
        },
    )
    assert bad_hours.status_code == 422

    # Update branch details, hours, ordering availability, and config
    upd_branch = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={
            "address_line": "123 Main St",
            "city": "Austin",
            "state_region": "TX",
            "postal_code": "78701",
            "country_code": "us",
            "contact_phone": "+15550122",
            "operating_hours": {
                "monday": {"is_open": True, "open_time": "10:00", "close_time": "22:00"},
                "sunday": {"is_open": False, "open_time": None, "close_time": None},
            },
            "is_ordering_enabled": True,
            "supports_delivery": True,
            "branch_config": {"currency_code": "USD", "tax_rate_percent": 8.25},
        },
    )
    assert upd_branch.status_code == 200, upd_branch.text
    b_data = upd_branch.json()
    assert b_data["city"] == "Austin"
    assert b_data["country_code"] == "US"
    assert b_data["supports_delivery"] is True
    assert b_data["branch_config"]["tax_rate_percent"] == 8.25

    # Branch manager can edit their own branch config/hours, CANNOT deactivate or edit brand
    mgr_token = await _invite_and_accept(
        client,
        tenant_id=t1["tenant_id"],
        inviter_token=t1["owner_token"],
        email="bmgr@brands.com",
        role="manager",
        branch_id=t1["branch_id"],
    )
    mgr_edit_ok = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}",
        headers=auth_headers(mgr_token),
        json={"is_ordering_enabled": False},
    )
    assert mgr_edit_ok.status_code == 200
    assert mgr_edit_ok.json()["is_ordering_enabled"] is False

    mgr_deact_denied = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}/deactivate",
        headers=auth_headers(mgr_token),
    )
    assert mgr_deact_denied.status_code == 403

    mgr_brand_denied = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}",
        headers=auth_headers(mgr_token),
        json={"name": "Hijacked"},
    )
    assert mgr_brand_denied.status_code == 403

    # Owner deactivates branch -> hidden from public brand detail & ordering disabled
    deact = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{t1['branch_id']}/deactivate",
        headers=auth_headers(t1["owner_token"]),
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert deact.json()["is_ordering_enabled"] is False

    pub_after_deact = await client.get("/api/v1/public/brands/ember-group")
    assert pub_after_deact.status_code == 200
    assert len(pub_after_deact.json()["branches"]) == 0

    # Cross-tenant brand update blocked
    cross = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t2['brand_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Cross"},
    )
    assert cross.status_code == 404
    assert (
        await client.patch(
            f"/api/v1/tenants/{t2['tenant_id']}/brands/{t2['brand_id']}",
            headers=auth_headers(t1["owner_token"]),
            json={"name": "Cross"},
        )
    ).status_code == 403

    # Private brand hidden from public endpoints
    await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}",
        headers=auth_headers(t1["owner_token"]),
        json={"is_public": False},
    )
    assert (await client.get("/api/v1/public/brands/ember-group")).status_code == 404
