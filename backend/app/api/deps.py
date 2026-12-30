from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_token
from app.modules.identity.models import RestaurantMembership, RestaurantRole, User
from app.modules.tenants.models import Branch, Tenant, TenantStatus

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

bearer_scheme = HTTPBearer(auto_error=False)


async def _load_user_from_credentials(
    credentials: HTTPAuthorizationCredentials,
    db: AsyncSession,
) -> User:
    if credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Invalid authentication scheme", code="invalid_token")

    payload = decode_token(credentials.credentials, expected_type="access")
    sub = payload.get("sub")
    try:
        user_id = UUID(str(sub))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid token subject", code="invalid_token") from exc

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User account not found or inactive", code="unauthorized")
    return user


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    """Require a valid JWT access token and return the active global User."""
    if credentials is None:
        raise UnauthorizedError("Authentication required", code="unauthorized")
    return await _load_user_from_credentials(credentials, db)


async def get_optional_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User | None:
    """Return the authenticated User if an Authorization header is sent, else None."""
    if credentials is None:
        return None
    return await _load_user_from_credentials(credentials, db)


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalCurrentUser = Annotated[User | None, Depends(get_optional_current_user)]


async def require_platform_admin(current_user: CurrentUser) -> User:
    """Guard endpoints strictly reserved for global Platform Admins."""
    if not current_user.is_platform_admin:
        raise ForbiddenError("Platform admin privileges required", code="platform_admin_required")
    return current_user


PlatformAdminUser = Annotated[User, Depends(require_platform_admin)]


@dataclass(frozen=True)
class TenantContext:
    """Authenticated tenant/branch context derived strictly from DB memberships."""

    user: User
    tenant: Tenant
    tenant_id: UUID
    memberships: tuple[RestaurantMembership, ...]
    effective_roles: frozenset[RestaurantRole]
    branch: Branch | None = None
    branch_id: UUID | None = None

    def has_tenant_wide_access(self, roles: set[RestaurantRole] | None = None) -> bool:
        """True if the user holds an active tenant-wide membership (branch_id IS NULL)."""
        for m in self.memberships:
            if m.branch_id is None and (roles is None or m.role in roles):
                return True
        return False

    @property
    def allowed_branch_ids(self) -> set[UUID] | None:
        """Return None when user has tenant-wide access, else the set of assigned branch IDs."""
        if self.has_tenant_wide_access():
            return None
        return {m.branch_id for m in self.memberships if m.branch_id is not None}

    def branch_ids_for_roles(self, roles: set[RestaurantRole]) -> set[UUID] | None:
        """Return None if user has tenant-wide access with one of `roles`, else matching IDs."""
        if self.has_tenant_wide_access(roles):
            return None
        return {
            m.branch_id for m in self.memberships if m.branch_id is not None and m.role in roles
        }


async def _load_active_tenant_memberships(
    db: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
) -> tuple[Tenant | None, tuple[RestaurantMembership, ...]]:
    memberships_result = await db.execute(
        select(RestaurantMembership).where(
            RestaurantMembership.user_id == user_id,
            RestaurantMembership.tenant_id == tenant_id,
            RestaurantMembership.is_active.is_(True),
        )
    )
    memberships = tuple(memberships_result.scalars().all())
    if not memberships:
        return None, ()

    tenant = await db.get(Tenant, tenant_id)
    return tenant, memberships


def require_tenant_access(
    allowed_roles: set[RestaurantRole] | None = None,
) -> Callable[..., Coroutine[Any, Any, TenantContext]]:
    """Verify the user holds an active membership (and optional role) in the path `tenant_id`."""

    async def dependency(
        tenant_id: UUID,
        current_user: CurrentUser,
        db: DbSession,
    ) -> TenantContext:
        tenant, memberships = await _load_active_tenant_memberships(
            db, user_id=current_user.id, tenant_id=tenant_id
        )
        if not memberships or tenant is None:
            raise ForbiddenError(
                "You do not have access to this restaurant",
                code="tenant_access_denied",
            )
        if tenant.status != TenantStatus.ACTIVE:
            raise ForbiddenError(
                "Restaurant tenant is not active",
                code="tenant_inactive",
            )

        roles = frozenset(m.role for m in memberships)
        if allowed_roles is not None and roles.isdisjoint(allowed_roles):
            raise ForbiddenError(
                "Insufficient restaurant role permissions",
                code="insufficient_role",
            )

        return TenantContext(
            user=current_user,
            tenant=tenant,
            tenant_id=tenant.id,
            memberships=memberships,
            effective_roles=roles,
        )

    return dependency


def require_branch_access(
    allowed_roles: set[RestaurantRole] | None = None,
) -> Callable[..., Coroutine[Any, Any, TenantContext]]:
    """Verify user access to `tenant_id` and `branch_id` scoped by active memberships."""

    async def dependency(
        tenant_id: UUID,
        branch_id: UUID,
        current_user: CurrentUser,
        db: DbSession,
    ) -> TenantContext:
        tenant, memberships = await _load_active_tenant_memberships(
            db, user_id=current_user.id, tenant_id=tenant_id
        )
        if not memberships or tenant is None:
            raise ForbiddenError(
                "You do not have access to this restaurant",
                code="tenant_access_denied",
            )
        if tenant.status != TenantStatus.ACTIVE:
            raise ForbiddenError(
                "Restaurant tenant is not active",
                code="tenant_inactive",
            )

        branch_result = await db.execute(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.tenant_id == tenant_id,
            )
        )
        branch = branch_result.scalar_one_or_none()
        if branch is None:
            raise NotFoundError(
                "Branch not found in this restaurant",
                code="branch_not_found",
            )

        applicable = tuple(
            m for m in memberships if m.branch_id is None or m.branch_id == branch_id
        )
        if not applicable:
            raise ForbiddenError(
                "You do not have access to this branch",
                code="branch_access_denied",
            )

        roles = frozenset(m.role for m in applicable)
        if allowed_roles is not None and roles.isdisjoint(allowed_roles):
            raise ForbiddenError(
                "Insufficient role permissions for this branch",
                code="insufficient_role",
            )

        return TenantContext(
            user=current_user,
            tenant=tenant,
            tenant_id=tenant.id,
            memberships=memberships,
            effective_roles=roles,
            branch=branch,
            branch_id=branch.id,
        )

    return dependency
