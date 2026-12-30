from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.modules.identity.models import RefreshToken, User
from tests.conftest import auth_headers


@pytest.mark.asyncio
async def test_register_login_refresh_and_logout(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    # Register global customer
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Customer@Example.com",
            "password": "StrongPassword123!",
            "full_name": "Jane Customer",
            "phone": "+15550100",
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["user"]["email"] == "customer@example.com"
    assert data["user"]["is_platform_admin"] is False
    assert data["user"]["memberships"] == []
    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]

    # Password in DB must be hashed, never plaintext
    db_user = (
        await db_session.execute(select(User).where(User.email == "customer@example.com"))
    ).scalar_one()
    assert db_user.password_hash != "StrongPassword123!"

    # Duplicate email rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "customer@example.com",
            "password": "AnotherPassword123!",
            "full_name": "Dup User",
        },
    )
    assert dup.status_code == 409

    # Privilege escalation field rejected by schema extra="forbid"
    esc = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "hacker@example.com",
            "password": "StrongPassword123!",
            "full_name": "Bad Actor",
            "is_platform_admin": True,
        },
    )
    assert esc.status_code == 422

    # Invalid password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]

    # Refresh token stored hashed, never raw
    stored_tokens = (await db_session.execute(select(RefreshToken))).scalars().all()
    assert all(t.token_hash != refresh_token for t in stored_tokens)

    # /auth/me succeeds with access token
    me = await client.get("/api/v1/auth/me", headers=auth_headers(access_token))
    assert me.status_code == 200
    assert me.json()["email"] == "customer@example.com"

    # Refresh rotates token
    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refreshed.status_code == 200
    new_refresh = refreshed.json()["refresh_token"]
    assert new_refresh != refresh_token

    # Reusing rotated refresh token fails AND revokes the new token too (replay protection)
    replay = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_revoked"

    after_replay = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert after_replay.status_code == 401

    # Fresh login + logout revokes refresh token
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "StrongPassword123!"},
    )
    rt2 = login2.json()["refresh_token"]
    logout_res = await client.post("/api/v1/auth/logout", json={"refresh_token": rt2})
    assert logout_res.status_code == 200

    use_logged_out = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert use_logged_out.status_code == 401


@pytest.mark.asyncio
async def test_expired_and_wrong_type_tokens_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "expiry@example.com",
            "password": "StrongPassword123!",
            "full_name": "Expiry User",
        },
    )
    user_id = reg.json()["user"]["id"]
    refresh_token = reg.json()["refresh_token"]

    # Expired access token rejected
    expired_access = create_access_token(user_id, expires_delta=timedelta(seconds=-10))
    res = await client.get("/api/v1/auth/me", headers=auth_headers(expired_access))
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "token_expired"

    # Refresh token cannot be used as Bearer access token
    wrong_type = await client.get("/api/v1/auth/me", headers=auth_headers(refresh_token))
    assert wrong_type.status_code == 401
    assert wrong_type.json()["error"]["code"] == "invalid_token"
