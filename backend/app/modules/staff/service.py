from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    GoneError,
    NotFoundError,
)
from app.core.security import generate_secure_token, hash_password, hash_token
from app.modules.auth.service import issue_token_pair
from app.modules.identity.models import RestaurantMembership, RestaurantRole, User
from app.modules.staff.models import InvitationStatus, StaffInvitation
from app.modules.staff.schemas import (
    AcceptInvitationRequest,
    AcceptInvitationResponse,
    InvitationPreviewResponse,
    StaffInvitationCreatedResponse,
    StaffInvitationCreateRequest,
    StaffInvitationResponse,
    StaffMemberResponse,
)
from app.modules.tenants.models import Branch, Tenant, TenantStatus

BRANCH_REQUIRED_ROLES = {
    RestaurantRole.KITCHEN_STAFF,
    RestaurantRole.WAITER,
    RestaurantRole.CASHIER,
}


def _effective_status(inv: StaffInvitation, now: datetime) -> InvitationStatus:
    if inv.status == InvitationStatus.PENDING and inv.expires_at <= now:
        return InvitationStatus.EXPIRED
    return inv.status


def _validate_invitation_scope_and_privileges(
    ctx: TenantContext,
    *,
    role: RestaurantRole,
    branch_id: UUID | None,
) -> None:
    if role == RestaurantRole.OWNER and branch_id is not None:
        raise BadRequestError(
            "Owner role must be tenant-wide (branch_id must be null)",
            code="invalid_role_scope",
        )
    if role in BRANCH_REQUIRED_ROLES and branch_id is None:
        raise BadRequestError(
            f"A branch must be specified for the '{role.value}' role",
            code="branch_required_for_role",
        )

    is_owner = ctx.has_tenant_wide_access({RestaurantRole.OWNER})
    if is_owner:
        return

    # Managers cannot invite owners or tenant-wide managers.
    if role == RestaurantRole.OWNER or (role == RestaurantRole.MANAGER and branch_id is None):
        raise ForbiddenError(
            "Only restaurant owners can invite owners or tenant-wide managers",
            code="insufficient_role",
        )

    # Tenant-wide managers can invite branch-scoped staff/managers in any branch of this tenant.
    if ctx.has_tenant_wide_access({RestaurantRole.MANAGER}):
        return

    # Branch-scoped managers can only invite floor/kitchen/cashier staff for their own branch(es).
    managed_branches = ctx.branch_ids_for_roles({RestaurantRole.MANAGER})
    if role == RestaurantRole.MANAGER:
        raise ForbiddenError(
            "Branch managers cannot invite other managers",
            code="insufficient_role",
        )
    if managed_branches is not None and branch_id not in managed_branches:
        raise ForbiddenError(
            "You can only invite staff to branches you manage",
            code="branch_access_denied",
        )


async def list_staff_members(db: AsyncSession, ctx: TenantContext) -> list[StaffMemberResponse]:
    stmt = (
        select(RestaurantMembership, User, Branch)
        .join(User, User.id == RestaurantMembership.user_id)
        .outerjoin(
            Branch,
            (Branch.id == RestaurantMembership.branch_id)
            & (Branch.tenant_id == RestaurantMembership.tenant_id),
        )
        .where(
            RestaurantMembership.tenant_id == ctx.tenant_id,
            RestaurantMembership.is_active.is_(True),
        )
        .order_by(RestaurantMembership.created_at.asc())
    )
    managed_branches = ctx.branch_ids_for_roles({RestaurantRole.OWNER, RestaurantRole.MANAGER})
    if managed_branches is not None:
        stmt = stmt.where(RestaurantMembership.branch_id.in_(managed_branches))

    rows = (await db.execute(stmt)).all()
    return [
        StaffMemberResponse(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            branch_id=branch.id if branch else None,
            branch_name=branch.name if branch else None,
            branch_code=branch.code if branch else None,
            role=membership.role,
            is_active=membership.is_active,
            created_at=membership.created_at,
        )
        for membership, user, branch in rows
    ]


async def list_invitations(db: AsyncSession, ctx: TenantContext) -> list[StaffInvitationResponse]:
    stmt = (
        select(StaffInvitation, Branch)
        .outerjoin(
            Branch,
            (Branch.id == StaffInvitation.branch_id)
            & (Branch.tenant_id == StaffInvitation.tenant_id),
        )
        .where(StaffInvitation.tenant_id == ctx.tenant_id)
        .order_by(StaffInvitation.created_at.desc())
    )
    managed_branches = ctx.branch_ids_for_roles({RestaurantRole.OWNER, RestaurantRole.MANAGER})
    if managed_branches is not None:
        stmt = stmt.where(StaffInvitation.branch_id.in_(managed_branches))

    now = datetime.now(UTC)
    rows = (await db.execute(stmt)).all()
    return [
        StaffInvitationResponse(
            id=inv.id,
            tenant_id=inv.tenant_id,
            branch_id=inv.branch_id,
            branch_name=branch.name if branch else None,
            email=inv.email,
            role=inv.role,
            status=_effective_status(inv, now),
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            created_at=inv.created_at,
        )
        for inv, branch in rows
    ]


