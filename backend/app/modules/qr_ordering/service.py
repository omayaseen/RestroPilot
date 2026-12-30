import hashlib
import secrets
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    GoneError,
    NotFoundError,
)
from app.core.realtime import realtime_broker
from app.modules.floor_plans.models import DiningSection, DiningTable, Floor
from app.modules.identity.models import User
from app.modules.orders.models import Order, OrderItem
from app.modules.qr_ordering.models import TableQrCode, TableSession, TableSessionStatus
from app.modules.qr_ordering.schemas import (
    OpenTableSessionRequest,
    PublicQrContextResponse,
    PublicQrSessionResponse,
    QrCodeResponse,
    QrTableOverviewItem,
    SessionOrderSummary,
    TableSessionResponse,
)
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.strip().encode("utf-8")).hexdigest()


def _generate_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(24)
    return raw, _hash_token(raw)


def _session_ttl_minutes(branch: Branch) -> int:
    cfg = branch.branch_config or {}
    try:
        val = int(cfg.get("qr_session_ttl_minutes", 360))
    except (TypeError, ValueError):
        return 360
    return max(30, min(1440, val))


def _currency_for_branch(branch: Branch) -> str:
    cfg = branch.branch_config or {}
    return str(cfg.get("currency_code") or "USD").strip().upper()[:3] or "USD"


def _to_qr_response(qr: TableQrCode) -> QrCodeResponse:
    return QrCodeResponse(
        id=qr.id,
        table_id=qr.table_id,
        token=qr.token,
        scan_path=f"/dine/{qr.token}",
        is_active=qr.is_active,
        created_at=qr.created_at,
        revoked_at=qr.revoked_at,
        last_scanned_at=qr.last_scanned_at,
    )


