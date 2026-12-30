from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, OptionalCurrentUser, TenantContext, require_tenant_access
from app.modules.identity.models import RestaurantRole
from app.modules.staff.schemas import (
    AcceptInvitationRequest,
    AcceptInvitationResponse,
    InvitationPreviewResponse,
    StaffInvitationCreatedResponse,
    StaffInvitationCreateRequest,
    StaffInvitationResponse,
    StaffMemberResponse,
)
from app.modules.staff.service import (
    accept_invitation,
    create_invitation,
    list_invitations,
    list_staff_members,
    preview_invitation,
    revoke_invitation,
)

tenant_router = APIRouter(prefix="/tenants/{tenant_id}", tags=["Staff & Invitations"])
public_router = APIRouter(prefix="/invitations", tags=["Staff & Invitations"])

OwnerOrManager = Annotated[
    TenantContext,
    Depends(require_tenant_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]


@tenant_router.get("/staff", response_model=list[StaffMemberResponse])
async def tenant_list_staff(ctx: OwnerOrManager, db: DbSession) -> list[StaffMemberResponse]:
    """List active staff members scoped to the caller's tenant and branch permissions."""
    return await list_staff_members(db, ctx)


@tenant_router.get("/invitations", response_model=list[StaffInvitationResponse])
async def tenant_list_invitations(
    ctx: OwnerOrManager,
    db: DbSession,
) -> list[StaffInvitationResponse]:
    """List staff invitations scoped to the caller's tenant and branch permissions."""
    return await list_invitations(db, ctx)


@tenant_router.post(
    "/invitations",
    response_model=StaffInvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def tenant_create_invitation(
    payload: StaffInvitationCreateRequest,
    ctx: OwnerOrManager,
    db: DbSession,
) -> StaffInvitationCreatedResponse:
    """Create a staff invitation and return the one-time invite token and path."""
    return await create_invitation(db, ctx, payload)


@tenant_router.post("/invitations/{invitation_id}/revoke", response_model=StaffInvitationResponse)
async def tenant_revoke_invitation(
    invitation_id: UUID,
    ctx: OwnerOrManager,
    db: DbSession,
) -> StaffInvitationResponse:
    """Revoke a pending staff invitation inside the authorized tenant."""
    return await revoke_invitation(db, ctx, invitation_id)


@public_router.get("/{token}", response_model=InvitationPreviewResponse)
async def get_invitation_preview(token: str, db: DbSession) -> InvitationPreviewResponse:
    """Preview an invitation by its one-time token before accepting."""
    return await preview_invitation(db, token)


@public_router.post("/{token}/accept", response_model=AcceptInvitationResponse)
async def post_accept_invitation(
    token: str,
    payload: AcceptInvitationRequest,
    db: DbSession,
    current_user: OptionalCurrentUser,
) -> AcceptInvitationResponse:
    """Accept a staff invitation as a new or currently signed-in user."""
    return await accept_invitation(
        db,
        raw_token=token,
        payload=payload,
        current_user=current_user,
    )
