from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.realtime import realtime_broker
from app.modules.floor_plans.models import (
    DiningSection,
    DiningTable,
    Floor,
    FloorPlanVersion,
    FloorPlanVersionStatus,
    TableOperationalOverride,
)
from app.modules.floor_plans.schemas import (
    DraftCreateRequest,
    DraftUpdateRequest,
    FloorCreateRequest,
    FloorPlanLayoutSnapshot,
    FloorPlanVersionDetail,
    FloorPlanVersionSummary,
    FloorUpdateRequest,
    LiveFloorPlanResponse,
    LiveTableOrderSummary,
    LiveTableReservationSummary,
    LiveTableSessionSummary,
    LiveTableStateResponse,
    LiveTableStatus,
    PublishVersionRequest,
    RestoreVersionRequest,
    SectionCreateRequest,
    SectionUpdateRequest,
    SnapshotFloor,
    SnapshotSection,
    SnapshotTable,
    TableCreateRequest,
    TableStatusAction,
    TableUpdateRequest,
)
from app.modules.orders.models import Order, OrderItem, OrderStatus, OrderType, PaymentStatus
from app.modules.qr_ordering.models import TableSession, TableSessionStatus
from app.modules.reservations.availability import extract_reservation_config
from app.modules.reservations.models import Reservation, ReservationStatus, ReservationTable
from app.modules.tenants.models import Branch

_ACTIVE_DINE_IN_ORDER_STATUSES = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
)


def _version_counts(snapshot: dict[str, Any] | None) -> tuple[int, int]:
    if not snapshot:
        return 0, 0
    return len(snapshot.get("floors") or []), len(snapshot.get("tables") or [])


def _to_version_summary(v: FloorPlanVersion) -> FloorPlanVersionSummary:
    fc, tc = _version_counts(v.layout_snapshot)
    return FloorPlanVersionSummary(
        id=v.id,
        tenant_id=v.tenant_id,
        branch_id=v.branch_id,
        version_number=v.version_number,
        status=v.status,
        is_active_published=v.is_active_published,
        edit_revision=v.edit_revision,
        title=v.title,
        notes=v.notes,
        restored_from_version_id=v.restored_from_version_id,
        created_by_user_id=v.created_by_user_id,
        published_by_user_id=v.published_by_user_id,
        published_at=v.published_at,
        created_at=v.created_at,
        updated_at=v.updated_at,
        floor_count=fc,
        table_count=tc,
    )


def _to_version_detail(v: FloorPlanVersion) -> FloorPlanVersionDetail:
    parsed = FloorPlanLayoutSnapshot.model_validate(v.layout_snapshot or {})
    summary = _to_version_summary(v)
    return FloorPlanVersionDetail(**summary.model_dump(), layout_snapshot=parsed)


