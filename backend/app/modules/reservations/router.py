from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, TenantContext, require_branch_access
from app.modules.identity.models import RestaurantRole
from app.modules.reservations import availability, service
from app.modules.reservations.models import ReservationStatus
from app.modules.reservations.schemas import (
    CustomerReservationCreateRequest,
    ReservationActionRequest,
    ReservationAvailabilityResponse,
    ReservationCancelRequest,
    ReservationResponse,
    ReservationTableAssignRequest,
    StaffReservationCreateRequest,
)

public_reservations_router = APIRouter(prefix="/public", tags=["Reservations"])
customer_reservations_router = APIRouter(prefix="/reservations", tags=["Reservations"])
branch_reservations_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/reservations",
    tags=["Branch Reservations"],
)

ReservationViewOps = Annotated[
    TenantContext,
    Depends(
        require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER})
    ),
]
ReservationManageOps = Annotated[
    TenantContext,
    Depends(require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]


# ---------------------------------------------------------------------------
# Public availability endpoint
# ---------------------------------------------------------------------------


@public_reservations_router.get(
    "/branches/{branch_id}/reservations/availability",
    response_model=ReservationAvailabilityResponse,
)
async def api_public_reservation_availability(
    branch_id: UUID,
    db: DbSession,
    reservation_date: Annotated[date, Query(alias="date")],
    party_size: Annotated[int, Query(ge=1, le=100)],
    duration_minutes: Annotated[int | None, Query(ge=15, le=480)] = None,
) -> ReservationAvailabilityResponse:
    branch, _brand, _tenant = await service._load_public_branch(db, branch_id)
    return await availability.compute_branch_availability(
        db,
        branch=branch,
        reservation_date=reservation_date,
        party_size=party_size,
        duration_minutes=duration_minutes,
    )


# ---------------------------------------------------------------------------
# Customer reservation endpoints (register /me BEFORE /{reservation_id})
# ---------------------------------------------------------------------------


@customer_reservations_router.post(
    "",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_customer_reservation(
    payload: CustomerReservationCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ReservationResponse:
    return await service.create_customer_reservation(db, customer=current_user, payload=payload)


@customer_reservations_router.get("/me", response_model=list[ReservationResponse])
async def api_list_my_reservations(
    current_user: CurrentUser,
    db: DbSession,
) -> list[ReservationResponse]:
    return await service.list_customer_reservations(db, customer=current_user)


@customer_reservations_router.get("/{reservation_id}", response_model=ReservationResponse)
async def api_get_my_reservation(
    reservation_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> ReservationResponse:
    return await service.get_customer_reservation(
        db, customer=current_user, reservation_id=reservation_id
    )


@customer_reservations_router.post("/{reservation_id}/cancel", response_model=ReservationResponse)
async def api_cancel_my_reservation(
    reservation_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    payload: ReservationCancelRequest | None = None,
) -> ReservationResponse:
    return await service.cancel_customer_reservation(
        db,
        customer=current_user,
        reservation_id=reservation_id,
        reason=payload.reason if payload else None,
    )


# ---------------------------------------------------------------------------
# Staff reservation endpoints
# ---------------------------------------------------------------------------


@branch_reservations_router.get("", response_model=list[ReservationResponse])
async def api_list_branch_reservations(
    ctx: ReservationViewOps,
    db: DbSession,
    view: Annotated[str, Query(pattern=r"^(day|week|all)$")] = "all",
    target_date: Annotated[date | None, Query(alias="date")] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    status_filter: Annotated[ReservationStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> list[ReservationResponse]:
    return await service.list_branch_reservations(
        db,
        ctx=ctx,
        view=view,
        target_date=target_date,
        date_from=date_from,
        date_to=date_to,
        status_filter=status_filter,
        search=search,
    )


@branch_reservations_router.post(
    "",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def api_create_staff_reservation(
    payload: StaffReservationCreateRequest,
    ctx: ReservationManageOps,
    db: DbSession,
) -> ReservationResponse:
    return await service.create_staff_reservation(db, ctx=ctx, payload=payload)


@branch_reservations_router.get("/{reservation_id}", response_model=ReservationResponse)
async def api_get_branch_reservation(
    reservation_id: UUID,
    ctx: ReservationViewOps,
    db: DbSession,
) -> ReservationResponse:
    return await service.get_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)


@branch_reservations_router.patch("/{reservation_id}/tables", response_model=ReservationResponse)
async def api_assign_reservation_tables(
    reservation_id: UUID,
    payload: ReservationTableAssignRequest,
    ctx: ReservationManageOps,
    db: DbSession,
) -> ReservationResponse:
    return await service.assign_reservation_tables(
        db, ctx=ctx, reservation_id=reservation_id, table_ids=payload.table_ids
    )


@branch_reservations_router.post("/{reservation_id}/confirm", response_model=ReservationResponse)
async def api_confirm_reservation(
    reservation_id: UUID,
    ctx: ReservationManageOps,
    db: DbSession,
    payload: ReservationActionRequest | None = None,
) -> ReservationResponse:
    return await service.confirm_reservation(
        db,
        ctx=ctx,
        reservation_id=reservation_id,
        staff_notes=payload.staff_notes if payload else None,
    )


@branch_reservations_router.post("/{reservation_id}/cancel", response_model=ReservationResponse)
async def api_cancel_branch_reservation(
    reservation_id: UUID,
    ctx: ReservationManageOps,
    db: DbSession,
    payload: ReservationCancelRequest | None = None,
) -> ReservationResponse:
    return await service.cancel_branch_reservation(
        db,
        ctx=ctx,
        reservation_id=reservation_id,
        reason=payload.reason if payload else None,
    )


@branch_reservations_router.post("/{reservation_id}/seat", response_model=ReservationResponse)
async def api_seat_reservation(
    reservation_id: UUID,
    ctx: ReservationViewOps,
    db: DbSession,
    payload: ReservationActionRequest | None = None,
) -> ReservationResponse:
    return await service.seat_reservation(
        db,
        ctx=ctx,
        reservation_id=reservation_id,
        staff_notes=payload.staff_notes if payload else None,
    )


@branch_reservations_router.post("/{reservation_id}/complete", response_model=ReservationResponse)
async def api_complete_reservation(
    reservation_id: UUID,
    ctx: ReservationManageOps,
    db: DbSession,
    payload: ReservationActionRequest | None = None,
) -> ReservationResponse:
    return await service.complete_reservation(
        db,
        ctx=ctx,
        reservation_id=reservation_id,
        staff_notes=payload.staff_notes if payload else None,
    )


@branch_reservations_router.post("/{reservation_id}/no-show", response_model=ReservationResponse)
async def api_mark_reservation_no_show(
    reservation_id: UUID,
    ctx: ReservationManageOps,
    db: DbSession,
    payload: ReservationActionRequest | None = None,
) -> ReservationResponse:
    return await service.mark_reservation_no_show(
        db,
        ctx=ctx,
        reservation_id=reservation_id,
        staff_notes=payload.staff_notes if payload else None,
    )