async def _hydrate_sessions(
    db: AsyncSession, sessions: list[TableSession]
) -> list[TableSessionResponse]:
    if not sessions:
        return []
    session_ids = [s.id for s in sessions]
    orders = list(
        (
            await db.execute(
                select(Order)
                .where(Order.table_session_id.in_(session_ids))
                .order_by(Order.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    item_counts: dict[UUID, int] = {}
    if orders:
        oids = [o.id for o in orders]
        rows = (
            await db.execute(
                select(OrderItem.order_id, func.coalesce(func.sum(OrderItem.quantity), 0))
                .where(OrderItem.order_id.in_(oids))
                .group_by(OrderItem.order_id)
            )
        ).all()
        item_counts = {r[0]: int(r[1]) for r in rows}

    orders_by_session: dict[UUID, list[SessionOrderSummary]] = defaultdict(list)
    totals_by_session: dict[UUID, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for o in orders:
        assert o.table_session_id is not None
        orders_by_session[o.table_session_id].append(
            SessionOrderSummary(
                id=o.id,
                order_number=o.order_number,
                status=o.status,
                payment_status=o.payment_status,
                total_amount=o.total_amount,
                currency_code=o.currency_code,
                item_count=item_counts.get(o.id, 0),
                created_at=o.created_at,
            )
        )
        totals_by_session[o.table_session_id] += o.total_amount

    return [
        TableSessionResponse(
            id=s.id,
            tenant_id=s.tenant_id,
            branch_id=s.branch_id,
            table_id=s.table_id,
            table_number_snapshot=s.table_number_snapshot,
            qr_code_id=s.qr_code_id,
            reservation_id=s.reservation_id,
            status=s.status,
            guest_count=s.guest_count,
            opened_at=s.opened_at,
            expires_at=s.expires_at,
            closed_at=s.closed_at,
            notes=s.notes,
            order_count=len(orders_by_session.get(s.id, [])),
            total_amount=totals_by_session[s.id].quantize(Decimal("0.01")),
            orders=orders_by_session.get(s.id, []),
        )
        for s in sessions
    ]


async def _hydrate_one_session(db: AsyncSession, session: TableSession) -> TableSessionResponse:
    return (await _hydrate_sessions(db, [session]))[0]


# ---------------------------------------------------------------------------
# Staff QR Code & Session Management
# ---------------------------------------------------------------------------


async def list_branch_qr_tables(
    db: AsyncSession, *, ctx: TenantContext
) -> list[QrTableOverviewItem]:
    assert ctx.branch_id is not None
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
    floors = {
        f.id: f
        for f in (
            await db.execute(
                select(Floor).where(
                    Floor.tenant_id == ctx.tenant_id, Floor.branch_id == ctx.branch_id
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
                    DiningSection.tenant_id == ctx.tenant_id,
                    DiningSection.branch_id == ctx.branch_id,
                )
            )
        )
        .scalars()
        .all()
    }
    qrs = {
        q.table_id: q
        for q in (
            await db.execute(
                select(TableQrCode).where(
                    TableQrCode.tenant_id == ctx.tenant_id,
                    TableQrCode.branch_id == ctx.branch_id,
                    TableQrCode.is_active.is_(True),
                    TableQrCode.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    }
    now = datetime.now(UTC)
    open_sessions_raw = list(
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
    hydrated_sessions = await _hydrate_sessions(db, open_sessions_raw)
    sessions_by_table = {s.table_id: s for s in hydrated_sessions}

    result: list[QrTableOverviewItem] = []
    for tbl in tables:
        fl = floors.get(tbl.floor_id)
        sec = sections.get(tbl.section_id) if tbl.section_id else None
        qr = qrs.get(tbl.id)
        result.append(
            QrTableOverviewItem(
                table_id=tbl.id,
                table_number=tbl.table_number,
                capacity=tbl.capacity,
                floor_id=tbl.floor_id,
                floor_name=fl.name if fl else "Main",
                section_name=sec.name if sec else None,
                is_active=tbl.is_active,
                active_qr=_to_qr_response(qr) if qr else None,
                open_session=sessions_by_table.get(tbl.id),
            )
        )
    return result


async def generate_table_qr(
    db: AsyncSession, *, ctx: TenantContext, table_id: UUID
) -> QrCodeResponse:
    assert ctx.branch_id is not None
    table = (
        await db.execute(
            select(DiningTable)
            .where(
                DiningTable.id == table_id,
                DiningTable.tenant_id == ctx.tenant_id,
                DiningTable.branch_id == ctx.branch_id,
                DiningTable.archived_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if table is None:
        raise NotFoundError("Active table not found in this branch", code="table_not_found")
    if not table.is_active:
        raise BadRequestError("Cannot generate QR for an inactive table", code="table_inactive")

    now = datetime.now(UTC)
    existing_qrs = (
        (
            await db.execute(
                select(TableQrCode).where(
                    TableQrCode.tenant_id == ctx.tenant_id,
                    TableQrCode.branch_id == ctx.branch_id,
                    TableQrCode.table_id == table.id,
                    TableQrCode.is_active.is_(True),
                    TableQrCode.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for old_qr in existing_qrs:
        old_qr.is_active = False
        old_qr.revoked_at = now
        old_qr.revoked_by_user_id = ctx.user.id
    await db.flush()

    raw_token, token_hash = _generate_token()
    qr = TableQrCode(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        table_id=table.id,
        token=raw_token,
        token_hash=token_hash,
        is_active=True,
        created_by_user_id=ctx.user.id,
    )
    db.add(qr)
    await db.commit()
    await db.refresh(qr)
    return _to_qr_response(qr)


async def revoke_table_qr(
    db: AsyncSession, *, ctx: TenantContext, table_id: UUID
) -> QrCodeResponse:
    assert ctx.branch_id is not None
    active_qr = (
        await db.execute(
            select(TableQrCode)
            .where(
                TableQrCode.tenant_id == ctx.tenant_id,
                TableQrCode.branch_id == ctx.branch_id,
                TableQrCode.table_id == table_id,
                TableQrCode.is_active.is_(True),
                TableQrCode.revoked_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if active_qr is None:
        raise NotFoundError("No active QR code found for this table", code="qr_code_not_found")

    active_qr.is_active = False
    active_qr.revoked_at = datetime.now(UTC)
    active_qr.revoked_by_user_id = ctx.user.id
    await db.commit()
    await db.refresh(active_qr)
    return _to_qr_response(active_qr)


async def list_branch_sessions(
    db: AsyncSession, *, ctx: TenantContext, include_closed: bool = False
) -> list[TableSessionResponse]:
    assert ctx.branch_id is not None
    stmt = select(TableSession).where(
        TableSession.tenant_id == ctx.tenant_id,
        TableSession.branch_id == ctx.branch_id,
    )
    if not include_closed:
        stmt = stmt.where(TableSession.status == TableSessionStatus.OPEN)
    stmt = stmt.order_by(TableSession.opened_at.desc()).limit(100)
    rows = list((await db.execute(stmt)).scalars().all())
    return await _hydrate_sessions(db, rows)


async def staff_open_table_session(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    table_id: UUID,
    payload: OpenTableSessionRequest,
) -> TableSessionResponse:
    assert ctx.branch_id is not None
    assert ctx.branch is not None
    table = (
        await db.execute(
            select(DiningTable)
            .where(
                DiningTable.id == table_id,
                DiningTable.tenant_id == ctx.tenant_id,
                DiningTable.branch_id == ctx.branch_id,
                DiningTable.archived_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if table is None:
        raise NotFoundError("Table not found in this branch", code="table_not_found")
    if not table.is_active:
        raise BadRequestError("Cannot open a session on an inactive table", code="table_inactive")

    now = datetime.now(UTC)
    existing = (
        await db.execute(
            select(TableSession)
            .where(
                TableSession.tenant_id == ctx.tenant_id,
                TableSession.branch_id == ctx.branch_id,
                TableSession.table_id == table.id,
                TableSession.status == TableSessionStatus.OPEN,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.expires_at > now:
            raise ConflictError(
                f"Table {table.table_number} already has an active open session",
                code="table_session_already_open",
            )
        existing.status = TableSessionStatus.CLOSED
        existing.closed_at = now
        await db.flush()

    active_qr = (
        await db.execute(
            select(TableQrCode).where(
                TableQrCode.tenant_id == ctx.tenant_id,
                TableQrCode.branch_id == ctx.branch_id,
                TableQrCode.table_id == table.id,
                TableQrCode.is_active.is_(True),
                TableQrCode.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()

    raw_sess_token, sess_hash = _generate_token()
    session = TableSession(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        table_id=table.id,
        table_number_snapshot=table.table_number,
        qr_code_id=active_qr.id if active_qr else None,
        reservation_id=payload.reservation_id,
        session_token=raw_sess_token,
        session_token_hash=sess_hash,
        status=TableSessionStatus.OPEN,
        guest_count=payload.guest_count,
        opened_by_user_id=ctx.user.id,
        opened_at=now,
        expires_at=now + timedelta(minutes=_session_ttl_minutes(ctx.branch)),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    hydrated = await _hydrate_one_session(db, session)

    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="qr_session.opened",
        data={
            "session_id": str(hydrated.id),
            "table_id": str(table.id),
            "table_number": table.table_number,
        },
    )
    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="floor_plan.table_updated",
        data={
            "table_id": str(table.id),
            "table_number": table.table_number,
            "live_status": "occupied",
        },
    )
    return hydrated


async def staff_close_table_session(
    db: AsyncSession, *, ctx: TenantContext, session_id: UUID
) -> TableSessionResponse:
    assert ctx.branch_id is not None
    session = (
        await db.execute(
            select(TableSession)
            .where(
                TableSession.id == session_id,
                TableSession.tenant_id == ctx.tenant_id,
                TableSession.branch_id == ctx.branch_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if session is None:
        raise NotFoundError("Table session not found in this branch", code="session_not_found")
    if session.status == TableSessionStatus.CLOSED:
        return await _hydrate_one_session(db, session)

    now = datetime.now(UTC)
    session.status = TableSessionStatus.CLOSED
    session.closed_at = now
    session.closed_by_user_id = ctx.user.id
    await db.commit()
    await db.refresh(session)
    hydrated = await _hydrate_one_session(db, session)

    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="qr_session.closed",
        data={
            "session_id": str(hydrated.id),
            "table_id": str(session.table_id),
            "table_number": session.table_number_snapshot,
        },
    )
    await realtime_broker.broadcast_branch_event(
        tenant_id=ctx.tenant_id,
        branch_id=ctx.branch_id,
        event="floor_plan.table_updated",
        data={
            "table_id": str(session.table_id),
            "table_number": session.table_number_snapshot,
        },
    )
    return hydrated


# ---------------------------------------------------------------------------
# Public QR Resolution & Table Session Flows
# ---------------------------------------------------------------------------


async def _resolve_valid_qr(
    db: AsyncSession, qr_token: str
) -> tuple[TableQrCode, DiningTable, Branch, Brand, Floor | None, DiningSection | None]:
    token_hash = _hash_token(qr_token)
    qr = (
        await db.execute(select(TableQrCode).where(TableQrCode.token_hash == token_hash))
    ).scalar_one_or_none()
    if qr is None:
        raise NotFoundError("QR code not found or invalid", code="qr_code_not_found")
    if not qr.is_active or qr.revoked_at is not None:
        raise GoneError(
            "This table QR code has been revoked. Please ask staff for the current QR code.",
            code="qr_code_revoked",
        )

    table = await db.get(DiningTable, qr.table_id)
    if (
        table is None
        or table.archived_at is not None
        or not table.is_active
        or table.tenant_id != qr.tenant_id
        or table.branch_id != qr.branch_id
    ):
        raise GoneError("This dining table is no longer available", code="table_unavailable")

    row = (
        await db.execute(
            select(Branch, Brand, Tenant)
            .join(Brand, (Brand.id == Branch.brand_id) & (Brand.tenant_id == Branch.tenant_id))
            .join(Tenant, Tenant.id == Branch.tenant_id)
            .where(
                Branch.id == qr.branch_id,
                Branch.tenant_id == qr.tenant_id,
                Branch.is_active.is_(True),
                Brand.is_active.is_(True),
                Tenant.status == TenantStatus.ACTIVE,
            )
        )
    ).one_or_none()
    if row is None:
        raise BadRequestError(
            "This restaurant branch is currently unavailable",
            code="branch_unavailable",
        )
    branch, brand, _tenant = row
    floor = await db.get(Floor, table.floor_id)
    section = await db.get(DiningSection, table.section_id) if table.section_id else None
    return qr, table, branch, brand, floor, section


async def get_public_qr_context(db: AsyncSession, qr_token: str) -> PublicQrContextResponse:
    qr, table, branch, brand, floor, section = await _resolve_valid_qr(db, qr_token)
    now = datetime.now(UTC)
    qr.last_scanned_at = now
    await db.commit()

    open_sess = (
        await db.execute(
            select(TableSession).where(
                TableSession.tenant_id == branch.tenant_id,
                TableSession.branch_id == branch.id,
                TableSession.table_id == table.id,
                TableSession.status == TableSessionStatus.OPEN,
                TableSession.expires_at > now,
            )
        )
    ).scalar_one_or_none()

    order_count = 0
    if open_sess is not None:
        order_count = int(
            (
                await db.execute(
                    select(func.count(Order.id)).where(Order.table_session_id == open_sess.id)
                )
            ).scalar_one()
        )

    return PublicQrContextResponse(
        qr_code_id=qr.id,
        qr_token=qr.token,
        brand_id=brand.id,
        brand_name=brand.name,
        brand_slug=brand.slug,
        brand_logo_url=brand.logo_url,
        branch_id=branch.id,
        branch_name=branch.name,
        branch_code=branch.code,
        currency_code=_currency_for_branch(branch),
        is_ordering_enabled=branch.is_ordering_enabled,
        supports_dine_in=branch.supports_dine_in,
        table_id=table.id,
        table_number=table.table_number,
        capacity=table.capacity,
        floor_name=floor.name if floor else "Main",
        section_name=section.name if section else None,
        open_session_id=open_sess.id if open_sess else None,
        open_session_order_count=order_count,
    )


async def open_or_join_public_qr_session(
    db: AsyncSession,
    *,
    qr_token: str,
    current_user: User | None = None,
) -> PublicQrSessionResponse:
    qr, table, branch, brand, _floor, _section = await _resolve_valid_qr(db, qr_token)
    if not branch.is_ordering_enabled or not branch.supports_dine_in:
        raise BadRequestError(
            "Dine-in QR ordering is currently disabled for this branch",
            code="qr_ordering_disabled",
        )

    # Lock table row to prevent duplicate open sessions
    await db.execute(select(DiningTable.id).where(DiningTable.id == table.id).with_for_update())

    now = datetime.now(UTC)
    existing = (
        await db.execute(
            select(TableSession)
            .where(
                TableSession.tenant_id == branch.tenant_id,
                TableSession.branch_id == branch.id,
                TableSession.table_id == table.id,
                TableSession.status == TableSessionStatus.OPEN,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    created_new = False
    if existing is not None:
        if existing.expires_at > now:
            session = existing
            if session.qr_code_id is None:
                session.qr_code_id = qr.id
                await db.commit()
                await db.refresh(session)
        else:
            existing.status = TableSessionStatus.CLOSED
            existing.closed_at = now
            await db.flush()
            existing = None

    if existing is None:
        raw_sess_token, sess_hash = _generate_token()
        session = TableSession(
            tenant_id=branch.tenant_id,
            branch_id=branch.id,
            table_id=table.id,
            table_number_snapshot=table.table_number,
            qr_code_id=qr.id,
            session_token=raw_sess_token,
            session_token_hash=sess_hash,
            status=TableSessionStatus.OPEN,
            opened_by_user_id=current_user.id if current_user else None,
            opened_at=now,
            expires_at=now + timedelta(minutes=_session_ttl_minutes(branch)),
        )
        db.add(session)
        created_new = True
        await db.commit()
        await db.refresh(session)

    hydrated = await _hydrate_one_session(db, session)
    if created_new:
        await realtime_broker.broadcast_branch_event(
            tenant_id=branch.tenant_id,
            branch_id=branch.id,
            event="qr_session.opened",
            data={
                "session_id": str(hydrated.id),
                "table_id": str(table.id),
                "table_number": table.table_number,
                "via_qr": True,
            },
        )
        await realtime_broker.broadcast_branch_event(
            tenant_id=branch.tenant_id,
            branch_id=branch.id,
            event="floor_plan.table_updated",
            data={
                "table_id": str(table.id),
                "table_number": table.table_number,
                "live_status": "occupied",
            },
        )

    return PublicQrSessionResponse(
        session_token=session.session_token,
        session=hydrated,
        brand_slug=brand.slug,
        brand_name=brand.name,
        branch_id=branch.id,
        branch_name=branch.name,
        currency_code=_currency_for_branch(branch),
        table_id=table.id,
        table_number=table.table_number,
    )


async def get_public_qr_session(db: AsyncSession, session_token: str) -> PublicQrSessionResponse:
    sess_hash = _hash_token(session_token)
    session = (
        await db.execute(select(TableSession).where(TableSession.session_token_hash == sess_hash))
    ).scalar_one_or_none()
    if session is None:
        raise NotFoundError("Table session not found", code="qr_session_invalid")

    now = datetime.now(UTC)
    if session.status != TableSessionStatus.OPEN:
        raise GoneError(
            "This table session has been closed. Please scan the table QR again.",
            code="qr_session_closed",
        )
    if session.expires_at <= now:
        session.status = TableSessionStatus.CLOSED
        session.closed_at = now
        await db.commit()
        raise GoneError(
            "This table session has expired. Please scan the table QR again.",
            code="qr_session_expired",
        )
    if session.qr_code_id is not None:
        qr = await db.get(TableQrCode, session.qr_code_id)
        if qr is None or not qr.is_active or qr.revoked_at is not None:
            raise GoneError(
                "The QR code for this session has been revoked.",
                code="qr_code_revoked",
            )

    branch = await db.get(Branch, session.branch_id)
    brand = await db.get(Brand, branch.brand_id) if branch else None
    if branch is None or brand is None:
        raise NotFoundError("Branch not found", code="branch_not_found")

    hydrated = await _hydrate_one_session(db, session)
    return PublicQrSessionResponse(
        session_token=session.session_token,
        session=hydrated,
        brand_slug=brand.slug,
        brand_name=brand.name,
        branch_id=branch.id,
        branch_name=branch.name,
        currency_code=_currency_for_branch(branch),
        table_id=session.table_id,
        table_number=session.table_number_snapshot,
    )
