from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.auth.schemas import (
    AuthTokenResponse,
    MembershipSummary,
    RegisterRequest,
    UserProfileResponse,
)
from app.modules.identity.models import RefreshToken, RestaurantMembership, User
from app.modules.tenants.models import Branch, Tenant


async def build_user_profile(db: AsyncSession, user: User) -> UserProfileResponse:
    """Hydrate a UserProfileResponse with active restaurant memberships."""
    stmt = (
        select(RestaurantMembership, Tenant, Branch)
        .join(Tenant, Tenant.id == RestaurantMembership.tenant_id)
        .outerjoin(
            Branch,
            (Branch.id == RestaurantMembership.branch_id)
            & (Branch.tenant_id == RestaurantMembership.tenant_id),
        )
        .where(
            RestaurantMembership.user_id == user.id,
            RestaurantMembership.is_active.is_(True),
        )
        .order_by(Tenant.name.asc(), RestaurantMembership.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    memberships = [
        MembershipSummary(
            membership_id=membership.id,
            tenant_id=tenant.id,
            tenant_name=tenant.name,
            tenant_slug=tenant.slug,
            tenant_status=tenant.status,
            branch_id=branch.id if branch else None,
            branch_name=branch.name if branch else None,
            branch_code=branch.code if branch else None,
            role=membership.role,
            is_active=membership.is_active,
        )
        for membership, tenant, branch in rows
    ]
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_platform_admin=user.is_platform_admin,
        created_at=user.created_at,
        memberships=memberships,
    )


async def issue_token_pair(
    db: AsyncSession,
    user: User,
    *,
    commit: bool = True,
) -> AuthTokenResponse:
    """Create and persist a new access + refresh token pair for `user`."""
    settings = get_settings()
    access_token = create_access_token(
        str(user.id),
        extra_claims={"is_platform_admin": user.is_platform_admin},
    )
    refresh_jwt, jti, expires_at = create_refresh_token(str(user.id))

    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            token_hash=hash_token(refresh_jwt),
            expires_at=expires_at,
        )
    )
    if commit:
        await db.commit()
    else:
        await db.flush()

    profile = await build_user_profile(db, user)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_jwt,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user=profile,
    )


async def register_customer(db: AsyncSession, payload: RegisterRequest) -> AuthTokenResponse:
    """Register a global customer account (never grants admin or restaurant roles)."""
    existing = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("An account with this email already exists", code="email_taken")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone.strip() if payload.phone else None,
        is_active=True,
        is_platform_admin=False,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "An account with this email already exists", code="email_taken"
        ) from exc

    return await issue_token_pair(db, user, commit=True)


async def authenticate_user(db: AsyncSession, *, email: str, password: str) -> AuthTokenResponse:
    """Verify credentials and issue a new access/refresh token pair."""
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password", code="invalid_credentials")
    if not user.is_active:
        raise UnauthorizedError("Account is disabled", code="account_disabled")

    return await issue_token_pair(db, user, commit=True)


async def rotate_refresh_token(db: AsyncSession, raw_refresh_token: str) -> AuthTokenResponse:
    """Validate, revoke, and rotate a refresh token with replay protection."""
    payload = decode_token(raw_refresh_token, expected_type="refresh")
    try:
        user_id = UUID(str(payload["sub"]))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid refresh token subject", code="invalid_token") from exc

    jti = str(payload["jti"])
    token_digest = hash_token(raw_refresh_token)
    now = datetime.now(UTC)

    stored = (
        await db.execute(
            select(RefreshToken).where(
                RefreshToken.jti == jti,
                RefreshToken.token_hash == token_digest,
            )
        )
    ).scalar_one_or_none()

    if stored is None or stored.user_id != user_id:
        raise UnauthorizedError("Refresh token is not recognized", code="invalid_token")

    if stored.revoked_at is not None:
        # Replay detection: revoke all active sessions for this user.
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await db.commit()
        raise UnauthorizedError(
            "Refresh token has already been used or revoked",
            code="token_revoked",
        )

    if stored.expires_at <= now:
        stored.revoked_at = now
        await db.commit()
        raise UnauthorizedError("Refresh token has expired", code="token_expired")

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        stored.revoked_at = now
        await db.commit()
        raise UnauthorizedError("User account is inactive", code="unauthorized")

    stored.revoked_at = now
    return await issue_token_pair(db, user, commit=True)


async def logout_user(db: AsyncSession, raw_refresh_token: str) -> None:
    """Revoke the provided refresh token if present."""
    token_digest = hash_token(raw_refresh_token)
    stored = (
        await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    ).scalar_one_or_none()
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
        await db.commit()
