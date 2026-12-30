import os
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db_session
from app.core.security import hash_password
from app.main import app
from app.modules.identity.models import User

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a clean PostgreSQL session per test (skips if no DB URL is configured)."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL / DATABASE_URL not set for PostgreSQL integration tests")

    test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with test_engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE TABLE payment_webhook_events, payment_transactions, "
                "inventory_adjustments, branch_menu_item_inventory, "
                "order_status_history, order_item_options, order_items, orders, "
                "reservation_tables, table_sessions, table_qr_codes, reservations, "
                "floor_plan_versions, dining_tables, dining_sections, floors, "
                "branch_menu_option_overrides, branch_menu_item_overrides, "
                "menu_options, menu_option_groups, menu_items, menu_categories, "
                "staff_invitations, restaurant_applications, refresh_tokens, "
                "restaurant_memberships, branches, brands, tenants, users RESTART IDENTITY CASCADE"
            )
        )

    async with session_factory() as session:
        yield session

    await test_engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an HTTPX AsyncClient wired to the FastAPI app using the test DB session."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.clear()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_platform_admin(
    db_session: AsyncSession,
    *,
    email: str = "admin@restropilot.local",
    password: str = "AdminSecret123!",
    full_name: str = "Platform Admin",
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        is_active=True,
        is_platform_admin=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def register_and_approve_restaurant(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    owner_email: str,
    owner_password: str = "OwnerPass123!",
    business_name: str,
    business_slug: str,
    brand_name: str | None = None,
    branch_name: str = "Main Branch",
    branch_code: str = "MAIN-01",
    admin_email: str = "admin@restropilot.local",
    admin_password: str = "AdminSecret123!",
) -> dict:
    # Ensure admin exists
    from sqlalchemy import select

    existing_admin = (
        await db_session.execute(select(User).where(User.email == admin_email))
    ).scalar_one_or_none()
    if existing_admin is None:
        await create_platform_admin(
            db_session,
            email=admin_email,
            password=admin_password,
        )

    reg_res = await client.post(
        "/api/v1/onboarding/register-owner",
        json={
            "email": owner_email,
            "password": owner_password,
            "full_name": f"{business_name} Owner",
            "business_name": business_name,
            "business_slug": business_slug,
            "brand_name": brand_name or business_name,
            "branch_name": branch_name,
            "branch_code": branch_code,
            "timezone": "UTC",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    owner_token = reg_res.json()["auth"]["access_token"]
    app_id = reg_res.json()["application"]["id"]

    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": admin_password},
    )
    assert admin_login.status_code == 200, admin_login.text
    admin_token = admin_login.json()["access_token"]

    approve_res = await client.post(
        f"/api/v1/admin/applications/{app_id}/approve",
        headers=auth_headers(admin_token),
        json={"review_notes": "Approved for test"},
    )
    assert approve_res.status_code == 200, approve_res.text
    tenant_id = approve_res.json()["tenant_id"]

    brands_res = await client.get(
        f"/api/v1/tenants/{tenant_id}/brands",
        headers=auth_headers(owner_token),
    )
    assert brands_res.status_code == 200
    branches_res = await client.get(
        f"/api/v1/tenants/{tenant_id}/branches",
        headers=auth_headers(owner_token),
    )
    assert branches_res.status_code == 200

    return {
        "owner_token": owner_token,
        "admin_token": admin_token,
        "application_id": app_id,
        "tenant_id": tenant_id,
        "brand_id": brands_res.json()[0]["id"],
        "branch_id": branches_res.json()[0]["id"],
    }