async def _build_snapshot_from_db(
    db: AsyncSession, *, tenant_id: UUID, branch_id: UUID
) -> FloorPlanLayoutSnapshot:
    floors = list(
        (
            await db.execute(
                select(Floor)
                .where(
                    Floor.tenant_id == tenant_id,
                    Floor.branch_id == branch_id,
                    Floor.archived_at.is_(None),
                )
                .order_by(Floor.display_order.asc(), Floor.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    sections = list(
        (
            await db.execute(
                select(DiningSection)
                .where(
                    DiningSection.tenant_id == tenant_id,
                    DiningSection.branch_id == branch_id,
                    DiningSection.archived_at.is_(None),
                )
                .order_by(DiningSection.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    tables = list(
        (
            await db.execute(
                select(DiningTable)
                .where(
                    DiningTable.tenant_id == tenant_id,
                    DiningTable.branch_id == branch_id,
                    DiningTable.archived_at.is_(None),
                )
                .order_by(DiningTable.table_number.asc())
            )
        )
        .scalars()
        .all()
    )

    if not floors:
        default_floor_id = uuid4()
        floors_snap = [
            SnapshotFloor(
                id=default_floor_id,
                name="Ground Floor",
                width=1200,
                height=800,
                canvas_settings={"grid_size": 20, "show_grid": True},
                display_order=0,
                is_active=True,
            )
        ]
    else:
        floors_snap = [
            SnapshotFloor(
                id=f.id,
                name=f.name,
                width=f.width,
                height=f.height,
                canvas_settings=dict(f.canvas_settings or {}),
                display_order=f.display_order,
                is_active=f.is_active,
            )
            for f in floors
        ]

    sections_snap = [
        SnapshotSection(
            id=s.id,
            floor_id=s.floor_id,
            name=s.name,
            section_type=s.section_type,
            pos_x=s.pos_x,
            pos_y=s.pos_y,
            width=s.width,
            height=s.height,
            visual_props=dict(s.visual_props or {}),
            is_active=s.is_active,
        )
        for s in sections
    ]
    tables_snap = [
        SnapshotTable(
            id=t.id,
            floor_id=t.floor_id,
            section_id=t.section_id,
            table_number=t.table_number,
            capacity=t.capacity,
            shape=t.shape,
            pos_x=t.pos_x,
            pos_y=t.pos_y,
            width=t.width,
            height=t.height,
            rotation=t.rotation,
            description=t.description,
            visual_props=dict(t.visual_props or {}),
            is_active=t.is_active,
        )
        for t in tables
    ]
    return FloorPlanLayoutSnapshot(
        floors=floors_snap,
        sections=sections_snap,
        tables=tables_snap,
        elements=[],
    )


# ---------------------------------------------------------------------------
# Normalized CRUD: Floors
# ---------------------------------------------------------------------------


async def list_floors(
    db: AsyncSession, *, ctx: TenantContext, include_archived: bool = False
) -> list[Floor]:
    assert ctx.branch_id is not None
    stmt = select(Floor).where(
        Floor.tenant_id == ctx.tenant_id,
        Floor.branch_id == ctx.branch_id,
    )
    if not include_archived:
        stmt = stmt.where(Floor.archived_at.is_(None))
    stmt = stmt.order_by(Floor.display_order.asc(), Floor.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_floor(
    db: AsyncSession, *, ctx: TenantContext, payload: FloorCreateRequest
) -> Floor:
    assert ctx.branch_id is not None
    floor = Floor(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        width=payload.width,
        height=payload.height,
        canvas_settings=payload.canvas_settings,
        display_order=payload.display_order,
        is_active=payload.is_active,
    )
    db.add(floor)
    await db.commit()
    await db.refresh(floor)
    return floor


async def _get_floor_or_404(
    db: AsyncSession, *, tenant_id: UUID, branch_id: UUID, floor_id: UUID
) -> Floor:
    floor = (
        await db.execute(
            select(Floor).where(
                Floor.id == floor_id,
                Floor.tenant_id == tenant_id,
                Floor.branch_id == branch_id,
            )
        )
    ).scalar_one_or_none()
    if floor is None:
        raise NotFoundError("Floor not found in this branch", code="floor_not_found")
    return floor


async def update_floor(
    db: AsyncSession, *, ctx: TenantContext, floor_id: UUID, payload: FloorUpdateRequest
) -> Floor:
    assert ctx.branch_id is not None
    floor = await _get_floor_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=floor_id
    )
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    for field, value in updates.items():
        setattr(floor, field, value)
    await db.commit()
    await db.refresh(floor)
    return floor


async def archive_floor(db: AsyncSession, *, ctx: TenantContext, floor_id: UUID) -> Floor:
    assert ctx.branch_id is not None
    floor = await _get_floor_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=floor_id
    )
    now = datetime.now(UTC)
    floor.is_active = False
    floor.archived_at = now

    sections = (
        (
            await db.execute(
                select(DiningSection).where(
                    DiningSection.tenant_id == ctx.tenant_id,
                    DiningSection.branch_id == ctx.branch_id,
                    DiningSection.floor_id == floor.id,
                    DiningSection.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for sec in sections:
        sec.is_active = False
        sec.archived_at = now

    tables = (
        (
            await db.execute(
                select(DiningTable).where(
                    DiningTable.tenant_id == ctx.tenant_id,
                    DiningTable.branch_id == ctx.branch_id,
                    DiningTable.floor_id == floor.id,
                    DiningTable.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for tbl in tables:
        tbl.is_active = False
        tbl.archived_at = now

    await db.commit()
    await db.refresh(floor)
    return floor


# ---------------------------------------------------------------------------
# Normalized CRUD: Dining Sections
# ---------------------------------------------------------------------------


async def list_sections(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    floor_id: UUID | None = None,
    include_archived: bool = False,
) -> list[DiningSection]:
    assert ctx.branch_id is not None
    stmt = select(DiningSection).where(
        DiningSection.tenant_id == ctx.tenant_id,
        DiningSection.branch_id == ctx.branch_id,
    )
    if floor_id is not None:
        stmt = stmt.where(DiningSection.floor_id == floor_id)
    if not include_archived:
        stmt = stmt.where(DiningSection.archived_at.is_(None))
    stmt = stmt.order_by(DiningSection.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_section(
    db: AsyncSession, *, ctx: TenantContext, payload: SectionCreateRequest
) -> DiningSection:
    assert ctx.branch_id is not None
    floor = await _get_floor_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=payload.floor_id
    )
    if floor.archived_at is not None:
        raise BadRequestError("Cannot add a section to an archived floor", code="floor_archived")
    section = DiningSection(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        floor_id=floor.id,
        name=payload.name.strip(),
        section_type=payload.section_type,
        pos_x=payload.pos_x,
        pos_y=payload.pos_y,
        width=payload.width,
        height=payload.height,
        visual_props=payload.visual_props,
        is_active=payload.is_active,
    )
    db.add(section)
    await db.commit()
    await db.refresh(section)
    return section


async def _get_section_or_404(
    db: AsyncSession, *, tenant_id: UUID, branch_id: UUID, section_id: UUID
) -> DiningSection:
    section = (
        await db.execute(
            select(DiningSection).where(
                DiningSection.id == section_id,
                DiningSection.tenant_id == tenant_id,
                DiningSection.branch_id == branch_id,
            )
        )
    ).scalar_one_or_none()
    if section is None:
        raise NotFoundError("Dining section not found in this branch", code="section_not_found")
    return section


async def update_section(
    db: AsyncSession, *, ctx: TenantContext, section_id: UUID, payload: SectionUpdateRequest
) -> DiningSection:
    assert ctx.branch_id is not None
    section = await _get_section_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, section_id=section_id
    )
    updates = payload.model_dump(exclude_unset=True)
    if "floor_id" in updates and updates["floor_id"] is not None:
        floor = await _get_floor_or_404(
            db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=updates["floor_id"]
        )
        if floor.archived_at is not None:
            raise BadRequestError("Cannot move section to an archived floor", code="floor_archived")
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    for field, value in updates.items():
        setattr(section, field, value)
    await db.commit()
    await db.refresh(section)
    return section


async def archive_section(
    db: AsyncSession, *, ctx: TenantContext, section_id: UUID
) -> DiningSection:
    assert ctx.branch_id is not None
    section = await _get_section_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, section_id=section_id
    )
    section.is_active = False
    section.archived_at = datetime.now(UTC)

    tables = (
        (
            await db.execute(
                select(DiningTable).where(
                    DiningTable.tenant_id == ctx.tenant_id,
                    DiningTable.branch_id == ctx.branch_id,
                    DiningTable.section_id == section.id,
                )
            )
        )
        .scalars()
        .all()
    )
    for tbl in tables:
        tbl.section_id = None

    await db.commit()
    await db.refresh(section)
    return section


# ---------------------------------------------------------------------------
# Normalized CRUD: Dining Tables
# ---------------------------------------------------------------------------


async def list_tables(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    floor_id: UUID | None = None,
    include_archived: bool = False,
) -> list[DiningTable]:
    assert ctx.branch_id is not None
    stmt = select(DiningTable).where(
        DiningTable.tenant_id == ctx.tenant_id,
        DiningTable.branch_id == ctx.branch_id,
    )
    if floor_id is not None:
        stmt = stmt.where(DiningTable.floor_id == floor_id)
    if not include_archived:
        stmt = stmt.where(DiningTable.archived_at.is_(None))
    stmt = stmt.order_by(DiningTable.table_number.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_table(
    db: AsyncSession, *, ctx: TenantContext, payload: TableCreateRequest
) -> DiningTable:
    assert ctx.branch_id is not None
    floor = await _get_floor_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=payload.floor_id
    )
    if floor.archived_at is not None:
        raise BadRequestError("Cannot add a table to an archived floor", code="floor_archived")

    if payload.section_id is not None:
        section = await _get_section_or_404(
            db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, section_id=payload.section_id
        )
        if section.floor_id != floor.id:
            raise BadRequestError(
                "Table section must belong to the same floor", code="section_floor_mismatch"
            )

    dup = (
        await db.execute(
            select(DiningTable.id).where(
                DiningTable.tenant_id == ctx.tenant_id,
                DiningTable.branch_id == ctx.branch_id,
                DiningTable.archived_at.is_(None),
                func.lower(DiningTable.table_number) == payload.table_number.lower(),
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(
            f"Table number '{payload.table_number}' already exists in this branch",
            code="duplicate_table_number",
        )

    table = DiningTable(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        floor_id=floor.id,
        section_id=payload.section_id,
        table_number=payload.table_number,
        capacity=payload.capacity,
        shape=payload.shape,
        pos_x=payload.pos_x,
        pos_y=payload.pos_y,
        width=payload.width,
        height=payload.height,
        rotation=payload.rotation,
        description=payload.description,
        visual_props=payload.visual_props,
        is_active=payload.is_active,
    )
    db.add(table)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            f"Table number '{payload.table_number}' already exists in this branch",
            code="duplicate_table_number",
        ) from exc
    await db.refresh(table)
    return table


async def _get_table_or_404(
    db: AsyncSession, *, tenant_id: UUID, branch_id: UUID, table_id: UUID
) -> DiningTable:
    table = (
        await db.execute(
            select(DiningTable).where(
                DiningTable.id == table_id,
                DiningTable.tenant_id == tenant_id,
                DiningTable.branch_id == branch_id,
            )
        )
    ).scalar_one_or_none()
    if table is None:
        raise NotFoundError("Table not found in this branch", code="table_not_found")
    return table


async def update_table(
    db: AsyncSession, *, ctx: TenantContext, table_id: UUID, payload: TableUpdateRequest
) -> DiningTable:
    assert ctx.branch_id is not None
    table = await _get_table_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, table_id=table_id
    )
    updates = payload.model_dump(exclude_unset=True)
    target_floor_id = updates.get("floor_id") or table.floor_id
    if "floor_id" in updates and updates["floor_id"] is not None:
        floor = await _get_floor_or_404(
            db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, floor_id=target_floor_id
        )
        if floor.archived_at is not None:
            raise BadRequestError("Cannot move table to an archived floor", code="floor_archived")

    if "section_id" in updates and updates["section_id"] is not None:
        section = await _get_section_or_404(
            db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, section_id=updates["section_id"]
        )
        if section.floor_id != target_floor_id:
            raise BadRequestError(
                "Table section must belong to the same floor", code="section_floor_mismatch"
            )

    if "table_number" in updates and updates["table_number"] is not None:
        new_num = updates["table_number"]
        dup = (
            await db.execute(
                select(DiningTable.id).where(
                    DiningTable.tenant_id == ctx.tenant_id,
                    DiningTable.branch_id == ctx.branch_id,
                    DiningTable.archived_at.is_(None),
                    DiningTable.id != table.id,
                    func.lower(DiningTable.table_number) == new_num.lower(),
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError(
                f"Table number '{new_num}' already exists in this branch",
                code="duplicate_table_number",
            )

    for field, value in updates.items():
        setattr(table, field, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "Duplicate table number in this branch", code="duplicate_table_number"
        ) from exc
    await db.refresh(table)
    return table


async def archive_table(db: AsyncSession, *, ctx: TenantContext, table_id: UUID) -> DiningTable:
    """Soft-archive a table so historical Order.table_id references remain valid."""
    assert ctx.branch_id is not None
    table = await _get_table_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, table_id=table_id
    )
    table.is_active = False
    table.archived_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(table)
    return table


# ---------------------------------------------------------------------------
# Versioning Workflow (Draft, Update, Publish, Restore)
# ---------------------------------------------------------------------------


async def list_versions(db: AsyncSession, *, ctx: TenantContext) -> list[FloorPlanVersionSummary]:
    assert ctx.branch_id is not None
    rows = (
        (
            await db.execute(
                select(FloorPlanVersion)
                .where(
                    FloorPlanVersion.tenant_id == ctx.tenant_id,
                    FloorPlanVersion.branch_id == ctx.branch_id,
                )
                .order_by(FloorPlanVersion.version_number.desc())
            )
        )
        .scalars()
        .all()
    )
    return [_to_version_summary(v) for v in rows]


async def get_version_detail(
    db: AsyncSession, *, ctx: TenantContext, version_id: UUID
) -> FloorPlanVersionDetail:
    assert ctx.branch_id is not None
    version = (
        await db.execute(
            select(FloorPlanVersion).where(
                FloorPlanVersion.id == version_id,
                FloorPlanVersion.tenant_id == ctx.tenant_id,
                FloorPlanVersion.branch_id == ctx.branch_id,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError("Floor plan version not found", code="version_not_found")
    return _to_version_detail(version)


async def _next_version_number(db: AsyncSession, *, tenant_id: UUID, branch_id: UUID) -> int:
    current_max = (
        await db.execute(
            select(func.coalesce(func.max(FloorPlanVersion.version_number), 0)).where(
                FloorPlanVersion.tenant_id == tenant_id,
                FloorPlanVersion.branch_id == branch_id,
            )
        )
    ).scalar_one()
    return int(current_max) + 1


async def _lock_branch(db: AsyncSession, *, tenant_id: UUID, branch_id: UUID) -> None:
    await db.execute(
        select(Branch.id)
        .where(Branch.id == branch_id, Branch.tenant_id == tenant_id)
        .with_for_update()
    )


async def create_draft(
    db: AsyncSession, *, ctx: TenantContext, payload: DraftCreateRequest
) -> FloorPlanVersionDetail:
    assert ctx.branch_id is not None
    await _lock_branch(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)

    snapshot: FloorPlanLayoutSnapshot
    restored_from_id: UUID | None = None
    if payload.layout_snapshot is not None:
        snapshot = payload.layout_snapshot
    elif payload.source_version_id is not None:
        src = (
            await db.execute(
                select(FloorPlanVersion).where(
                    FloorPlanVersion.id == payload.source_version_id,
                    FloorPlanVersion.tenant_id == ctx.tenant_id,
                    FloorPlanVersion.branch_id == ctx.branch_id,
                )
            )
        ).scalar_one_or_none()
        if src is None:
            raise NotFoundError("Source version not found", code="version_not_found")
        snapshot = FloorPlanLayoutSnapshot.model_validate(src.layout_snapshot or {})
        restored_from_id = src.id
    else:
        active = (
            await db.execute(
                select(FloorPlanVersion).where(
                    FloorPlanVersion.tenant_id == ctx.tenant_id,
                    FloorPlanVersion.branch_id == ctx.branch_id,
                    FloorPlanVersion.is_active_published.is_(True),
                )
            )
        ).scalar_one_or_none()
        if active is not None:
            snapshot = FloorPlanLayoutSnapshot.model_validate(active.layout_snapshot or {})
        else:
            snapshot = await _build_snapshot_from_db(
                db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id
            )

    next_num = await _next_version_number(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)
    version = FloorPlanVersion(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        version_number=next_num,
        status=FloorPlanVersionStatus.DRAFT,
        is_active_published=False,
        edit_revision=1,
        title=payload.title or f"Draft v{next_num}",
        notes=payload.notes,
        layout_snapshot=snapshot.model_dump(mode="json"),
        restored_from_version_id=restored_from_id,
        created_by_user_id=ctx.user.id,
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    return _to_version_detail(version)


async def update_draft(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    version_id: UUID,
    payload: DraftUpdateRequest,
) -> FloorPlanVersionDetail:
    assert ctx.branch_id is not None
    version = (
        await db.execute(
            select(FloorPlanVersion)
            .where(
                FloorPlanVersion.id == version_id,
                FloorPlanVersion.tenant_id == ctx.tenant_id,
                FloorPlanVersion.branch_id == ctx.branch_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError("Floor plan version not found", code="version_not_found")
    if version.status != FloorPlanVersionStatus.DRAFT:
        raise ConflictError(
            "Only draft floor plan versions can be edited. Create a new draft instead.",
            code="version_not_editable",
        )
    if version.edit_revision != payload.expected_edit_revision:
        raise ConflictError(
            "This draft was updated by another session. Reload before saving.",
            code="concurrent_floor_plan_update",
        )

    version.layout_snapshot = payload.layout_snapshot.model_dump(mode="json")
    if payload.title is not None:
        version.title = payload.title
    if payload.notes is not None:
        version.notes = payload.notes
    version.edit_revision += 1

    await db.commit()
    await db.refresh(version)
    return _to_version_detail(version)


async def _sync_normalized_entities_from_snapshot(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    branch_id: UUID,
    snapshot: FloorPlanLayoutSnapshot,
    now: datetime,
) -> None:
    """Atomically synchronize floors, sections, and tables without hard-deleting records."""
    snap_floor_ids = {f.id for f in snapshot.floors}
    snap_section_ids = {s.id for s in snapshot.sections}
    snap_table_ids = {t.id for t in snapshot.tables}

    existing_floors = {
        f.id: f
        for f in (
            await db.execute(
                select(Floor).where(Floor.tenant_id == tenant_id, Floor.branch_id == branch_id)
            )
        )
        .scalars()
        .all()
    }
    existing_sections = {
        s.id: s
        for s in (
            await db.execute(
                select(DiningSection).where(
                    DiningSection.tenant_id == tenant_id, DiningSection.branch_id == branch_id
                )
            )
        )
        .scalars()
        .all()
    }
    existing_tables = {
        t.id: t
        for t in (
            await db.execute(
                select(DiningTable).where(
                    DiningTable.tenant_id == tenant_id, DiningTable.branch_id == branch_id
                )
            )
        )
        .scalars()
        .all()
    }

    # 1. Soft-archive removed tables FIRST so active unique index never conflicts.
    for tid, tbl in existing_tables.items():
        if tid not in snap_table_ids and tbl.archived_at is None:
            tbl.is_active = False
            tbl.archived_at = now
    await db.flush()

    # 2. Upsert floors
    for sf in snapshot.floors:
        fl = existing_floors.get(sf.id)
        if fl is None:
            fl = Floor(
                id=sf.id,
                tenant_id=tenant_id,
                branch_id=branch_id,
                name=sf.name,
                width=sf.width,
                height=sf.height,
                canvas_settings=sf.canvas_settings,
                display_order=sf.display_order,
                is_active=sf.is_active,
                archived_at=None,
            )
            db.add(fl)
        else:
            fl.name = sf.name
            fl.width = sf.width
            fl.height = sf.height
            fl.canvas_settings = sf.canvas_settings
            fl.display_order = sf.display_order
            fl.is_active = sf.is_active
            fl.archived_at = None
    await db.flush()

    # 3. Soft-archive removed sections, then upsert snapshot sections
    for sid, sec in existing_sections.items():
        if sid not in snap_section_ids and sec.archived_at is None:
            sec.is_active = False
            sec.archived_at = now
    await db.flush()

    for ss in snapshot.sections:
        sec = existing_sections.get(ss.id)
        if sec is None:
            sec = DiningSection(
                id=ss.id,
                tenant_id=tenant_id,
                branch_id=branch_id,
                floor_id=ss.floor_id,
                name=ss.name,
                section_type=ss.section_type,
                pos_x=ss.pos_x,
                pos_y=ss.pos_y,
                width=ss.width,
                height=ss.height,
                visual_props=ss.visual_props,
                is_active=ss.is_active,
                archived_at=None,
            )
            db.add(sec)
        else:
            sec.floor_id = ss.floor_id
            sec.name = ss.name
            sec.section_type = ss.section_type
            sec.pos_x = ss.pos_x
            sec.pos_y = ss.pos_y
            sec.width = ss.width
            sec.height = ss.height
            sec.visual_props = ss.visual_props
            sec.is_active = ss.is_active
            sec.archived_at = None
    await db.flush()

    # 4. Temporarily rename existing kept tables whose lowercase table_number changed
    #    so swapping table labels (e.g. T1 <-> T2) never trips the partial unique index.
    for st in snapshot.tables:
        tbl = existing_tables.get(st.id)
        if tbl is not None and (
            tbl.archived_at is not None or tbl.table_number.lower() != st.table_number.lower()
        ):
            tbl.table_number = f"__swap_{tbl.id.hex[:24]}"
            tbl.archived_at = now
    await db.flush()

    # 5. Upsert all tables from snapshot
    for st in snapshot.tables:
        tbl = existing_tables.get(st.id)
        if tbl is None:
            tbl = DiningTable(
                id=st.id,
                tenant_id=tenant_id,
                branch_id=branch_id,
                floor_id=st.floor_id,
                section_id=st.section_id,
                table_number=st.table_number,
                capacity=st.capacity,
                shape=st.shape,
                pos_x=st.pos_x,
                pos_y=st.pos_y,
                width=st.width,
                height=st.height,
                rotation=st.rotation,
                description=st.description,
                visual_props=st.visual_props,
                is_active=st.is_active,
                archived_at=None,
            )
            db.add(tbl)
        else:
            tbl.floor_id = st.floor_id
            tbl.section_id = st.section_id
            tbl.table_number = st.table_number
            tbl.capacity = st.capacity
            tbl.shape = st.shape
            tbl.pos_x = st.pos_x
            tbl.pos_y = st.pos_y
            tbl.width = st.width
            tbl.height = st.height
            tbl.rotation = st.rotation
            tbl.description = st.description
            tbl.visual_props = st.visual_props
            tbl.is_active = st.is_active
            tbl.archived_at = None
    await db.flush()

    # 6. Soft-archive removed floors last (after tables/sections moved off them)
    for fid, fl in existing_floors.items():
        if fid not in snap_floor_ids and fl.archived_at is None:
            fl.is_active = False
            fl.archived_at = now
    await db.flush()


async def publish_version(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    version_id: UUID,
    payload: PublishVersionRequest,
) -> FloorPlanVersionDetail:
    assert ctx.branch_id is not None
    await _lock_branch(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)

    version = (
        await db.execute(
            select(FloorPlanVersion)
            .where(
                FloorPlanVersion.id == version_id,
                FloorPlanVersion.tenant_id == ctx.tenant_id,
                FloorPlanVersion.branch_id == ctx.branch_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError("Floor plan version not found", code="version_not_found")
    if version.status != FloorPlanVersionStatus.DRAFT:
        raise ConflictError(
            "Only draft versions can be published",
            code="version_not_publishable",
        )
    if (
        payload.expected_edit_revision is not None
        and version.edit_revision != payload.expected_edit_revision
    ):
        raise ConflictError(
            "This draft was updated by another session. Reload before publishing.",
            code="concurrent_floor_plan_update",
        )

    snapshot = FloorPlanLayoutSnapshot.model_validate(version.layout_snapshot or {})
    if not snapshot.floors:
        raise BadRequestError(
            "Floor plan must contain at least one floor before publishing",
            code="empty_floor_plan",
        )

    now = datetime.now(UTC)

    # Archive previous active published version and flush first to satisfy unique partial index
    prev_active = (
        (
            await db.execute(
                select(FloorPlanVersion).where(
                    FloorPlanVersion.tenant_id == ctx.tenant_id,
                    FloorPlanVersion.branch_id == ctx.branch_id,
                    FloorPlanVersion.is_active_published.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for prev in prev_active:
        prev.is_active_published = False
        prev.status = FloorPlanVersionStatus.ARCHIVED
    await db.flush()

    await _sync_normalized_entities_from_snapshot(
        db,
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        snapshot=snapshot,
        now=now,
    )

    version.status = FloorPlanVersionStatus.PUBLISHED
    version.is_active_published = True
    version.published_by_user_id = ctx.user.id
    version.published_at = now
    if payload.title is not None:
        version.title = payload.title
    if payload.notes is not None:
        version.notes = payload.notes

    await db.commit()
    await db.refresh(version)

    detail = _to_version_detail(version)
    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="floor_plan.published",
        data={
            "version_id": str(detail.id),
            "version_number": detail.version_number,
            "published_at": detail.published_at.isoformat() if detail.published_at else None,
        },
    )
    return detail


async def restore_version(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    version_id: UUID,
    payload: RestoreVersionRequest,
) -> FloorPlanVersionDetail:
    assert ctx.branch_id is not None
    await _lock_branch(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)

    source = (
        await db.execute(
            select(FloorPlanVersion).where(
                FloorPlanVersion.id == version_id,
                FloorPlanVersion.tenant_id == ctx.tenant_id,
                FloorPlanVersion.branch_id == ctx.branch_id,
            )
        )
    ).scalar_one_or_none()
    if source is None:
        raise NotFoundError("Floor plan version not found", code="version_not_found")

    snapshot = FloorPlanLayoutSnapshot.model_validate(source.layout_snapshot or {})
    next_num = await _next_version_number(db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id)

    restored = FloorPlanVersion(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        version_number=next_num,
        status=FloorPlanVersionStatus.DRAFT,
        is_active_published=False,
        edit_revision=1,
        title=payload.title or f"Restored from v{source.version_number}",
        notes=payload.notes,
        layout_snapshot=snapshot.model_dump(mode="json"),
        restored_from_version_id=source.id,
        created_by_user_id=ctx.user.id,
    )
    db.add(restored)
    await db.flush()

    if payload.publish_immediately:
        if not snapshot.floors:
            raise BadRequestError(
                "Cannot publish an empty floor plan snapshot",
                code="empty_floor_plan",
            )
        now = datetime.now(UTC)
        prev_active = (
            (
                await db.execute(
                    select(FloorPlanVersion).where(
                        FloorPlanVersion.tenant_id == ctx.tenant_id,
                        FloorPlanVersion.branch_id == ctx.branch_id,
                        FloorPlanVersion.is_active_published.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for prev in prev_active:
            prev.is_active_published = False
            prev.status = FloorPlanVersionStatus.ARCHIVED
        await db.flush()

        await _sync_normalized_entities_from_snapshot(
            db,
            tenant_id=ctx.tenant_id,
            branch_id=ctx.branch_id,
            snapshot=snapshot,
            now=now,
        )
        restored.status = FloorPlanVersionStatus.PUBLISHED
        restored.is_active_published = True
        restored.published_by_user_id = ctx.user.id
        restored.published_at = now

    await db.commit()
    await db.refresh(restored)

    detail = _to_version_detail(restored)
    if payload.publish_immediately:
        await realtime_broker.broadcast_branch_event(
            tenant_id=ctx.tenant_id,
            branch_id=ctx.branch_id,
            event="floor_plan.published",
            data={
                "version_id": str(detail.id),
                "version_number": detail.version_number,
                "restored_from_version_id": str(source.id),
                "published_at": detail.published_at.isoformat() if detail.published_at else None,
            },
        )
    return detail


# ---------------------------------------------------------------------------
# Live Operations Mode
# ---------------------------------------------------------------------------


def _derive_live_status(
    table: DiningTable,
    orders: list[Order],
    *,
    has_seated_reservation: bool = False,
    has_upcoming_reservation: bool = False,
    has_open_session: bool = False,
) -> LiveTableStatus:
    override = table.operational_status_override
    if not table.is_active or override == TableOperationalOverride.UNAVAILABLE:
        return LiveTableStatus.UNAVAILABLE
    if override == TableOperationalOverride.CLEANING:
        return LiveTableStatus.CLEANING
    if any(o.status == OrderStatus.READY and o.served_at is None for o in orders):
        return LiveTableStatus.AWAITING_SERVICE
    if any(
        o.payment_status != PaymentStatus.PAID
        and (o.served_at is not None or o.status == OrderStatus.COMPLETED)
        for o in orders
    ):
        return LiveTableStatus.AWAITING_PAYMENT
    if (
        any(o.status in _ACTIVE_DINE_IN_ORDER_STATUSES for o in orders)
        or has_seated_reservation
        or has_open_session
        or override == TableOperationalOverride.OCCUPIED
    ):
        return LiveTableStatus.OCCUPIED
    if has_upcoming_reservation:
        return LiveTableStatus.RESERVED
    return LiveTableStatus.AVAILABLE


async def get_live_floor_plan(db: AsyncSession, *, ctx: TenantContext) -> LiveFloorPlanResponse:
    assert ctx.branch_id is not None

    active_version = (
        await db.execute(
            select(FloorPlanVersion).where(
                FloorPlanVersion.tenant_id == ctx.tenant_id,
                FloorPlanVersion.branch_id == ctx.branch_id,
                FloorPlanVersion.is_active_published.is_(True),
            )
        )
    ).scalar_one_or_none()

    if active_version is not None:
        layout = FloorPlanLayoutSnapshot.model_validate(active_version.layout_snapshot or {})
        version_summary: FloorPlanVersionSummary | None = _to_version_summary(active_version)
    else:
        layout = FloorPlanLayoutSnapshot()
        version_summary = None

    tables = list(
        (
            await db.execute(
                select(DiningTable)
                .where(
                    DiningTable.tenant_id == ctx.tenant_id,
                    DiningTable.branch_id == ctx.branch_id,
                    DiningTable.archived_at.is_(None),
                )
                .order_by(DiningTable.table_number.asc())
            )
        )
        .scalars()
        .all()
    )

    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=12)
    dine_in_orders = list(
        (
            await db.execute(
                select(Order)
                .where(
                    Order.tenant_id == ctx.tenant_id,
                    Order.branch_id == ctx.branch_id,
                    Order.order_type == OrderType.DINE_IN,
                    or_(
                        Order.status.in_(_ACTIVE_DINE_IN_ORDER_STATUSES),
                        (Order.status == OrderStatus.COMPLETED)
                        & (Order.payment_status != PaymentStatus.PAID)
                        & (Order.created_at >= cutoff),
                    ),
                )
                .order_by(Order.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    item_counts: dict[UUID, int] = {}
    if dine_in_orders:
        order_ids = [o.id for o in dine_in_orders]
        rows = (
            await db.execute(
                select(OrderItem.order_id, func.coalesce(func.sum(OrderItem.quantity), 0))
                .where(OrderItem.order_id.in_(order_ids))
                .group_by(OrderItem.order_id)
            )
        ).all()
        item_counts = {row[0]: int(row[1]) for row in rows}

    orders_by_table_id: dict[UUID, list[Order]] = defaultdict(list)
    orders_by_label: dict[str, list[Order]] = defaultdict(list)
    for o in dine_in_orders:
        if o.table_id is not None:
            orders_by_table_id[o.table_id].append(o)
        elif o.table_label:
            orders_by_label[o.table_label.strip().lower()].append(o)

    # Load active & upcoming reservations for this branch
    upcoming_window_minutes = 120
    if ctx.branch is not None:
        upcoming_window_minutes = extract_reservation_config(ctx.branch).upcoming_window_minutes
    window_end = now + timedelta(minutes=upcoming_window_minutes)
    res_rows = (
        await db.execute(
            select(ReservationTable.table_id, Reservation)
            .join(
                Reservation,
                (Reservation.id == ReservationTable.reservation_id)
                & (Reservation.tenant_id == ReservationTable.tenant_id)
                & (Reservation.branch_id == ReservationTable.branch_id),
            )
            .where(
                Reservation.tenant_id == ctx.tenant_id,
                Reservation.branch_id == ctx.branch_id,
                or_(
                    Reservation.status == ReservationStatus.SEATED,
                    (
                        Reservation.status.in_(
                            (ReservationStatus.CONFIRMED, ReservationStatus.PENDING)
                        )
                        & (Reservation.ends_at > now)
                        & (Reservation.starts_at <= now + timedelta(hours=24))
                    ),
                ),
            )
            .order_by(Reservation.starts_at.asc())
        )
    ).all()

    seated_res_by_table: dict[UUID, LiveTableReservationSummary] = {}
    upcoming_res_by_table: dict[UUID, list[LiveTableReservationSummary]] = defaultdict(list)
    reserved_now_table_ids: set[UUID] = set()
    for tbl_id, res in res_rows:
        summary = LiveTableReservationSummary(
            id=res.id,
            reference_code=res.reference_code,
            status=res.status.value,
            customer_name=res.customer_name,
            party_size=res.party_size,
            starts_at=res.starts_at,
            ends_at=res.ends_at,
            special_requests=res.special_requests,
        )
        if res.status == ReservationStatus.SEATED:
            seated_res_by_table.setdefault(tbl_id, summary)
        else:
            upcoming_res_by_table[tbl_id].append(summary)
            if res.status == ReservationStatus.CONFIRMED and res.starts_at <= window_end:
                reserved_now_table_ids.add(tbl_id)

    # Load open unexpired QR table sessions
    open_sessions = list(
        (
            await db.execute(
                select(TableSession).where(
                    TableSession.tenant_id == ctx.tenant_id,
                    TableSession.branch_id == ctx.branch_id,
                    TableSession.status == TableSessionStatus.OPEN,
                    TableSession.expires_at > now,
                )
            )
        )
        .scalars()
        .all()
    )
    session_order_counts: dict[UUID, int] = {}
    if open_sessions:
        sids = [s.id for s in open_sessions]
        sc_rows = (
            await db.execute(
                select(Order.table_session_id, func.count(Order.id))
                .where(Order.table_session_id.in_(sids))
                .group_by(Order.table_session_id)
            )
        ).all()
        session_order_counts = {r[0]: int(r[1]) for r in sc_rows}
    session_by_table: dict[UUID, LiveTableSessionSummary] = {
        s.table_id: LiveTableSessionSummary(
            id=s.id,
            opened_at=s.opened_at,
            expires_at=s.expires_at,
            guest_count=s.guest_count,
            order_count=session_order_counts.get(s.id, 0),
        )
        for s in open_sessions
    }

    status_counts: dict[str, int] = {s.value: 0 for s in LiveTableStatus}
    table_states: list[LiveTableStateResponse] = []
    for tbl in tables:
        matched = list(orders_by_table_id.get(tbl.id, []))
        if not matched:
            matched.extend(orders_by_label.get(tbl.table_number.strip().lower(), []))
        active_res = seated_res_by_table.get(tbl.id)
        upcoming_list = upcoming_res_by_table.get(tbl.id, [])
        active_sess = session_by_table.get(tbl.id)
        live_status = _derive_live_status(
            tbl,
            matched,
            has_seated_reservation=active_res is not None,
            has_upcoming_reservation=tbl.id in reserved_now_table_ids,
            has_open_session=active_sess is not None,
        )
        status_counts[live_status.value] = status_counts.get(live_status.value, 0) + 1
        table_states.append(
            LiveTableStateResponse(
                table_id=tbl.id,
                floor_id=tbl.floor_id,
                section_id=tbl.section_id,
                table_number=tbl.table_number,
                capacity=tbl.capacity,
                shape=tbl.shape,
                is_active=tbl.is_active,
                operational_status_override=tbl.operational_status_override,
                live_status=live_status,
                active_orders=[
                    LiveTableOrderSummary(
                        id=o.id,
                        order_number=o.order_number,
                        status=o.status,
                        payment_status=o.payment_status,
                        total_amount=o.total_amount,
                        currency_code=o.currency_code,
                        item_count=item_counts.get(o.id, 0),
                        version=o.version,
                        served_at=o.served_at,
                        paid_at=o.paid_at,
                        customer_notes=o.customer_notes,
                        table_label=o.table_label,
                        created_at=o.created_at,
                        status_updated_at=o.status_updated_at,
                    )
                    for o in matched
                ],
                active_reservation=active_res,
                upcoming_reservations=upcoming_list,
                active_session=active_sess,
            )
        )

    return LiveFloorPlanResponse(
        branch_id=ctx.branch_id,
        tenant_id=ctx.tenant_id,
        published_version=version_summary,
        layout=layout,
        tables=table_states,
        status_counts=status_counts,
        generated_at=now,
    )


async def update_table_operational_status(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    table_id: UUID,
    action: TableStatusAction,
) -> LiveTableStateResponse:
    assert ctx.branch_id is not None
    table = await _get_table_or_404(
        db, tenant_id=ctx.tenant_id, branch_id=ctx.branch_id, table_id=table_id
    )
    if table.archived_at is not None:
        raise BadRequestError("Cannot update status of an archived table", code="table_archived")

    now = datetime.now(UTC)

    # Guard incompatible manual status changes against live reservations/sessions/orders.
    if action in (TableStatusAction.AVAILABLE, TableStatusAction.UNAVAILABLE):
        seated_res = (
            await db.execute(
                select(Reservation.id)
                .join(
                    ReservationTable,
                    (ReservationTable.reservation_id == Reservation.id)
                    & (ReservationTable.tenant_id == Reservation.tenant_id)
                    & (ReservationTable.branch_id == Reservation.branch_id),
                )
                .where(
                    Reservation.tenant_id == ctx.tenant_id,
                    Reservation.branch_id == ctx.branch_id,
                    ReservationTable.table_id == table.id,
                    Reservation.status == ReservationStatus.SEATED,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if seated_res is not None:
            raise ConflictError(
                f"Table {table.table_number} has a seated reservation. Complete it first.",
                code="table_status_conflict",
            )

        open_session = (
            await db.execute(
                select(TableSession.id)
                .where(
                    TableSession.tenant_id == ctx.tenant_id,
                    TableSession.branch_id == ctx.branch_id,
                    TableSession.table_id == table.id,
                    TableSession.status == TableSessionStatus.OPEN,
                    TableSession.expires_at > now,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if open_session is not None:
            raise ConflictError(
                f"Table {table.table_number} has an active QR session. Close the session first.",
                code="table_status_conflict",
            )

        active_order = (
            await db.execute(
                select(Order.id)
                .where(
                    Order.tenant_id == ctx.tenant_id,
                    Order.branch_id == ctx.branch_id,
                    Order.order_type == OrderType.DINE_IN,
                    Order.table_id == table.id,
                    or_(
                        Order.status.in_(_ACTIVE_DINE_IN_ORDER_STATUSES),
                        (Order.status == OrderStatus.COMPLETED)
                        & (Order.payment_status != PaymentStatus.PAID),
                    ),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if active_order is not None:
            raise ConflictError(
                f"Table {table.table_number} has active or unpaid dine-in orders.",
                code="table_status_conflict",
            )

    if action == TableStatusAction.UNAVAILABLE:
        upcoming_confirmed = (
            await db.execute(
                select(Reservation.reference_code)
                .join(
                    ReservationTable,
                    (ReservationTable.reservation_id == Reservation.id)
                    & (ReservationTable.tenant_id == Reservation.tenant_id)
                    & (ReservationTable.branch_id == Reservation.branch_id),
                )
                .where(
                    Reservation.tenant_id == ctx.tenant_id,
                    Reservation.branch_id == ctx.branch_id,
                    ReservationTable.table_id == table.id,
                    Reservation.status == ReservationStatus.CONFIRMED,
                    Reservation.ends_at > now,
                    Reservation.starts_at <= now + timedelta(minutes=60),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if upcoming_confirmed is not None:
            raise ConflictError(
                f"Table {table.table_number} is reserved shortly ({upcoming_confirmed}). "
                "Reassign or cancel the reservation first.",
                code="table_status_conflict",
            )

    if action == TableStatusAction.AVAILABLE:
        table.operational_status_override = None
    elif action == TableStatusAction.OCCUPIED:
        table.operational_status_override = TableOperationalOverride.OCCUPIED
    elif action == TableStatusAction.CLEANING:
        table.operational_status_override = TableOperationalOverride.CLEANING
    else:
        table.operational_status_override = TableOperationalOverride.UNAVAILABLE

    table.operational_status_updated_at = now
    table.operational_status_updated_by_user_id = ctx.user.id
    await db.commit()
    await db.refresh(table)

    # Re-fetch live status for this table using full derivation
    live_plan = await get_live_floor_plan(db, ctx=ctx)
    state = next((t for t in live_plan.tables if t.table_id == table.id), None)
    if state is None:
        raise NotFoundError("Table state unavailable", code="table_not_found")

    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="floor_plan.table_updated",
        data={
            "table_id": str(state.table_id),
            "table_number": state.table_number,
            "live_status": state.live_status.value,
            "operational_status_override": (
                state.operational_status_override.value
                if state.operational_status_override
                else None
            ),
            "updated_by_user_id": str(ctx.user.id),
        },
    )
    return state
