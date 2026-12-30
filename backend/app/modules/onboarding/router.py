from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, PlatformAdminUser
from app.modules.onboarding.models import RestaurantApplicationStatus
from app.modules.onboarding.schemas import (
    ApplicationSubmissionFields,
    ApproveOrSuspendRequest,
    OwnerRegisterRequest,
    OwnerRegisterResponse,
    RejectApplicationRequest,
    RestaurantApplicationResponse,
)
from app.modules.onboarding.service import (
    approve_application,
    get_application_detail,
    list_all_applications,
    list_my_applications,
    register_owner_with_application,
    reject_application,
    submit_application,
    suspend_application,
)

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])
admin_router = APIRouter(prefix="/admin/applications", tags=["Platform Admin"])


@router.post(
    "/register-owner",
    response_model=OwnerRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_owner(
    payload: OwnerRegisterRequest,
    db: DbSession,
) -> OwnerRegisterResponse:
    """Register a prospective owner account and submit a pending restaurant application."""
    return await register_owner_with_application(db, payload)


@router.post(
    "/applications",
    response_model=RestaurantApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    payload: ApplicationSubmissionFields,
    current_user: CurrentUser,
    db: DbSession,
) -> RestaurantApplicationResponse:
    """Submit a new pending restaurant application as an authenticated user."""
    return await submit_application(db, current_user, payload)


@router.get("/applications/me", response_model=list[RestaurantApplicationResponse])
async def my_applications(
    current_user: CurrentUser,
    db: DbSession,
) -> list[RestaurantApplicationResponse]:
    """List applications submitted by the authenticated user."""
    return await list_my_applications(db, current_user)


@admin_router.get("", response_model=list[RestaurantApplicationResponse])
async def admin_list_applications(
    _admin: PlatformAdminUser,
    db: DbSession,
    status_filter: Annotated[RestaurantApplicationStatus | None, Query()] = None,
) -> list[RestaurantApplicationResponse]:
    """List all restaurant applications (Platform Admin only)."""
    return await list_all_applications(db, status_filter=status_filter)


@admin_router.get("/{application_id}", response_model=RestaurantApplicationResponse)
async def admin_get_application(
    application_id: UUID,
    _admin: PlatformAdminUser,
    db: DbSession,
) -> RestaurantApplicationResponse:
    """Get details for a single restaurant application (Platform Admin only)."""
    return await get_application_detail(db, application_id)


@admin_router.post("/{application_id}/approve", response_model=RestaurantApplicationResponse)
async def admin_approve_application(
    application_id: UUID,
    admin_user: PlatformAdminUser,
    db: DbSession,
    payload: ApproveOrSuspendRequest | None = None,
) -> RestaurantApplicationResponse:
    """Approve a pending application (or reactivate a suspended one)."""
    return await approve_application(
        db,
        application_id=application_id,
        admin_user=admin_user,
        review_notes=payload.review_notes if payload else None,
    )


@admin_router.post("/{application_id}/reject", response_model=RestaurantApplicationResponse)
async def admin_reject_application(
    application_id: UUID,
    payload: RejectApplicationRequest,
    admin_user: PlatformAdminUser,
    db: DbSession,
) -> RestaurantApplicationResponse:
    """Reject a pending restaurant application with a required reason."""
    return await reject_application(
        db,
        application_id=application_id,
        admin_user=admin_user,
        review_notes=payload.review_notes,
    )


@admin_router.post("/{application_id}/suspend", response_model=RestaurantApplicationResponse)
async def admin_suspend_application(
    application_id: UUID,
    admin_user: PlatformAdminUser,
    db: DbSession,
    payload: ApproveOrSuspendRequest | None = None,
) -> RestaurantApplicationResponse:
    """Suspend an approved restaurant application and its associated tenant."""
    return await suspend_application(
        db,
        application_id=application_id,
        admin_user=admin_user,
        review_notes=payload.review_notes if payload else None,
    )
