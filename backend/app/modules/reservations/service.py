import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from app.core.realtime import realtime_broker
from app.modules.floor_plans.models import DiningTable, TableOperationalOverride
from app.modules.identity.models import User
from app.modules.orders.models import Order, OrderStatus, OrderType
from app.modules.reservations.availability import (
    extract_reservation_config,
    find_blocking_table_ids,
    find_table_combinations,
    get_day_hours,
    load_active_branch_tables,
    parse_hhmm,
    resolve_branch_tz,
)
from app.modules.reservations.models import (
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationTable,
)
from app.modules.reservations.schemas import (
    CustomerReservationCreateRequest,
    ReservationResponse,
    ReservationTableSnapshotResponse,
    StaffReservationCreateRequest,
)
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus

_ACTIVE_ORDER_STATUSES = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
)


def _gen_reference() -> str:
    return f"RES-{datetime.now(UTC).strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


async def _lock_branch(db: AsyncSession, *, tenant_id: UUID, branch_id: UUID) -> Branch:
    branch = (
        await db.execute(
            select(Branch)
            .where(Branch.id == branch_id, Branch.tenant_id == tenant_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if branch is None:
        raise NotFoundError("Branch not found in this restaurant", code="branch_not_found")
    return branch


async def _load_public_branch(db: AsyncSession, branch_id: UUID) -> tuple[Branch, Brand, Tenant]:
    row = (
        await db.execute(
            select(Branch, Brand, Tenant)
            .join(Brand, (Brand.id == Branch.brand_id) & (Brand.tenant_id == Branch.tenant_id))
            .join(Tenant, Tenant.id == Branch.tenant_id)
            .where(
                Branch.id == branch_id,
                Branch.is_active.is_(True),
                Brand.is_active.is_(True),
                Brand.is_public.is_(True),
                Tenant.status == TenantStatus.ACTIVE,
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Branch not found or unavailable", code="branch_not_found")
    return row[0], row[1], row[2]


async def _hydrate_reservations(
    db: AsyncSession, rows: list[Reservation]
) -> list[ReservationResponse]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    rt_rows = (
        (
            await db.execute(
                select(ReservationTable)
                .where(ReservationTable.reservation_id.in_(ids))
                .order_by(ReservationTable.table_number_snapshot.asc())
            )
        )
        .scalars()
        .all()
    )
    by_res: dict[UUID, list[ReservationTableSnapshotResponse]] = defaultdict(list)
    for rt in rt_rows:
        by_res[rt.reservation_id].append(
            ReservationTableSnapshotResponse(
                table_id=rt.table_id,
                table_number_snapshot=rt.table_number_snapshot,
                table_capacity_snapshot=rt.table_capacity_snapshot,
            )
        )

    return [
        ReservationResponse(
            id=r.id,
            tenant_id=r.tenant_id,
            brand_id=r.brand_id,
            branch_id=r.branch_id,
            customer_user_id=r.customer_user_id,
            reference_code=r.reference_code,
            source=r.source,
            status=r.status,
            reservation_date=r.reservation_date,
            start_time=r.start_time,
            end_time=r.end_time,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            party_size=r.party_size,
            customer_name=r.customer_name,
            customer_email=r.customer_email,
            customer_phone=r.customer_phone,
            special_requests=r.special_requests,
            staff_notes=r.staff_notes,
            brand_name_snapshot=r.brand_name_snapshot,
            branch_name_snapshot=r.branch_name_snapshot,
            confirmed_at=r.confirmed_at,
            seated_at=r.seated_at,
            completed_at=r.completed_at,
            cancelled_at=r.cancelled_at,
            no_show_at=r.no_show_at,
            cancellation_reason=r.cancellation_reason,
            last_modified_by_user_id=r.last_modified_by_user_id,
            last_modified_by_name_snapshot=r.last_modified_by_name_snapshot,
            version=r.version,
            tables=by_res.get(r.id, []),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


async def _hydrate_one(db: AsyncSession, r: Reservation) -> ReservationResponse:
    return (await _hydrate_reservations(db, [r]))[0]


async def _resolve_and_validate_slot(
    db: AsyncSession,
    *,
    branch: Branch,
    reservation_date: date,
    start_time_str: str,
    party_size: int,
    duration_minutes: int | None,
    requested_table_ids: list[UUID] | None,
    strict_advance_window: bool,
) -> tuple[datetime, datetime, datetime, datetime, list[DiningTable]]:
    """Validate hours, capacity, and table availability inside an active branch lock."""
    if not branch.supports_dine_in:
        raise BadRequestError(
            "This branch does not currently support dine-in reservations",
            code="dine_in_not_supported",
        )

    cfg = extract_reservation_config(branch)
    if party_size > cfg.max_party_size:
        raise BadRequestError(
            f"Maximum party size for this branch is {cfg.max_party_size}",
            code="party_size_exceeded",
        )

    tz = resolve_branch_tz(branch)
    today_local = datetime.now(tz).date()
    if strict_advance_window:
        if reservation_date < today_local:
            raise BadRequestError("Reservation date cannot be in the past", code="date_in_past")
        if reservation_date > today_local + timedelta(days=cfg.advance_days):
            raise BadRequestError(
                f"Reservations can only be made up to {cfg.advance_days} days in advance",
                code="date_too_far",
            )

    day_hours = get_day_hours(branch, reservation_date)
    if day_hours is None:
        raise BadRequestError(
            "Branch is closed on the selected date",
            code="branch_closed",
        )

    start_t = parse_hhmm(start_time_str)
    dur = duration_minutes or cfg.duration_minutes
    start_local = datetime.combine(reservation_date, start_t, tzinfo=tz)
    end_local = start_local + timedelta(minutes=dur)
    open_local = datetime.combine(reservation_date, day_hours[0], tzinfo=tz)
    close_local = datetime.combine(reservation_date, day_hours[1], tzinfo=tz)

    if start_local < open_local or end_local > close_local:
        raise BadRequestError(
            f"Selected time falls outside operating hours "
            f"({day_hours[0].strftime('%H:%M')}–{day_hours[1].strftime('%H:%M')})",
            code="outside_operating_hours",
        )

    if end_local.date() != reservation_date:
        raise BadRequestError(
            "Reservation must end on the same calendar day",
            code="invalid_time_window",
        )

    start_utc = start_local.astimezone(UTC)
    end_utc = end_local.astimezone(UTC)
    if strict_advance_window and start_utc < datetime.now(UTC) - timedelta(minutes=5):
        raise BadRequestError("Selected time slot has already passed", code="slot_in_past")

    tables, floors_by_id, sections_by_id = await load_active_branch_tables(
        db, tenant_id=branch.tenant_id, branch_id=branch.id
    )
    if not tables:
        raise ConflictError(
            "No active dining tables are configured for this branch",
            code="no_tables_available",
        )

    blocked = await find_blocking_table_ids(
        db,
        tenant_id=branch.tenant_id,
        branch_id=branch.id,
        slot_start=start_utc,
        slot_end=end_utc,
        buffer_minutes=cfg.buffer_minutes,
    )
    tables_by_id = {t.id: t for t in tables}

    selected: list[DiningTable]
    if requested_table_ids:
        unique_ids = list(dict.fromkeys(requested_table_ids))
        missing = [str(tid) for tid in unique_ids if tid not in tables_by_id]
        if missing:
            raise BadRequestError(
                "One or more selected tables are inactive, archived, or do not belong to branch",
                code="invalid_table_selection",
            )
        overlap = [tables_by_id[tid].table_number for tid in unique_ids if tid in blocked]
        if overlap:
            raise ConflictError(
                f"Table(s) {', '.join(overlap)} are already booked for this time slot",
                code="table_already_reserved",
            )
        selected = [tables_by_id[tid] for tid in unique_ids]
        total_cap = sum(t.capacity for t in selected)
        if total_cap < party_size:
            raise BadRequestError(
                f"Selected tables seat {total_cap}, which is less than party size {party_size}",
                code="insufficient_table_capacity",
            )
    else:
        free_tables = [t for t in tables if t.id not in blocked]
        combos = find_table_combinations(free_tables, party_size, floors_by_id, sections_by_id)
        if not combos:
            raise ConflictError(
                "No tables are available for this party size and time slot",
                code="no_tables_available",
            )
        chosen_ids = combos[0].table_ids
        selected = [tables_by_id[tid] for tid in chosen_ids]

    return start_local, end_local, start_utc, end_utc, selected


async def _broadcast_reservation_event(event: str, res: ReservationResponse) -> None:
    await realtime_broker.broadcast_branch_event(
        tenant_id=res.tenant_id,
        branch_id=res.branch_id,
        event=event,
        data={
            "reservation_id": str(res.id),
            "reference_code": res.reference_code,
            "status": res.status.value,
            "table_ids": [str(t.table_id) for t in res.tables],
            "table_numbers": [t.table_number_snapshot for t in res.tables],
            "party_size": res.party_size,
            "starts_at": res.starts_at.isoformat(),
            "ends_at": res.ends_at.isoformat(),
        },
    )


async def create_customer_reservation(
    db: AsyncSession,
    *,
    customer: User,
    payload: CustomerReservationCreateRequest,
) -> ReservationResponse:
    branch, brand, _tenant = await _load_public_branch(db, payload.branch_id)
    # Lock branch row to serialize concurrent bookings against the same branch.
    locked_branch = await _lock_branch(db, tenant_id=branch.tenant_id, branch_id=branch.id)
    cfg = extract_reservation_config(locked_branch)

    start_local, end_local, start_utc, end_utc, selected_tables = await _resolve_and_validate_slot(
        db,
        branch=locked_branch,
        reservation_date=payload.reservation_date,
        start_time_str=payload.start_time,
        party_size=payload.party_size,
        duration_minutes=payload.duration_minutes,
        requested_table_ids=payload.preferred_table_ids,
        strict_advance_window=True,
    )

    now = datetime.now(UTC)
    initial_status = ReservationStatus.CONFIRMED if cfg.auto_confirm else ReservationStatus.PENDING
    reservation = Reservation(
        tenant_id=locked_branch.tenant_id,
        brand_id=brand.id,
        branch_id=locked_branch.id,
        customer_user_id=customer.id,
        reference_code=_gen_reference(),
        source=ReservationSource.CUSTOMER,
        status=initial_status,
        reservation_date=payload.reservation_date,
        start_time=start_local.timetz().replace(tzinfo=None),
        end_time=end_local.timetz().replace(tzinfo=None),
        starts_at=start_utc,
        ends_at=end_utc,
        party_size=payload.party_size,
        customer_name=payload.customer_name,
        customer_email=(payload.customer_email or customer.email).strip().lower(),
        customer_phone=payload.customer_phone,
        special_requests=payload.special_requests.strip() if payload.special_requests else None,
        brand_name_snapshot=brand.name,
        branch_name_snapshot=locked_branch.name,
        confirmed_at=now if cfg.auto_confirm else None,
        last_modified_by_user_id=customer.id,
        last_modified_by_name_snapshot=customer.full_name,
        version=1,
    )
    db.add(reservation)
    await db.flush()

    for tbl in selected_tables:
        db.add(
            ReservationTable(
                tenant_id=locked_branch.tenant_id,
                branch_id=locked_branch.id,
                reservation_id=reservation.id,
                table_id=tbl.id,
                table_number_snapshot=tbl.table_number,
                table_capacity_snapshot=tbl.capacity,
            )
        )

    await db.commit()
    await db.refresh(reservation)
    detail = await _hydrate_one(db, reservation)

    await _broadcast_reservation_event("reservation.created", detail)
    if detail.status == ReservationStatus.CONFIRMED:
        await _broadcast_reservation_event("table.reserved", detail)
    return detail


async def list_customer_reservations(
    db: AsyncSession, *, customer: User
) -> list[ReservationResponse]:
    rows = list(
        (
            await db.execute(
                select(Reservation)
                .where(Reservation.customer_user_id == customer.id)
                .order_by(Reservation.starts_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return await _hydrate_reservations(db, rows)


async def get_customer_reservation(
    db: AsyncSession, *, customer: User, reservation_id: UUID
) -> ReservationResponse:
    row = (
        await db.execute(
            select(Reservation).where(
                Reservation.id == reservation_id,
                Reservation.customer_user_id == customer.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Reservation not found", code="reservation_not_found")
    return await _hydrate_one(db, row)


async def cancel_customer_reservation(
    db: AsyncSession,
    *,
    customer: User,
    reservation_id: UUID,
    reason: str | None = None,
) -> ReservationResponse:
    row = (
        await db.execute(
            select(Reservation)
            .where(
                Reservation.id == reservation_id,
                Reservation.customer_user_id == customer.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Reservation not found", code="reservation_not_found")
    if row.status not in (ReservationStatus.PENDING, ReservationStatus.CONFIRMED):
        raise ConflictError(
            f"Cannot cancel a reservation in '{row.status.value}' status",
            code="invalid_reservation_transition",
        )

    now = datetime.now(UTC)
    row.status = ReservationStatus.CANCELLED
    row.cancelled_at = now
    row.cancellation_reason = reason.strip() if reason else "Cancelled by customer"
    row.last_modified_by_user_id = customer.id
    row.last_modified_by_name_snapshot = customer.full_name
    row.version += 1

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.cancelled", detail)
    await _broadcast_reservation_event("table.released", detail)
    return detail


# ---------------------------------------------------------------------------
# Staff Reservation Management
# ---------------------------------------------------------------------------


async def list_branch_reservations(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    view: str = "all",
    target_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status_filter: ReservationStatus | None = None,
    search: str | None = None,
) -> list[ReservationResponse]:
    assert ctx.branch_id is not None
    stmt = select(Reservation).where(
        Reservation.tenant_id == ctx.tenant_id,
        Reservation.branch_id == ctx.branch_id,
    )

    if view == "day":
        ref_date = target_date or datetime.now(resolve_branch_tz(ctx.branch)).date()
        stmt = stmt.where(Reservation.reservation_date == ref_date)
    elif view == "week":
        ref_date = target_date or datetime.now(resolve_branch_tz(ctx.branch)).date()
        stmt = stmt.where(
            Reservation.reservation_date >= ref_date,
            Reservation.reservation_date <= ref_date + timedelta(days=6),
        )
    else:
        if date_from is not None:
            stmt = stmt.where(Reservation.reservation_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Reservation.reservation_date <= date_to)

    if status_filter is not None:
        stmt = stmt.where(Reservation.status == status_filter)

    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Reservation.customer_name.ilike(like),
                Reservation.customer_phone.ilike(like),
                Reservation.reference_code.ilike(like),
                Reservation.customer_email.ilike(like),
            )
        )

    stmt = stmt.order_by(Reservation.starts_at.asc())
    rows = list((await db.execute(stmt)).scalars().all())
    return await _hydrate_reservations(db, rows)


async def get_branch_reservation(
    db: AsyncSession, *, ctx: TenantContext, reservation_id: UUID
) -> ReservationResponse:
    assert ctx.branch_id is not None
    row = (
        await db.execute(
            select(Reservation).where(
                Reservation.id == reservation_id,
                Reservation.tenant_id == ctx.tenant_id,
                Reservation.branch_id == ctx.branch_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Reservation not found in this branch", code="reservation_not_found")
    return await _hydrate_one(db, row)


async def create_staff_reservation(
    db: AsyncSession, *, ctx: TenantContext, payload: StaffReservationCreateRequest
) -> ReservationResponse:
    assert ctx.branch_id is not None
    locked_branch = await _lock_branch(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)
    brand = await db.get(Brand, locked_branch.brand_id)

    start_local, end_local, start_utc, end_utc, selected_tables = await _resolve_and_validate_slot(
        db,
        branch=locked_branch,
        reservation_date=payload.reservation_date,
        start_time_str=payload.start_time,
        party_size=payload.party_size,
        duration_minutes=payload.duration_minutes,
        requested_table_ids=payload.table_ids,
        strict_advance_window=False,
    )

    now = datetime.now(UTC)
    initial_status = (
        ReservationStatus.SEATED if payload.seat_immediately else ReservationStatus.CONFIRMED
    )
    reservation = Reservation(
        tenant_id=locked_branch.tenant_id,
        brand_id=locked_branch.brand_id,
        branch_id=locked_branch.id,
        customer_user_id=None,
        reference_code=_gen_reference(),
        source=payload.source,
        status=initial_status,
        reservation_date=payload.reservation_date,
        start_time=start_local.timetz().replace(tzinfo=None),
        end_time=end_local.timetz().replace(tzinfo=None),
        starts_at=start_utc,
        ends_at=end_utc,
        party_size=payload.party_size,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email.strip().lower() if payload.customer_email else None,
        customer_phone=payload.customer_phone,
        special_requests=payload.special_requests.strip() if payload.special_requests else None,
        staff_notes=payload.staff_notes.strip() if payload.staff_notes else None,
        brand_name_snapshot=brand.name if brand else "Restaurant",
        branch_name_snapshot=locked_branch.name,
        confirmed_at=now,
        seated_at=now if payload.seat_immediately else None,
        last_modified_by_user_id=ctx.user.id,
        last_modified_by_name_snapshot=ctx.user.full_name,
        version=1,
    )
    db.add(reservation)
    await db.flush()

    for tbl in selected_tables:
        db.add(
            ReservationTable(
                tenant_id=locked_branch.tenant_id,
                branch_id=locked_branch.id,
                reservation_id=reservation.id,
                table_id=tbl.id,
                table_number_snapshot=tbl.table_number,
                table_capacity_snapshot=tbl.capacity,
            )
        )
        if payload.seat_immediately:
            tbl.operational_status_override = TableOperationalOverride.OCCUPIED
            tbl.operational_status_updated_at = now
            tbl.operational_status_updated_by_user_id = ctx.user.id

    await db.commit()
    await db.refresh(reservation)
    detail = await _hydrate_one(db, reservation)

    await _broadcast_reservation_event("reservation.created", detail)
    if payload.seat_immediately:
        await _broadcast_reservation_event("reservation.seated", detail)
    else:
        await _broadcast_reservation_event("table.reserved", detail)
    return detail


async def assign_reservation_tables(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    table_ids: list[UUID],
) -> ReservationResponse:
    assert ctx.branch_id is not None
    locked_branch = await _lock_branch(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)
    cfg = extract_reservation_config(locked_branch)

    row = (
        await db.execute(
            select(Reservation)
            .where(
                Reservation.id == reservation_id,
                Reservation.tenant_id == ctx.tenant_id,
                Reservation.branch_id == ctx.branch_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Reservation not found in this branch", code="reservation_not_found")
    if row.status in (
        ReservationStatus.COMPLETED,
        ReservationStatus.CANCELLED,
        ReservationStatus.NO_SHOW,
    ):
        raise ConflictError(
            f"Cannot reassign tables for reservation in '{row.status.value}' status",
            code="invalid_reservation_transition",
        )

    tables, _, _ = await load_active_branch_tables(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id
    )
    tables_by_id = {t.id: t for t in tables}
    unique_ids = list(dict.fromkeys(table_ids))

    if any(tid not in tables_by_id for tid in unique_ids):
        raise BadRequestError(
            "One or more tables are inactive, archived, or not in this branch",
            code="invalid_table_selection",
        )

    selected = [tables_by_id[tid] for tid in unique_ids]
    total_cap = sum(t.capacity for t in selected)
    if total_cap < row.party_size:
        raise BadRequestError(
            f"Selected tables seat {total_cap}, less than party size {row.party_size}",
            code="insufficient_table_capacity",
        )

    blocked = await find_blocking_table_ids(
        db,
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        slot_start=row.starts_at,
        slot_end=row.ends_at,
        buffer_minutes=cfg.buffer_minutes,
        exclude_reservation_id=row.id,
    )
    overlap = [tables_by_id[tid].table_number for tid in unique_ids if tid in blocked]
    if overlap:
        raise ConflictError(
            f"Table(s) {', '.join(overlap)} conflict with another reservation",
            code="table_already_reserved",
        )

    existing_links = (
        (
            await db.execute(
                select(ReservationTable).where(ReservationTable.reservation_id == row.id)
            )
        )
        .scalars()
        .all()
    )
    for link in existing_links:
        await db.delete(link)
    await db.flush()

    for tbl in selected:
        db.add(
            ReservationTable(
                tenant_id=ctx.tenant_id,
                branch_id=ctx.branch_id,
                reservation_id=row.id,
                table_id=tbl.id,
                table_number_snapshot=tbl.table_number,
                table_capacity_snapshot=tbl.capacity,
            )
        )

    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("table.reserved", detail)
    return detail


async def _load_locked_branch_reservation(
    db: AsyncSession, *, ctx: TenantContext, reservation_id: UUID
) -> Reservation:
    assert ctx.branch_id is not None
    row = (
        await db.execute(
            select(Reservation)
            .where(
                Reservation.id == reservation_id,
                Reservation.tenant_id == ctx.tenant_id,
                Reservation.branch_id == ctx.branch_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Reservation not found in this branch", code="reservation_not_found")
    return row


async def confirm_reservation(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    staff_notes: str | None = None,
) -> ReservationResponse:
    row = await _load_locked_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)
    if row.status != ReservationStatus.PENDING:
        raise ConflictError(
            f"Only pending reservations can be confirmed (current: '{row.status.value}')",
            code="invalid_reservation_transition",
        )
    now = datetime.now(UTC)
    row.status = ReservationStatus.CONFIRMED
    row.confirmed_at = now
    if staff_notes is not None:
        row.staff_notes = staff_notes.strip() or None
    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.confirmed", detail)
    await _broadcast_reservation_event("table.reserved", detail)
    return detail


async def cancel_branch_reservation(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    reason: str | None = None,
) -> ReservationResponse:
    row = await _load_locked_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)
    if row.status not in (ReservationStatus.PENDING, ReservationStatus.CONFIRMED):
        raise ConflictError(
            f"Cannot cancel reservation in '{row.status.value}' status",
            code="invalid_reservation_transition",
        )
    now = datetime.now(UTC)
    row.status = ReservationStatus.CANCELLED
    row.cancelled_at = now
    row.cancellation_reason = reason.strip() if reason else "Cancelled by staff"
    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.cancelled", detail)
    await _broadcast_reservation_event("table.released", detail)
    return detail


async def seat_reservation(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    staff_notes: str | None = None,
) -> ReservationResponse:
    row = await _load_locked_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)
    if row.status not in (ReservationStatus.PENDING, ReservationStatus.CONFIRMED):
        raise ConflictError(
            f"Cannot seat reservation in '{row.status.value}' status",
            code="invalid_reservation_transition",
        )
    now = datetime.now(UTC)
    row.status = ReservationStatus.SEATED
    row.seated_at = now
    if row.confirmed_at is None:
        row.confirmed_at = now
    if staff_notes is not None:
        row.staff_notes = staff_notes.strip() or None
    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    # Mark assigned tables as occupied
    table_ids = (
        (
            await db.execute(
                select(ReservationTable.table_id).where(ReservationTable.reservation_id == row.id)
            )
        )
        .scalars()
        .all()
    )
    if table_ids:
        tables = (
            (
                await db.execute(
                    select(DiningTable).where(
                        DiningTable.id.in_(table_ids),
                        DiningTable.tenant_id == ctx.tenant_id,
                        DiningTable.branch_id == ctx.branch_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        for tbl in tables:
            tbl.operational_status_override = TableOperationalOverride.OCCUPIED
            tbl.operational_status_updated_at = now
            tbl.operational_status_updated_by_user_id = ctx.user.id

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.seated", detail)
    await realtime_broker.broadcast_branch_event(
        tenant_id=row.tenant_id,
        branch_id=row.branch_id,
        event="floor_plan.table_updated",
        data={
            "table_ids": [str(t.table_id) for t in detail.tables],
            "reservation_id": str(detail.id),
            "live_status": "occupied",
        },
    )
    return detail


async def complete_reservation(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    staff_notes: str | None = None,
) -> ReservationResponse:
    row = await _load_locked_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)
    if row.status != ReservationStatus.SEATED:
        raise ConflictError(
            f"Only seated reservations can be completed (current: '{row.status.value}')",
            code="invalid_reservation_transition",
        )
    now = datetime.now(UTC)
    row.status = ReservationStatus.COMPLETED
    row.completed_at = now
    if staff_notes is not None:
        row.staff_notes = staff_notes.strip() or None
    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    table_ids = list(
        (
            await db.execute(
                select(ReservationTable.table_id).where(ReservationTable.reservation_id == row.id)
            )
        )
        .scalars()
        .all()
    )
    if table_ids:
        active_order_tables = set(
            (
                await db.execute(
                    select(Order.table_id).where(
                        Order.tenant_id == ctx.tenant_id,
                        Order.branch_id == ctx.branch_id,
                        Order.order_type == OrderType.DINE_IN,
                        Order.table_id.in_(table_ids),
                        Order.status.in_(_ACTIVE_ORDER_STATUSES),
                    )
                )
            )
            .scalars()
            .all()
        )
        tables = (
            (
                await db.execute(
                    select(DiningTable).where(
                        DiningTable.id.in_(table_ids),
                        DiningTable.tenant_id == ctx.tenant_id,
                        DiningTable.branch_id == ctx.branch_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        for tbl in tables:
            if (
                tbl.id not in active_order_tables
                and tbl.operational_status_override == TableOperationalOverride.OCCUPIED
            ):
                tbl.operational_status_override = None
                tbl.operational_status_updated_at = now
                tbl.operational_status_updated_by_user_id = ctx.user.id

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.completed", detail)
    await _broadcast_reservation_event("table.released", detail)
    await realtime_broker.broadcast_branch_event(
        tenant_id=row.tenant_id,
        branch_id=row.branch_id,
        event="floor_plan.table_updated",
        data={
            "table_ids": [str(t.table_id) for t in detail.tables],
            "reservation_id": str(detail.id),
            "live_status": "available",
        },
    )
    return detail


async def mark_reservation_no_show(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    reservation_id: UUID,
    staff_notes: str | None = None,
) -> ReservationResponse:
    row = await _load_locked_branch_reservation(db, ctx=ctx, reservation_id=reservation_id)
    if row.status not in (ReservationStatus.PENDING, ReservationStatus.CONFIRMED):
        raise ConflictError(
            f"Cannot mark reservation as no-show from '{row.status.value}' status",
            code="invalid_reservation_transition",
        )
    now = datetime.now(UTC)
    row.status = ReservationStatus.NO_SHOW
    row.no_show_at = now
    if staff_notes is not None:
        row.staff_notes = staff_notes.strip() or None
    row.last_modified_by_user_id = ctx.user.id
    row.last_modified_by_name_snapshot = ctx.user.full_name
    row.version += 1

    await db.commit()
    await db.refresh(row)
    detail = await _hydrate_one(db, row)
    await _broadcast_reservation_event("reservation.no_show", detail)
    await _broadcast_reservation_event("table.released", detail)
    return detail
