import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers, register_and_approve_restaurant


@pytest.mark.asyncio
async def test_shared_menu_crud_overrides_variants_and_pricing_validation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    t1 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@menu.com",
        business_name="Nori Kitchen",
        business_slug="nori-kitchen",
        branch_name="North",
        branch_code="NORTH-1",
    )
    t2 = await register_and_approve_restaurant(
        client,
        db_session,
        owner_email="owner@other-menu.com",
        business_name="Other Kitchen",
        business_slug="other-kitchen",
    )

    # Create a second branch inheriting the same brand menu
    b2_res = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches",
        headers=auth_headers(t1["owner_token"]),
        json={
            "brand_id": t1["brand_id"],
            "name": "South",
            "code": "SOUTH-1",
            "timezone": "UTC",
        },
    )
    assert b2_res.status_code == 201
    branch_north = t1["branch_id"]
    branch_south = b2_res.json()["id"]

    # Create and reorder categories
    c1 = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/categories",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Starters", "sort_order": 0},
    )
    c2 = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/categories",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Mains", "sort_order": 1},
    )
    assert c1.status_code == 201 and c2.status_code == 201
    cat_starters = c1.json()["id"]
    cat_mains = c2.json()["id"]

    reordered = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/categories/reorder",
        headers=auth_headers(t1["owner_token"]),
        json={"ordered_ids": [cat_mains, cat_starters]},
    )
    assert reordered.status_code == 200
    assert [c["id"] for c in reordered.json()] == [cat_mains, cat_starters]

    # Create items and reorder inside category
    i1 = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items",
        headers=auth_headers(t1["owner_token"]),
        json={
            "category_id": cat_mains,
            "name": "Ramen Bowl",
            "description": "Rich miso broth",
            "base_price": "14.00",
            "prep_time_minutes": 18,
            "dietary_labels": ["vegetarian", "spicy"],
            "image_urls": ["https://example.com/ramen.jpg"],
        },
    )
    i2 = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items",
        headers=auth_headers(t1["owner_token"]),
        json={
            "category_id": cat_mains,
            "name": "Katsu Curry",
            "base_price": "16.00",
            "prep_time_minutes": 20,
        },
    )
    assert i1.status_code == 201 and i2.status_code == 201
    ramen_id = i1.json()["id"]
    katsu_id = i2.json()["id"]

    item_reorder = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/reorder",
        headers=auth_headers(t1["owner_token"]),
        json={"category_id": cat_mains, "ordered_ids": [katsu_id, ramen_id]},
    )
    assert item_reorder.status_code == 200
    assert [i["id"] for i in item_reorder.json()] == [katsu_id, ramen_id]

    # Variant group (required, 1..1) with inline options
    size_group = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{ramen_id}/option-groups",
        headers=auth_headers(t1["owner_token"]),
        json={
            "name": "Bowl Size",
            "group_type": "variant",
            "is_required": True,
            "min_selections": 1,
            "max_selections": 1,
            "options": [
                {"name": "Regular", "price_adjustment": "0.00", "is_default": True},
                {"name": "Large", "price_adjustment": "3.00"},
            ],
        },
    )
    assert size_group.status_code == 201, size_group.text
    size_opts = {o["name"]: o["id"] for o in size_group.json()["options"]}

    # Add-on group (optional, 0..2)
    addon_group = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{ramen_id}/option-groups",
        headers=auth_headers(t1["owner_token"]),
        json={
            "name": "Extra Toppings",
            "group_type": "addon",
            "is_required": False,
            "min_selections": 0,
            "max_selections": 2,
            "options": [
                {"name": "Soft Egg", "price_adjustment": "2.00"},
                {"name": "Corn", "price_adjustment": "1.00"},
                {"name": "Chili Oil", "price_adjustment": "0.50"},
            ],
        },
    )
    assert addon_group.status_code == 201, addon_group.text
    addon_opts = {o["name"]: o["id"] for o in addon_group.json()["options"]}

    # Negative add-on price rejected
    bad_addon = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/option-groups/{addon_group.json()['id']}/options",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Bad Discount", "price_adjustment": "-1.00"},
    )
    assert bad_addon.status_code == 400

    # Branch North overrides Ramen price to 18.50 and disables Chili Oil
    ov_item = await client.put(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu/items/{ramen_id}/override",
        headers=auth_headers(t1["owner_token"]),
        json={
            "price_override": "18.50",
            "prep_time_override_minutes": 12,
            "branch_config": {"station": "noodle-bar"},
        },
    )
    assert ov_item.status_code == 200

    chili_id = addon_opts["Chili Oil"]
    ov_opt = await client.put(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu/options/{chili_id}/override",
        headers=auth_headers(t1["owner_token"]),
        json={"is_available_override": False},
    )
    assert ov_opt.status_code == 200

    # Publishing a shared brand menu update MUST NOT overwrite Branch North's overrides
    upd_shared = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{ramen_id}",
        headers=auth_headers(t1["owner_token"]),
        json={"name": "Signature Ramen Bowl", "base_price": "15.00"},
    )
    assert upd_shared.status_code == 200
    assert upd_shared.json()["version"] == 4

    north_menu = await client.get(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu",
        headers=auth_headers(t1["owner_token"]),
    )
    south_menu = await client.get(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_south}/menu",
        headers=auth_headers(t1["owner_token"]),
    )
    assert north_menu.status_code == 200 and south_menu.status_code == 200

    north_ramen = next(
        i for c in north_menu.json()["categories"] for i in c["items"] if i["id"] == ramen_id
    )
    south_ramen = next(
        i for c in south_menu.json()["categories"] for i in c["items"] if i["id"] == ramen_id
    )
    assert north_ramen["name"] == "Signature Ramen Bowl"  # inherits updated name
    assert north_ramen["effective_price"] == "18.50"  # preserves branch override!
    assert north_ramen["effective_prep_time_minutes"] == 12
    assert south_ramen["effective_price"] == "15.00"  # inherits new brand base price!

    # Pricing & selection validation on Branch North:
    # Missing required variant -> 400
    missing_req = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu/items/{ramen_id}/validate-selection",
        headers=auth_headers(t1["owner_token"]),
        json={"quantity": 1, "selected_option_ids": []},
    )
    assert missing_req.status_code == 400
    assert missing_req.json()["error"]["code"] == "min_selections_not_met"

    # Unavailable overridden option -> 400
    unavail_opt = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu/items/{ramen_id}/validate-selection",
        headers=auth_headers(t1["owner_token"]),
        json={
            "quantity": 1,
            "selected_option_ids": [size_opts["Regular"], addon_opts["Chili Oil"]],
        },
    )
    assert unavail_opt.status_code == 400
    assert unavail_opt.json()["error"]["code"] == "option_unavailable"

    # Valid selection: North effective 18.50 + Large 3.00 + Soft Egg 2.00 = 23.50 * 2 = 47.00
    valid_north = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_north}/menu/items/{ramen_id}/validate-selection",
        headers=auth_headers(t1["owner_token"]),
        json={
            "quantity": 2,
            "selected_option_ids": [size_opts["Large"], addon_opts["Soft Egg"]],
        },
    )
    assert valid_north.status_code == 200, valid_north.text
    assert valid_north.json()["base_unit_price"] == "18.50"
    assert valid_north.json()["options_total"] == "5.00"
    assert valid_north.json()["unit_price"] == "23.50"
    assert valid_north.json()["line_total"] == "47.00"

    # Same selection on South uses brand base price 15.00 + 5.00 = 20.00 * 2 = 40.00
    valid_south = await client.post(
        f"/api/v1/tenants/{t1['tenant_id']}/branches/{branch_south}/menu/items/{ramen_id}/validate-selection",
        headers=auth_headers(t1["owner_token"]),
        json={
            "quantity": 2,
            "selected_option_ids": [size_opts["Large"], addon_opts["Soft Egg"]],
        },
    )
    assert valid_south.status_code == 200
    assert valid_south.json()["line_total"] == "40.00"

    # Archive item preserves row in include_archived=true and hides from public menu
    archived = await client.patch(
        f"/api/v1/tenants/{t1['tenant_id']}/brands/{t1['brand_id']}/menu/items/{katsu_id}",
        headers=auth_headers(t1["owner_token"]),
        json={"archived": True},
    )
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None

    pub_menu = await client.get(f"/api/v1/public/branches/{branch_north}/menu")
    assert pub_menu.status_code == 200
    pub_item_ids = [i["id"] for c in pub_menu.json()["categories"] for i in c["items"]]
    assert katsu_id not in pub_item_ids
    assert ramen_id in pub_item_ids

    # Cross-tenant override attempt blocked
    cross_ov = await client.put(
        f"/api/v1/tenants/{t2['tenant_id']}/branches/{t2['branch_id']}/menu/items/{ramen_id}/override",
        headers=auth_headers(t2["owner_token"]),
        json={"price_override": "1.00"},
    )
    assert cross_ov.status_code == 404