async def create_invitation(
    db: AsyncSession,
    ctx: TenantContext,
    payload: StaffInvitationCreateRequest,
) -> StaffInvitationCreatedResponse:
    _validate_invitation_scope_and_privileges(
        ctx,
        role=payload.role,
        branch_id=payload.branch_id,
    )

    branch: Branch | None = None
    if payload.branch_id is not None:
        branch = (
            await db.execute(
                select(Branch).where(
                    Branch.id == payload.branch_id,
                    Branch.tenant_id == ctx.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if branch is None:
            raise NotFoundError(
                "Branch not found in this restaurant",
                code="branch_not_found",
            )

    # Check if user already holds an active membership in this exact scope.
    existing_user = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing_user is not None:
        membership_stmt = select(RestaurantMembership).where(
            RestaurantMembership.tenant_id == ctx.tenant_id,
            RestaurantMembership.user_id == existing_user.id,
            RestaurantMembership.is_active.is_(True),
        )
        if payload.branch_id is None:
            membership_stmt = membership_stmt.where(RestaurantMembership.branch_id.is_(None))
        else:
            membership_stmt = membership_stmt.where(
                RestaurantMembership.branch_id == payload.branch_id
            )
        if (await db.execute(membership_stmt)).scalar_one_or_none() is not None:
            raise ConflictError(
                "This user already has an active membership for this scope",
                code="already_member",
            )

    now = datetime.now(UTC)
    pending_stmt = select(StaffInvitation).where(
        StaffInvitation.tenant_id == ctx.tenant_id,
        StaffInvitation.email == payload.email,
        StaffInvitation.status == InvitationStatus.PENDING,
    )
    if payload.branch_id is None:
        pending_stmt = pending_stmt.where(StaffInvitation.branch_id.is_(None))
    else:
        pending_stmt = pending_stmt.where(StaffInvitation.branch_id == payload.branch_id)

    existing_pending = (await db.execute(pending_stmt)).scalar_one_or_none()
    if existing_pending is not None:
        if existing_pending.expires_at <= now:
            existing_pending.status = InvitationStatus.EXPIRED
            await db.flush()
        else:
            raise ConflictError(
                "A pending invitation already exists for this email and scope",
                code="invitation_already_exists",
            )

    raw_token = generate_secure_token(32)
    expires_at = now + timedelta(hours=payload.expires_in_hours)
    invitation = StaffInvitation(
        tenant_id=ctx.tenant_id,
        branch_id=payload.branch_id,
        email=payload.email,
        role=payload.role,
        token_hash=hash_token(raw_token),
        status=InvitationStatus.PENDING,
        invited_by_user_id=ctx.user.id,
        expires_at=expires_at,
    )
    db.add(invitation)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A pending invitation already exists for this email and scope",
            code="invitation_already_exists",
        ) from exc

    await db.refresh(invitation)
    return StaffInvitationCreatedResponse(
        id=invitation.id,
        tenant_id=invitation.tenant_id,
        branch_id=invitation.branch_id,
        branch_name=branch.name if branch else None,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        created_at=invitation.created_at,
        invite_token=raw_token,
        invite_path=f"/invitations/{raw_token}",
    )


async def revoke_invitation(
    db: AsyncSession,
    ctx: TenantContext,
    invitation_id: UUID,
) -> StaffInvitationResponse:
    row = (
        await db.execute(
            select(StaffInvitation, Branch)
            .outerjoin(
                Branch,
                (Branch.id == StaffInvitation.branch_id)
                & (Branch.tenant_id == StaffInvitation.tenant_id),
            )
            .where(
                StaffInvitation.id == invitation_id,
                StaffInvitation.tenant_id == ctx.tenant_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Invitation not found", code="invitation_not_found")

    invitation, branch = row[0], row[1]
    _validate_invitation_scope_and_privileges(
        ctx,
        role=invitation.role,
        branch_id=invitation.branch_id,
    )

    if invitation.status != InvitationStatus.PENDING:
        raise ConflictError(
            f"Cannot revoke invitation in '{invitation.status.value}' status",
            code="invalid_invitation_transition",
        )

    invitation.status = InvitationStatus.REVOKED
    await db.commit()
    await db.refresh(invitation)
    return StaffInvitationResponse(
        id=invitation.id,
        tenant_id=invitation.tenant_id,
        branch_id=invitation.branch_id,
        branch_name=branch.name if branch else None,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        created_at=invitation.created_at,
    )


async def _load_invitation_by_token(
    db: AsyncSession,
    raw_token: str,
) -> tuple[StaffInvitation, Tenant, Branch | None]:
    digest = hash_token(raw_token)
    stmt = (
        select(StaffInvitation, Tenant, Branch)
        .join(Tenant, Tenant.id == StaffInvitation.tenant_id)
        .outerjoin(
            Branch,
            (Branch.id == StaffInvitation.branch_id)
            & (Branch.tenant_id == StaffInvitation.tenant_id),
        )
        .where(StaffInvitation.token_hash == digest)
    )
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise NotFoundError("Invalid invitation link", code="invitation_invalid")
    return row[0], row[1], row[2]


async def preview_invitation(
    db: AsyncSession,
    raw_token: str,
) -> InvitationPreviewResponse:
    invitation, tenant, branch = await _load_invitation_by_token(db, raw_token)
    now = datetime.now(UTC)
    existing_user = (
        await db.execute(select(User.id).where(User.email == invitation.email))
    ).scalar_one_or_none()

    return InvitationPreviewResponse(
        tenant_name=tenant.name,
        branch_name=branch.name if branch else None,
        email=invitation.email,
        role=invitation.role,
        status=_effective_status(invitation, now),
        expires_at=invitation.expires_at,
        is_existing_user=existing_user is not None,
    )


async def accept_invitation(
    db: AsyncSession,
    *,
    raw_token: str,
    payload: AcceptInvitationRequest,
    current_user: User | None,
) -> AcceptInvitationResponse:
    invitation, tenant, _branch = await _load_invitation_by_token(db, raw_token)
    now = datetime.now(UTC)

    if invitation.status == InvitationStatus.REVOKED:
        raise GoneError("This invitation has been revoked", code="invitation_revoked")
    if invitation.status == InvitationStatus.ACCEPTED:
        raise ConflictError(
            "This invitation has already been accepted",
            code="invitation_already_accepted",
        )
    if invitation.status == InvitationStatus.EXPIRED or invitation.expires_at <= now:
        invitation.status = InvitationStatus.EXPIRED
        await db.commit()
        raise GoneError("This invitation has expired", code="invitation_expired")

    if tenant.status != TenantStatus.ACTIVE:
        raise ForbiddenError(
            "This restaurant tenant is currently inactive",
            code="tenant_inactive",
        )

    user: User
    if current_user is not None:
        if current_user.email.lower() != invitation.email.lower():
            raise ForbiddenError(
                "Signed-in account email does not match the invited email address",
                code="email_mismatch",
            )
        user = current_user
    else:
        existing_user = (
            await db.execute(select(User).where(User.email == invitation.email))
        ).scalar_one_or_none()
        if existing_user is not None:
            raise ConflictError(
                "An account with this email already exists. Please sign in to accept.",
                code="account_exists_login_required",
            )
        if not payload.full_name or not payload.password:
            raise BadRequestError(
                "Full name and password are required to create your account",
                code="registration_fields_required",
            )
        user = User(
            email=invitation.email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            phone=payload.phone.strip() if payload.phone else None,
            is_active=True,
            is_platform_admin=False,
        )
        db.add(user)
        await db.flush()

    membership_stmt = select(RestaurantMembership).where(
        RestaurantMembership.tenant_id == invitation.tenant_id,
        RestaurantMembership.user_id == user.id,
    )
    if invitation.branch_id is None:
        membership_stmt = membership_stmt.where(RestaurantMembership.branch_id.is_(None))
    else:
        membership_stmt = membership_stmt.where(
            RestaurantMembership.branch_id == invitation.branch_id
        )
    existing_membership = (await db.execute(membership_stmt)).scalar_one_or_none()
    if existing_membership is not None:
        if existing_membership.is_active:
            raise ConflictError(
                "You already hold an active membership for this scope",
                code="already_member",
            )
        existing_membership.is_active = True
        existing_membership.role = invitation.role
    else:
        db.add(
            RestaurantMembership(
                tenant_id=invitation.tenant_id,
                user_id=user.id,
                branch_id=invitation.branch_id,
                role=invitation.role,
                is_active=True,
            )
        )

    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_by_user_id = user.id
    invitation.accepted_at = now
    await db.flush()

    auth = await issue_token_pair(db, user, commit=True)
    return AcceptInvitationResponse(
        auth=auth,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        branch_id=invitation.branch_id,
        role=invitation.role,
    )
