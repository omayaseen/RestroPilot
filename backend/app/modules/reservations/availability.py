from datetime import UTC, date, datetime, time, timedelta
from itertools import combinations
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.floor_plans.models import DiningSection, DiningTable, Floor
from app.modules.reservations.models import Reservation, ReservationStatus, ReservationTable
from app.modules.reservations.schemas import (
    AvailabilitySlotResponse,
    BranchReservationConfig,
    ReservationAvailabilityResponse,
    TableCombinationOption,
    TableOptionSummary,
)
from app.modules.tenants.models import Branch

BLOCKING_RESERVATION_STATUSES = (
    ReservationStatus.PENDING,
    ReservationStatus.CONFIRMED,
    ReservationStatus.SEATED,
)

WEEKDAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _safe_int(raw: object, default: int, *, minimum: int, maximum: int) -> int:
    try:
        val = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, val))


def extract_reservation_config(branch: Branch) -> BranchReservationConfig:
    cfg = branch.branch_config or {}
    return BranchReservationConfig(
        duration_minutes=_safe_int(
            cfg.get("reservation_duration_minutes"), 90, minimum=15, maximum=480
        ),
        buffer_minutes=_safe_int(cfg.get("reservation_buffer_minutes"), 15, minimum=0, maximum=120),
        slot_interval_minutes=_safe_int(
            cfg.get("reservation_slot_interval_minutes"), 30, minimum=15, maximum=120
        ),
        max_party_size=_safe_int(cfg.get("reservation_max_party_size"), 20, minimum=1, maximum=100),
        advance_days=_safe_int(cfg.get("reservation_advance_days"), 60, minimum=1, maximum=365),
        auto_confirm=bool(cfg.get("reservation_auto_confirm", False)),
        upcoming_window_minutes=_safe_int(
            cfg.get("reservation_upcoming_window_minutes"), 120, minimum=15, maximum=720
        ),
    )


def resolve_branch_tz(branch: Branch) -> ZoneInfo:
    try:
        return ZoneInfo(branch.timezone or "UTC")
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def parse_hhmm(value: str) -> time:
    hh, mm = value.split(":", 1)
    return time(int(hh), int(mm))


def get_day_hours(branch: Branch, target_date: date) -> tuple[time, time] | None:
    """Return (open_time, close_time) for `target_date` or None if closed.

    When `branch.operating_hours` is empty `{}`, defaults to 09:00-22:00 so newly
    onboarded branches accept bookings cleanly until hours are explicitly configured.
    When `operating_hours` is configured, closed days strictly return None.
    """
    hours_map = branch.operating_hours or {}
    if not hours_map:
        return time(9, 0), time(22, 0)

    weekday_key = WEEKDAY_NAMES[target_date.weekday()]
    day_entry = hours_map.get(weekday_key)
    if not isinstance(day_entry, dict) or not day_entry.get("is_open"):
        return None
    open_raw = day_entry.get("open_time")
    close_raw = day_entry.get("close_time")
    if not open_raw or not close_raw:
        return None
    try:
        open_t = parse_hhmm(str(open_raw))
        close_t = parse_hhmm(str(close_raw))
    except (ValueError, TypeError):
        return None
    if open_t >= close_t:
        return None
    return open_t, close_t


async def load_active_branch_tables(
    db: AsyncSession, *, tenant_id: UUID, branch_id: UUID
) -> tuple[list[DiningTable], dict[UUID, Floor], dict[UUID, DiningSection]]:
    tables = list(
        (
            await db.execute(
                select(DiningTable)
                .where(
                    DiningTable.tenant_id == tenant_id,
                    DiningTable.branch_id == branch_id,
                    DiningTable.archived_at.is_(None),
                    DiningTable.is_active.is_(True),
                )
                .order_by(DiningTable.capacity.asc(), DiningTable.table_number.asc())
            )
        )
        .scalars()
        .all()
    )
    floors = {
        f.id: f
        for f in (
            await db.execute(
                select(Floor).where(
                    Floor.tenant_id == tenant_id,
                    Floor.branch_id == branch_id,
                    Floor.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    }
    sections = {
        s.id: s
        for s in (
            await db.execute(
                select(DiningSection).where(
                    DiningSection.tenant_id == tenant_id,
                    DiningSection.branch_id == branch_id,
                    DiningSection.archived_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    }
    return tables, floors, sections


async def find_blocking_table_ids(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    branch_id: UUID,
    slot_start: datetime,
    slot_end: datetime,
    buffer_minutes: int,
    exclude_reservation_id: UUID | None = None,
) -> set[UUID]:
    buf = timedelta(minutes=buffer_minutes)
    window_start = slot_start - buf
    window_end = slot_end + buf

    stmt = (
        select(ReservationTable.table_id)
        .join(
            Reservation,
            (Reservation.id == ReservationTable.reservation_id)
            & (Reservation.tenant_id == ReservationTable.tenant_id)
            & (Reservation.branch_id == ReservationTable.branch_id),
        )
        .where(
            Reservation.tenant_id == tenant_id,
            Reservation.branch_id == branch_id,
            Reservation.status.in_(BLOCKING_RESERVATION_STATUSES),
            Reservation.starts_at < window_end,
            Reservation.ends_at > window_start,
        )
    )
    if exclude_reservation_id is not None:
        stmt = stmt.where(Reservation.id != exclude_reservation_id)

    return set((await db.execute(stmt)).scalars().all())


def _table_summary(
    t: DiningTable,
    floors_by_id: dict[UUID, Floor],
    sections_by_id: dict[UUID, DiningSection],
) -> TableOptionSummary:
    floor = floors_by_id.get(t.floor_id)
    section = sections_by_id.get(t.section_id) if t.section_id else None
    return TableOptionSummary(
        table_id=t.id,
        table_number=t.table_number,
        capacity=t.capacity,
        floor_id=t.floor_id,
        floor_name=floor.name if floor else "Main",
        section_id=t.section_id,
        section_name=section.name if section else None,
    )


def _to_combo_option(
    group: tuple[DiningTable, ...] | list[DiningTable],
    scope: str,
    floors_by_id: dict[UUID, Floor],
    sections_by_id: dict[UUID, DiningSection],
) -> TableCombinationOption:
    ordered = sorted(group, key=lambda t: (t.table_number.lower(), t.capacity))
    return TableCombinationOption(
        table_ids=[t.id for t in ordered],
        table_numbers=[t.table_number for t in ordered],
        total_capacity=sum(t.capacity for t in ordered),
        tables=[_table_summary(t, floors_by_id, sections_by_id) for t in ordered],
        scope=scope,
    )


def find_table_combinations(
    free_tables: list[DiningTable],
    party_size: int,
    floors_by_id: dict[UUID, Floor],
    sections_by_id: dict[UUID, DiningSection],
    *,
    max_options: int = 3,
) -> list[TableCombinationOption]:
    """Return up to `max_options` minimal-waste single or combined table choices."""
    if not free_tables:
        return []

    results: list[TableCombinationOption] = []
    seen_sets: set[frozenset[UUID]] = set()

    # 1. Prefer single table with smallest waste
    singles = sorted(
        (t for t in free_tables if t.capacity >= party_size),
        key=lambda t: (t.capacity - party_size, t.table_number.lower()),
    )
    for tbl in singles:
        key = frozenset((tbl.id,))
        seen_sets.add(key)
        results.append(_to_combo_option((tbl,), "single", floors_by_id, sections_by_id))
        if len(results) >= max_options:
            return results

    # 2. Fall back to multi-table combinations (size 2..4), preferring same section, then floor
    def _collect_from_pool(pool: list[DiningTable], scope: str) -> None:
        if len(pool) < 2 or len(results) >= max_options:
            return
        # Limit search pool size to the largest 10 tables sorted by capacity desc for speed
        capped = sorted(pool, key=lambda t: (-t.capacity, t.table_number.lower()))[:10]
        candidates: list[tuple[int, int, tuple[DiningTable, ...]]] = []
        for size in range(2, min(4, len(capped)) + 1):
            for combo in combinations(capped, size):
                total = sum(t.capacity for t in combo)
                if total >= party_size:
                    key = frozenset(t.id for t in combo)
                    if key not in seen_sets:
                        candidates.append((size, total - party_size, combo))
        candidates.sort(key=lambda item: (item[0], item[1]))
        for _, _, combo in candidates:
            key = frozenset(t.id for t in combo)
            if key in seen_sets:
                continue
            seen_sets.add(key)
            results.append(_to_combo_option(combo, scope, floors_by_id, sections_by_id))
            if len(results) >= max_options:
                return

    by_section: dict[UUID, list[DiningTable]] = {}
    for t in free_tables:
        if t.section_id is not None:
            by_section.setdefault(t.section_id, []).append(t)
    for pool in by_section.values():
        _collect_from_pool(pool, "same_section")

    by_floor: dict[UUID, list[DiningTable]] = {}
    for t in free_tables:
        by_floor.setdefault(t.floor_id, []).append(t)
    for pool in by_floor.values():
        _collect_from_pool(pool, "same_floor")

    _collect_from_pool(free_tables, "multi_floor")
    return results


async def compute_branch_availability(
    db: AsyncSession,
    *,
    branch: Branch,
    reservation_date: date,
    party_size: int,
    duration_minutes: int | None = None,
) -> ReservationAvailabilityResponse:
    cfg = extract_reservation_config(branch)
    effective_duration = duration_minutes or cfg.duration_minutes
    tz = resolve_branch_tz(branch)
    day_hours = get_day_hours(branch, reservation_date)

    if day_hours is None or party_size > cfg.max_party_size:
        return ReservationAvailabilityResponse(
            branch_id=branch.id,
            branch_name=branch.name,
            timezone=str(tz),
            reservation_date=reservation_date,
            party_size=party_size,
            duration_minutes=effective_duration,
            buffer_minutes=cfg.buffer_minutes,
            is_closed=day_hours is None,
            config=cfg,
            slots=[],
        )

    open_t, close_t = day_hours
    open_local = datetime.combine(reservation_date, open_t, tzinfo=tz)
    close_local = datetime.combine(reservation_date, close_t, tzinfo=tz)
    step = timedelta(minutes=cfg.slot_interval_minutes)
    dur = timedelta(minutes=effective_duration)
    now_utc = datetime.now(UTC)

    tables, floors_by_id, sections_by_id = await load_active_branch_tables(
        db, tenant_id=branch.tenant_id, branch_id=branch.id
    )

    slots: list[AvailabilitySlotResponse] = []
    cursor = open_local
    while cursor + dur <= close_local:
        slot_end_local = cursor + dur
        slot_start_utc = cursor.astimezone(UTC)
        slot_end_utc = slot_end_local.astimezone(UTC)

        # Skip slots that have already passed
        if slot_start_utc > now_utc - timedelta(minutes=5):
            blocked = await find_blocking_table_ids(
                db,
                tenant_id=branch.tenant_id,
                branch_id=branch.id,
                slot_start=slot_start_utc,
                slot_end=slot_end_utc,
                buffer_minutes=cfg.buffer_minutes,
            )
            free_tables = [t for t in tables if t.id not in blocked]
            combos = find_table_combinations(free_tables, party_size, floors_by_id, sections_by_id)
            slots.append(
                AvailabilitySlotResponse(
                    start_time=cursor.strftime("%H:%M"),
                    end_time=slot_end_local.strftime("%H:%M"),
                    starts_at=slot_start_utc,
                    ends_at=slot_end_utc,
                    duration_minutes=effective_duration,
                    is_available=len(combos) > 0,
                    combinations=combos,
                )
            )
        cursor += step

    return ReservationAvailabilityResponse(
        branch_id=branch.id,
        branch_name=branch.name,
        timezone=str(tz),
        reservation_date=reservation_date,
        party_size=party_size,
        duration_minutes=effective_duration,
        buffer_minutes=cfg.buffer_minutes,
        is_closed=False,
        config=cfg,
        slots=slots,
    )
