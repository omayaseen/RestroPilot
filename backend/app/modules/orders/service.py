import hashlib
import json
import math
import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    GoneError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.realtime import realtime_broker
from app.modules.floor_plans.models import DiningTable
from app.modules.identity.models import RestaurantRole, User
from app.modules.inventory.service import (
    broadcast_inventory_events,
    check_cart_inventory,
    deduct_inventory_for_order,
    restore_inventory_for_order,
)
from app.modules.menus.schemas import ValidateSelectionRequest
from app.modules.menus.service import validate_branch_item_selection_for_branch
from app.modules.orders.models import (
    Order,
    OrderItem,
    OrderItemOption,
    OrderStatus,
    OrderStatusHistory,
    OrderType,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.orders.schemas import (
    BranchOrderStatsResponse,
    CartIssue,
    CartQuotedLine,
    CartQuotedOption,
    CartQuoteRequest,
    CartQuoteResponse,
    ConfirmPaymentRequest,
    KdsOrdersResponse,
    MarkServedRequest,
    OrderCancelRequest,
    OrderCreateRequest,
    OrderDetailResponse,
    OrderItemOptionResponse,
    OrderItemResponse,
    OrderStatusHistoryEntry,
    OrderSummaryResponse,
    OrderTransitionRequest,
    PaginatedBranchOrdersResponse,
)
from app.modules.orders.transitions import (
    ACTIVE_STATUSES,
    event_name_for_status,
    primary_role,
    validate_staff_transition,
)
from app.modules.payments.models import (
    PaymentProvider,
    PaymentTransaction,
    PaymentTransactionStatus,
)
from app.modules.qr_ordering.models import TableQrCode, TableSession, TableSessionStatus
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus


def _branch_supports_order_type(branch: Branch, order_type: OrderType) -> bool:
    if order_type == OrderType.DINE_IN:
        return branch.supports_dine_in
    if order_type == OrderType.TAKEAWAY:
        return branch.supports_takeaway
    return branch.supports_delivery


def _extract_pricing_config(
    branch: Branch,
) -> tuple[str, Decimal, Decimal, Decimal | None]:
    cfg = branch.branch_config or {}
    currency = str(cfg.get("currency_code") or "USD").strip().upper()[:3] or "USD"

    def _to_dec(raw: object) -> Decimal:
        try:
            val = Decimal(str(raw))
            return val if val >= 0 else Decimal("0.00")
        except (InvalidOperation, TypeError, ValueError):
            return Decimal("0.00")

    tax_rate = _to_dec(cfg.get("tax_rate_percent", 0)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if tax_rate > Decimal("100.00"):
        tax_rate = Decimal("100.00")
    delivery_fee = _to_dec(cfg.get("delivery_fee", 0)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    min_raw = cfg.get("min_order_amount")
    min_order: Decimal | None = None
    if min_raw is not None and str(min_raw).strip() != "":
        min_order = _to_dec(min_raw).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return currency, tax_rate, delivery_fee, min_order


def _compute_totals(
    subtotal: Decimal,
    *,
    order_type: OrderType,
    tax_rate_percent: Decimal,
    delivery_fee_cfg: Decimal,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    tax_amount = (subtotal * tax_rate_percent / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    delivery_fee = delivery_fee_cfg if order_type == OrderType.DELIVERY else Decimal("0.00")
    discount_amount = Decimal("0.00")
    total_amount = (subtotal + tax_amount + delivery_fee - discount_amount).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return tax_amount, delivery_fee, discount_amount, total_amount


def _generate_order_number() -> str:
    date_part = datetime.now(UTC).strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"RP-{date_part}-{suffix}"


def _canonical_fingerprint(payload: OrderCreateRequest) -> str:
    normalized = {
        "branch_id": str(payload.branch_id),
        "order_type": payload.order_type.value,
        "payment_method": payload.payment_method.value if payload.payment_method else None,
        "items": [
            {
                "menu_item_id": str(item.menu_item_id),
                "quantity": item.quantity,
                "selected_option_ids": sorted(str(oid) for oid in item.selected_option_ids),
                "item_notes": item.item_notes.strip() if item.item_notes else None,
            }
            for item in payload.items
        ],
        "dine_in_info": (
            payload.dine_in_info.model_dump(mode="json") if payload.dine_in_info else None
        ),
        "qr_session_token_hash": (
            hashlib.sha256(payload.qr_session_token.encode("utf-8")).hexdigest()
            if payload.qr_session_token
            else None
        ),
        "delivery_address": (
            payload.delivery_address.model_dump(mode="json") if payload.delivery_address else None
        ),
        "pickup_info": payload.pickup_info.model_dump(mode="json") if payload.pickup_info else None,
        "customer_notes": payload.customer_notes.strip() if payload.customer_notes else None,
    }
    raw = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _resolve_payment(
    order_type: OrderType,
    requested: PaymentMethod | None,
) -> tuple[PaymentMethod, PaymentStatus]:
    if requested is None:
        method = (
            PaymentMethod.CASH_ON_DELIVERY
            if order_type == OrderType.DELIVERY
            else PaymentMethod.PAY_AT_COUNTER
        )
    else:
        method = requested

    if method == PaymentMethod.CASH_ON_DELIVERY and order_type != OrderType.DELIVERY:
        raise BadRequestError(
            "Cash on delivery is only available for delivery orders",
            code="invalid_payment_method",
        )

    if method == PaymentMethod.CASH_ON_DELIVERY:
        return method, PaymentStatus.PAY_ON_DELIVERY
    if method == PaymentMethod.PAY_AT_COUNTER:
        return method, PaymentStatus.PAY_AT_COUNTER
    return method, PaymentStatus.PENDING_PAYMENT


def _is_waiter_only(roles: frozenset[RestaurantRole]) -> bool:
    return roles == frozenset({RestaurantRole.WAITER})


async def _load_public_orderable_branch(
    db: AsyncSession, branch_id: UUID
) -> tuple[Branch, Brand, Tenant]:
    stmt = (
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
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise NotFoundError("Branch not found or unavailable", code="branch_not_found")
    return row[0], row[1], row[2]


async def _hydrate_orders_detail(
    db: AsyncSession, orders: list[Order]
) -> list[OrderDetailResponse]:
    if not orders:
        return []

    order_ids = [o.id for o in orders]
    items = list(
        (
            await db.execute(
                select(OrderItem)
                .where(OrderItem.order_id.in_(order_ids))
                .order_by(OrderItem.created_at.asc(), OrderItem.id.asc())
            )
        )
        .scalars()
        .all()
    )

    items_by_order: dict[UUID, list[OrderItem]] = defaultdict(list)
    item_ids: list[UUID] = []
    for item in items:
        items_by_order[item.order_id].append(item)
        item_ids.append(item.id)

    options_by_item: dict[UUID, list[OrderItemOptionResponse]] = defaultdict(list)
    if item_ids:
        for opt in (
            (
                await db.execute(
                    select(OrderItemOption)
                    .where(OrderItemOption.order_item_id.in_(item_ids))
                    .order_by(OrderItemOption.created_at.asc(), OrderItemOption.id.asc())
                )
            )
            .scalars()
            .all()
        ):
            options_by_item[opt.order_item_id].append(
                OrderItemOptionResponse(
                    id=opt.id,
                    menu_option_id=opt.menu_option_id,
                    group_name_snapshot=opt.group_name_snapshot,
                    group_type_snapshot=opt.group_type_snapshot,
                    option_name_snapshot=opt.option_name_snapshot,
                    price_adjustment_snapshot=opt.price_adjustment_snapshot,
                )
            )

    history_by_order: dict[UUID, list[OrderStatusHistoryEntry]] = defaultdict(list)
    for h in (
        (
            await db.execute(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id.in_(order_ids))
                .order_by(OrderStatusHistory.created_at.asc(), OrderStatusHistory.id.asc())
            )
        )
        .scalars()
        .all()
    ):
        history_by_order[h.order_id].append(
            OrderStatusHistoryEntry(
                id=h.id,
                from_status=h.from_status,
                to_status=h.to_status,
                changed_by_user_id=h.changed_by_user_id,
                changed_by_name_snapshot=h.changed_by_name_snapshot,
                changed_by_role=h.changed_by_role,
                note=h.note,
                created_at=h.created_at,
            )
        )

    results: list[OrderDetailResponse] = []
    for order in orders:
        o_items = items_by_order.get(order.id, [])
        item_count = sum(i.quantity for i in o_items)
        results.append(
            OrderDetailResponse(
                id=order.id,
                order_number=order.order_number,
                tenant_id=order.tenant_id,
                brand_id=order.brand_id,
                branch_id=order.branch_id,
                customer_user_id=order.customer_user_id,
                brand_name_snapshot=order.brand_name_snapshot,
                branch_name_snapshot=order.branch_name_snapshot,
                branch_code_snapshot=order.branch_code_snapshot,
                order_type=order.order_type,
                status=order.status,
                version=order.version,
                status_updated_at=order.status_updated_at,
                payment_method=order.payment_method,
                payment_status=order.payment_status,
                paid_at=order.paid_at,
                served_at=order.served_at,
                currency_code=order.currency_code,
                subtotal=order.subtotal,
                tax_rate_percent=order.tax_rate_percent,
                tax_amount=order.tax_amount,
                delivery_fee=order.delivery_fee,
                discount_amount=order.discount_amount,
                total_amount=order.total_amount,
                item_count=item_count,
                table_id=order.table_id,
                table_label=order.table_label,
                table_session_id=order.table_session_id,
                is_guest_order=bool(order.is_guest_order),
                guest_name=order.guest_name,
                dine_in_info=dict(order.dine_in_info or {}),
                delivery_address=dict(order.delivery_address or {}),
                pickup_info=dict(order.pickup_info or {}),
                customer_notes=order.customer_notes,
                created_at=order.created_at,
                updated_at=order.updated_at,
                items=[
                    OrderItemResponse(
                        id=i.id,
                        menu_item_id=i.menu_item_id,
                        item_name_snapshot=i.item_name_snapshot,
                        item_description_snapshot=i.item_description_snapshot,
                        item_version_snapshot=i.item_version_snapshot,
                        base_unit_price_snapshot=i.base_unit_price_snapshot,
                        options_total_snapshot=i.options_total_snapshot,
                        unit_price_snapshot=i.unit_price_snapshot,
                        quantity=i.quantity,
                        line_total=i.line_total,
                        item_notes=i.item_notes,
                        options=options_by_item.get(i.id, []),
                    )
                    for i in o_items
                ],
                status_history=history_by_order.get(order.id, []),
            )
        )
    return results


async def _hydrate_order_detail(db: AsyncSession, order: Order) -> OrderDetailResponse:
    return (await _hydrate_orders_detail(db, [order]))[0]


async def _to_order_summaries(db: AsyncSession, orders: list[Order]) -> list[OrderSummaryResponse]:
    if not orders:
        return []
    order_ids = [o.id for o in orders]
    counts_rows = (
        await db.execute(
            select(OrderItem.order_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .where(OrderItem.order_id.in_(order_ids))
            .group_by(OrderItem.order_id)
        )
    ).all()
    counts = {row[0]: int(row[1]) for row in counts_rows}
    return [
        OrderSummaryResponse(
            id=o.id,
            order_number=o.order_number,
            tenant_id=o.tenant_id,
            brand_id=o.brand_id,
            branch_id=o.branch_id,
            brand_name_snapshot=o.brand_name_snapshot,
            branch_name_snapshot=o.branch_name_snapshot,
            branch_code_snapshot=o.branch_code_snapshot,
            order_type=o.order_type,
            status=o.status,
            version=o.version,
            status_updated_at=o.status_updated_at,
            payment_method=o.payment_method,
            payment_status=o.payment_status,
            paid_at=o.paid_at,
            served_at=o.served_at,
            table_label=o.table_label,
            table_session_id=o.table_session_id,
            is_guest_order=bool(o.is_guest_order),
            guest_name=o.guest_name,
            currency_code=o.currency_code,
            subtotal=o.subtotal,
            tax_amount=o.tax_amount,
            delivery_fee=o.delivery_fee,
            discount_amount=o.discount_amount,
            total_amount=o.total_amount,
            item_count=counts.get(o.id, 0),
            created_at=o.created_at,
        )
        for o in orders
    ]


async def quote_cart(
    db: AsyncSession,
    branch_id: UUID,
    payload: CartQuoteRequest,
) -> CartQuoteResponse:
    branch, _brand, _tenant = await _load_public_orderable_branch(db, branch_id)
    currency, tax_rate, delivery_fee_cfg, min_order = _extract_pricing_config(branch)

    issues: list[CartIssue] = []
    quoted_lines: list[CartQuotedLine] = []
    subtotal = Decimal("0.00")

    if not branch.is_ordering_enabled:
        issues.append(
            CartIssue(
                code="branch_ordering_disabled",
                message="This branch is currently paused and not accepting new orders.",
            )
        )
    if not _branch_supports_order_type(branch, payload.order_type):
        issues.append(
            CartIssue(
                code="order_type_not_supported",
                message=(
                    f"This branch does not currently support '{payload.order_type.value}' orders."
                ),
            )
        )

    for idx, line in enumerate(payload.items):
        try:
            _item, validated = await validate_branch_item_selection_for_branch(
                db,
                branch=branch,
                item_id=line.menu_item_id,
                payload=ValidateSelectionRequest(
                    quantity=line.quantity,
                    selected_option_ids=line.selected_option_ids,
                ),
                require_visible_category=True,
            )
        except AppError as exc:
            issues.append(
                CartIssue(
                    line_index=idx,
                    menu_item_id=line.menu_item_id,
                    code=exc.code,
                    message=exc.message,
                )
            )
            continue

        if (
            line.expected_unit_price is not None
            and line.expected_unit_price != validated.unit_price
        ):
            issues.append(
                CartIssue(
                    line_index=idx,
                    menu_item_id=line.menu_item_id,
                    code="menu_price_changed",
                    message=(
                        f"Price for '{validated.item_name}' changed from "
                        f"{line.expected_unit_price:.2f} to {validated.unit_price:.2f}."
                    ),
                    previous_unit_price=line.expected_unit_price,
                    current_unit_price=validated.unit_price,
                )
            )

        subtotal += validated.line_total
        quoted_lines.append(
            CartQuotedLine(
                line_index=idx,
                menu_item_id=validated.menu_item_id,
                item_name=validated.item_name,
                quantity=validated.quantity,
                base_unit_price=validated.base_unit_price,
                options_total=validated.options_total,
                unit_price=validated.unit_price,
                line_total=validated.line_total,
                item_notes=line.item_notes.strip() if line.item_notes else None,
                selected_options=[
                    CartQuotedOption(
                        option_id=o.option_id,
                        group_id=o.group_id,
                        group_name=o.group_name,
                        group_type=o.group_type,
                        name=o.name,
                        price_adjustment=o.price_adjustment,
                    )
                    for o in validated.selected_options
                ],
            )
        )

    if min_order is not None and subtotal < min_order:
        issues.append(
            CartIssue(
                code="min_order_not_met",
                message=f"Minimum order subtotal is {currency} {min_order:.2f}.",
            )
        )

    agg_qty: dict[UUID, tuple[str, int]] = {}
    for qline in quoted_lines:
        prev_name, prev_qty = agg_qty.get(qline.menu_item_id, (qline.item_name, 0))
        agg_qty[qline.menu_item_id] = (prev_name, prev_qty + qline.quantity)
    for bad_item_id, msg in await check_cart_inventory(db, branch=branch, item_quantities=agg_qty):
        issues.append(
            CartIssue(
                menu_item_id=bad_item_id,
                code="insufficient_stock",
                message=msg,
            )
        )

    subtotal = subtotal.quantize(Decimal("0.01"))
    tax_amount, delivery_fee, discount_amount, total_amount = _compute_totals(
        subtotal,
        order_type=payload.order_type,
        tax_rate_percent=tax_rate,
        delivery_fee_cfg=delivery_fee_cfg,
    )

    return CartQuoteResponse(
        is_valid=len(issues) == 0,
        branch_id=branch.id,
        branch_name=branch.name,
        order_type=payload.order_type,
        currency_code=currency,
        subtotal=subtotal,
        tax_rate_percent=tax_rate,
        tax_amount=tax_amount,
        delivery_fee=delivery_fee,
        discount_amount=discount_amount,
        total_amount=total_amount,
        min_order_amount=min_order,
        items=quoted_lines,
        issues=issues,
    )


async def create_order(
    db: AsyncSession,
    *,
    customer: User | None,
    payload: OrderCreateRequest,
    header_idempotency_key: str | None = None,
    guest_name: str | None = None,
) -> tuple[OrderDetailResponse, bool]:
    is_guest_order = customer is None
    cleaned_guest_name = guest_name.strip()[:120] if guest_name and guest_name.strip() else None
    if is_guest_order and (
        payload.qr_session_token is None or payload.order_type != OrderType.DINE_IN
    ):
        raise UnauthorizedError(
            "Authentication is required to place takeaway, delivery, or non-QR orders",
            code="authentication_required",
        )

    effective_key = (header_idempotency_key or payload.idempotency_key or "").strip() or None
    fingerprint = _canonical_fingerprint(payload)

    if effective_key is not None and customer is not None:
        existing = (
            await db.execute(
                select(Order).where(
                    Order.customer_user_id == customer.id,
                    Order.idempotency_key == effective_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.request_fingerprint != fingerprint:
                raise ConflictError(
                    "Idempotency key was already used with a different order payload",
                    code="idempotency_key_conflict",
                )
            return await _hydrate_order_detail(db, existing), True

    branch, brand, tenant = await _load_public_orderable_branch(db, payload.branch_id)
    if not branch.is_ordering_enabled:
        raise BadRequestError(
            "Ordering is currently disabled for this branch",
            code="branch_ordering_disabled",
        )
    if not _branch_supports_order_type(branch, payload.order_type):
        raise BadRequestError(
            f"This branch does not support '{payload.order_type.value}' orders",
            code="order_type_not_supported",
        )

    resolved_table_id: UUID | None = None
    resolved_table_label: str | None = (
        payload.dine_in_info.table_label.strip()
        if payload.dine_in_info and payload.dine_in_info.table_label
        else None
    )
    resolved_table_session_id: UUID | None = None
    now = datetime.now(UTC)

    # Validate QR table session BEFORE querying menu items or prices.
    if payload.qr_session_token is not None:
        session_hash = hashlib.sha256(payload.qr_session_token.strip().encode("utf-8")).hexdigest()
        qr_session = (
            await db.execute(
                select(TableSession)
                .where(TableSession.session_token_hash == session_hash)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if qr_session is None:
            raise GoneError(
                "Table session is invalid or no longer active",
                code="qr_session_invalid",
            )
        if qr_session.tenant_id != tenant.id or qr_session.branch_id != branch.id:
            raise ForbiddenError(
                "QR table session does not belong to this restaurant branch",
                code="qr_branch_mismatch",
            )
        if qr_session.status != TableSessionStatus.OPEN:
            raise GoneError(
                "This table session has already been closed. Please scan the table QR again.",
                code="qr_session_closed",
            )
        if qr_session.expires_at <= now:
            qr_session.status = TableSessionStatus.CLOSED
            qr_session.closed_at = now
            await db.commit()
            raise GoneError(
                "This table session has expired. Please scan the table QR again.",
                code="qr_session_expired",
            )
        if qr_session.qr_code_id is not None:
            qr_code = await db.get(TableQrCode, qr_session.qr_code_id)
            if qr_code is None or not qr_code.is_active or qr_code.revoked_at is not None:
                raise GoneError(
                    "The QR code for this session has been revoked.",
                    code="qr_code_revoked",
                )
        qr_table = (
            await db.execute(
                select(DiningTable).where(
                    DiningTable.id == qr_session.table_id,
                    DiningTable.tenant_id == tenant.id,
                    DiningTable.branch_id == branch.id,
                    DiningTable.archived_at.is_(None),
                    DiningTable.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if qr_table is None:
            raise GoneError(
                "The table for this QR session is no longer active.",
                code="table_unavailable",
            )
        # Always enforce the server-verified table and session, ignoring client table hints.
        resolved_table_id = qr_table.id
        resolved_table_label = qr_table.table_number
        resolved_table_session_id = qr_session.id

        if effective_key is not None and is_guest_order:
            existing_guest = (
                await db.execute(
                    select(Order).where(
                        Order.table_session_id == resolved_table_session_id,
                        Order.customer_user_id.is_(None),
                        Order.idempotency_key == effective_key,
                    )
                )
            ).scalar_one_or_none()
            if existing_guest is not None:
                if existing_guest.request_fingerprint != fingerprint:
                    raise ConflictError(
                        "Idempotency key was already used with a different order payload",
                        code="idempotency_key_conflict",
                    )
                return await _hydrate_order_detail(db, existing_guest), True

    payment_method, payment_status = _resolve_payment(payload.order_type, payload.payment_method)
    currency, tax_rate, delivery_fee_cfg, min_order = _extract_pricing_config(branch)

    validated_lines = []
    subtotal = Decimal("0.00")
    price_changes: list[dict[str, str]] = []

    for idx, line in enumerate(payload.items):
        item, validated = await validate_branch_item_selection_for_branch(
            db,
            branch=branch,
            item_id=line.menu_item_id,
            payload=ValidateSelectionRequest(
                quantity=line.quantity,
                selected_option_ids=line.selected_option_ids,
            ),
            require_visible_category=True,
        )
        if (
            line.expected_unit_price is not None
            and line.expected_unit_price != validated.unit_price
        ):
            price_changes.append(
                {
                    "line_index": str(idx),
                    "menu_item_id": str(line.menu_item_id),
                    "item_name": validated.item_name,
                    "previous_unit_price": f"{line.expected_unit_price:.2f}",
                    "current_unit_price": f"{validated.unit_price:.2f}",
                }
            )
        subtotal += validated.line_total
        validated_lines.append((line, item, validated))

    if price_changes:
        raise ConflictError(
            "Menu prices have changed since you opened checkout. Please review updated totals.",
            code="menu_price_changed",
            details=price_changes,
        )

    subtotal = subtotal.quantize(Decimal("0.01"))
    if min_order is not None and subtotal < min_order:
        raise BadRequestError(
            f"Minimum order subtotal is {currency} {min_order:.2f}.",
            code="min_order_not_met",
        )

    tax_amount, delivery_fee, discount_amount, total_amount = _compute_totals(
        subtotal,
        order_type=payload.order_type,
        tax_rate_percent=tax_rate,
        delivery_fee_cfg=delivery_fee_cfg,
    )

    if (
        payload.qr_session_token is None
        and payload.order_type == OrderType.DINE_IN
        and payload.dine_in_info is not None
    ):
        if payload.dine_in_info.table_id is not None:
            table_row = (
                await db.execute(
                    select(DiningTable).where(
                        DiningTable.id == payload.dine_in_info.table_id,
                        DiningTable.tenant_id == tenant.id,
                        DiningTable.branch_id == branch.id,
                        DiningTable.archived_at.is_(None),
                        DiningTable.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if table_row is None:
                raise BadRequestError(
                    "Selected table is not available at this branch",
                    code="invalid_table",
                )
            resolved_table_id = table_row.id
            resolved_table_label = table_row.table_number
        elif resolved_table_label:
            matched_table = (
                await db.execute(
                    select(DiningTable).where(
                        DiningTable.tenant_id == tenant.id,
                        DiningTable.branch_id == branch.id,
                        DiningTable.archived_at.is_(None),
                        DiningTable.is_active.is_(True),
                        func.lower(DiningTable.table_number) == resolved_table_label.lower(),
                    )
                )
            ).scalar_one_or_none()
            if matched_table is not None:
                resolved_table_id = matched_table.id
                resolved_table_label = matched_table.table_number

    dine_in_snapshot = payload.dine_in_info.model_dump(mode="json") if payload.dine_in_info else {}
    if payload.order_type == OrderType.DINE_IN:
        dine_in_snapshot["table_id"] = str(resolved_table_id) if resolved_table_id else None
        dine_in_snapshot["table_label"] = resolved_table_label
        if resolved_table_session_id is not None:
            dine_in_snapshot["table_session_id"] = str(resolved_table_session_id)
            dine_in_snapshot["via_qr"] = True
        if is_guest_order:
            dine_in_snapshot["is_guest_order"] = True
            if cleaned_guest_name:
                dine_in_snapshot["guest_name"] = cleaned_guest_name

    actor_user_id = customer.id if customer is not None else None
    actor_name = (
        customer.full_name
        if customer is not None
        else (cleaned_guest_name or f"Table {resolved_table_label or ''} Guest".strip())
    )
    actor_role = "customer" if customer is not None else "guest"

    order = Order(
        tenant_id=tenant.id,
        brand_id=brand.id,
        branch_id=branch.id,
        customer_user_id=actor_user_id,
        is_guest_order=is_guest_order,
        guest_name=cleaned_guest_name if is_guest_order else None,
        order_number=_generate_order_number(),
        idempotency_key=effective_key,
        request_fingerprint=fingerprint,
        order_type=payload.order_type,
        status=OrderStatus.PLACED,
        version=1,
        status_updated_at=now,
        payment_method=payment_method,
        payment_status=payment_status,
        currency_code=currency,
        subtotal=subtotal,
        tax_rate_percent=tax_rate,
        tax_amount=tax_amount,
        delivery_fee=delivery_fee,
        discount_amount=discount_amount,
        total_amount=total_amount,
        brand_name_snapshot=brand.name,
        branch_name_snapshot=branch.name,
        branch_code_snapshot=branch.code,
        table_id=resolved_table_id,
        table_label=resolved_table_label,
        table_session_id=resolved_table_session_id,
        dine_in_info=dine_in_snapshot,
        delivery_address=(
            payload.delivery_address.model_dump(mode="json") if payload.delivery_address else {}
        ),
        pickup_info=payload.pickup_info.model_dump(mode="json") if payload.pickup_info else {},
        customer_notes=payload.customer_notes.strip() if payload.customer_notes else None,
    )
    db.add(order)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if effective_key is not None:
            if customer is not None:
                existing = (
                    await db.execute(
                        select(Order).where(
                            Order.customer_user_id == customer.id,
                            Order.idempotency_key == effective_key,
                        )
                    )
                ).scalar_one_or_none()
            elif resolved_table_session_id is not None:
                existing = (
                    await db.execute(
                        select(Order).where(
                            Order.table_session_id == resolved_table_session_id,
                            Order.customer_user_id.is_(None),
                            Order.idempotency_key == effective_key,
                        )
                    )
                ).scalar_one_or_none()
            else:
                existing = None
            if existing is not None:
                if existing.request_fingerprint != fingerprint:
                    raise ConflictError(
                        "Idempotency key was already used with a different order payload",
                        code="idempotency_key_conflict",
                    ) from exc
                return await _hydrate_order_detail(db, existing), True
        raise ConflictError("Could not create order due to a conflict; please retry") from exc

    for line, item, validated in validated_lines:
        order_item = OrderItem(
            tenant_id=tenant.id,
            order_id=order.id,
            menu_item_id=item.id,
            item_name_snapshot=item.name,
            item_description_snapshot=item.description,
            item_version_snapshot=item.version,
            base_unit_price_snapshot=validated.base_unit_price,
            options_total_snapshot=validated.options_total,
            unit_price_snapshot=validated.unit_price,
            quantity=validated.quantity,
            line_total=validated.line_total,
            item_notes=line.item_notes.strip() if line.item_notes else None,
        )
        db.add(order_item)
        await db.flush()

        for opt in validated.selected_options:
            db.add(
                OrderItemOption(
                    tenant_id=tenant.id,
                    order_item_id=order_item.id,
                    menu_option_id=opt.option_id,
                    group_name_snapshot=opt.group_name,
                    group_type_snapshot=opt.group_type,
                    option_name_snapshot=opt.name,
                    price_adjustment_snapshot=opt.price_adjustment,
                )
            )

    db.add(
        OrderStatusHistory(
            tenant_id=tenant.id,
            order_id=order.id,
            from_status=None,
            to_status=OrderStatus.PLACED,
            changed_by_user_id=actor_user_id,
            changed_by_name_snapshot=actor_name,
            changed_by_role=actor_role,
            note="QR table order placed" if is_guest_order else "Order placed",
            created_at=now,
        )
    )

    # Atomically deduct tracked branch inventory inside the same DB transaction.
    agg_order_qty: dict[UUID, tuple[str, int]] = {}
    for line, item, _validated in validated_lines:
        prev_name, prev_qty = agg_order_qty.get(item.id, (item.name, 0))
        agg_order_qty[item.id] = (prev_name, prev_qty + line.quantity)
    inv_events = await deduct_inventory_for_order(
        db,
        branch=branch,
        order_id=order.id,
        item_quantities=agg_order_qty,
        actor_user_id=actor_user_id,
        actor_name=actor_name,
    )

    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.created", detail)
    if inv_events:
        await broadcast_inventory_events(
            tenant_id=detail.tenant_id,
            branch_id=detail.branch_id,
            events=inv_events,
        )
    if detail.table_session_id is not None:
        await realtime_broker.broadcast_branch_event(
            tenant_id=detail.tenant_id,
            branch_id=detail.branch_id,
            event="qr_order.received",
            data={
                "order_id": str(detail.id),
                "order_number": detail.order_number,
                "table_id": str(detail.table_id) if detail.table_id else None,
                "table_label": detail.table_label,
                "table_session_id": str(detail.table_session_id),
                "total_amount": str(detail.total_amount),
                "currency_code": detail.currency_code,
            },
        )
    return detail, False


async def list_customer_orders(db: AsyncSession, customer: User) -> list[OrderSummaryResponse]:
    orders = list(
        (
            await db.execute(
                select(Order)
                .where(Order.customer_user_id == customer.id)
                .order_by(Order.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return await _to_order_summaries(db, orders)


async def get_customer_order(
    db: AsyncSession, customer: User, order_id: UUID
) -> OrderDetailResponse:
    order = (
        await db.execute(
            select(Order).where(Order.id == order_id, Order.customer_user_id == customer.id)
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")
    return await _hydrate_order_detail(db, order)


async def get_guest_session_order(
    db: AsyncSession,
    *,
    session_token: str,
    order_id: UUID,
) -> OrderDetailResponse:
    """Allow anyone holding a valid table session token to track orders in that session."""
    session_hash = hashlib.sha256(session_token.strip().encode("utf-8")).hexdigest()
    qr_session = (
        await db.execute(
            select(TableSession).where(TableSession.session_token_hash == session_hash)
        )
    ).scalar_one_or_none()
    if qr_session is None:
        raise NotFoundError("Table session not found", code="qr_session_invalid")
    order = (
        await db.execute(
            select(Order).where(
                Order.id == order_id,
                Order.table_session_id == qr_session.id,
                Order.tenant_id == qr_session.tenant_id,
                Order.branch_id == qr_session.branch_id,
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this table session", code="order_not_found")
    return await _hydrate_order_detail(db, order)


async def cancel_customer_order(
    db: AsyncSession,
    customer: User,
    order_id: UUID,
    payload: OrderCancelRequest,
) -> OrderDetailResponse:
    order = (
        await db.execute(
            select(Order)
            .where(Order.id == order_id, Order.customer_user_id == customer.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")

    if order.status != OrderStatus.PLACED:
        raise ConflictError(
            "Orders can only be cancelled by the customer before the restaurant accepts them",
            code="cancellation_not_allowed",
        )

    now = datetime.now(UTC)
    prev_status = order.status
    order.status = OrderStatus.CANCELLED
    order.version += 1
    order.status_updated_at = now
    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=prev_status,
            to_status=OrderStatus.CANCELLED,
            changed_by_user_id=customer.id,
            changed_by_name_snapshot=customer.full_name,
            changed_by_role="customer",
            note=payload.reason,
            created_at=now,
        )
    )
    inv_events = await restore_inventory_for_order(
        db,
        tenant_id=order.tenant_id,
        branch_id=order.branch_id,
        order_id=order.id,
        actor_user_id=customer.id,
        actor_name=customer.full_name,
        note=f"Restored on customer cancellation: {payload.reason}",
    )
    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.cancelled", detail)
    if inv_events:
        await broadcast_inventory_events(
            tenant_id=detail.tenant_id,
            branch_id=detail.branch_id,
            events=inv_events,
        )
    return detail


def _apply_date_bounds(stmt, *, date_from: date | None, date_to: date | None):
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=UTC)
        stmt = stmt.where(Order.created_at >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
        stmt = stmt.where(Order.created_at < end_dt)
    return stmt


async def list_branch_orders_paginated(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    statuses: list[OrderStatus] | None = None,
    order_type: OrderType | None = None,
    payment_status: PaymentStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedBranchOrdersResponse:
    assert ctx.branch is not None
    stmt = select(Order).where(
        Order.tenant_id == ctx.tenant_id,
        Order.branch_id == ctx.branch.id,
    )
    if _is_waiter_only(ctx.effective_roles):
        stmt = stmt.where(Order.order_type == OrderType.DINE_IN)
    elif order_type is not None:
        stmt = stmt.where(Order.order_type == order_type)

    if statuses:
        stmt = stmt.where(Order.status.in_(statuses))
    if payment_status is not None:
        stmt = stmt.where(Order.payment_status == payment_status)
    stmt = _apply_date_bounds(stmt, date_from=date_from, date_to=date_to)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Order.order_number.ilike(pattern),
                Order.table_label.ilike(pattern),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())

    offset = (page - 1) * page_size
    orders = list(
        (await db.execute(stmt.order_by(Order.created_at.desc()).offset(offset).limit(page_size)))
        .scalars()
        .all()
    )
    items = await _hydrate_orders_detail(db, orders)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedBranchOrdersResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def get_branch_order(
    db: AsyncSession, ctx: TenantContext, order_id: UUID
) -> OrderDetailResponse:
    assert ctx.branch is not None
    order = (
        await db.execute(
            select(Order).where(
                Order.id == order_id,
                Order.tenant_id == ctx.tenant_id,
                Order.branch_id == ctx.branch.id,
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this branch", code="order_not_found")
    if _is_waiter_only(ctx.effective_roles) and order.order_type != OrderType.DINE_IN:
        raise ForbiddenError("Waiters can only view dine-in orders", code="insufficient_role")
    return await _hydrate_order_detail(db, order)


async def transition_branch_order(
    db: AsyncSession,
    ctx: TenantContext,
    order_id: UUID,
    payload: OrderTransitionRequest,
) -> OrderDetailResponse:
    assert ctx.branch is not None
    order = (
        await db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.tenant_id == ctx.tenant_id,
                Order.branch_id == ctx.branch.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this branch", code="order_not_found")

    if _is_waiter_only(ctx.effective_roles) and order.order_type != OrderType.DINE_IN:
        raise ForbiddenError("Waiters can only manage dine-in orders", code="insufficient_role")

    if payload.expected_version is not None and order.version != payload.expected_version:
        raise ConflictError(
            "Order was updated concurrently by another user; please refresh and retry",
            code="concurrent_order_update",
        )

    validate_staff_transition(
        order_type=order.order_type,
        current_status=order.status,
        target_status=payload.target_status,
        effective_roles=ctx.effective_roles,
        note=payload.note,
    )

    # Unpaid online-payment orders cannot enter kitchen/fulfillment until verified.
    if (
        order.payment_method == PaymentMethod.PENDING_ONLINE
        and order.payment_status != PaymentStatus.PAID
        and payload.target_status
        in {
            OrderStatus.ACCEPTED,
            OrderStatus.PREPARING,
            OrderStatus.READY,
            OrderStatus.COMPLETED,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.DELIVERED,
        }
    ):
        raise ConflictError(
            "Online payment must be verified before processing this order",
            code="online_payment_required",
        )

    now = datetime.now(UTC)
    prev_status = order.status
    order.status = payload.target_status
    order.version += 1
    order.status_updated_at = now
    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=prev_status,
            to_status=payload.target_status,
            changed_by_user_id=ctx.user.id,
            changed_by_name_snapshot=ctx.user.full_name,
            changed_by_role=primary_role(ctx.effective_roles),
            note=payload.note.strip() if payload.note else None,
            created_at=now,
        )
    )
    inv_events: list[dict] = []
    if payload.target_status in {OrderStatus.CANCELLED, OrderStatus.REJECTED}:
        inv_events = await restore_inventory_for_order(
            db,
            tenant_id=order.tenant_id,
            branch_id=order.branch_id,
            order_id=order.id,
            actor_user_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            note=f"Restored on order {payload.target_status.value}",
        )
    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event(event_name_for_status(order.status), detail)
    if inv_events:
        await broadcast_inventory_events(
            tenant_id=detail.tenant_id,
            branch_id=detail.branch_id,
            events=inv_events,
        )
    return detail


async def confirm_branch_order_payment(
    db: AsyncSession,
    ctx: TenantContext,
    order_id: UUID,
    payload: ConfirmPaymentRequest,
) -> OrderDetailResponse:
    assert ctx.branch is not None
    order = (
        await db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.tenant_id == ctx.tenant_id,
                Order.branch_id == ctx.branch.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this branch", code="order_not_found")

    if payload.expected_version is not None and order.version != payload.expected_version:
        raise ConflictError(
            "Order was updated concurrently; please refresh and retry",
            code="concurrent_order_update",
        )
    if order.status in {OrderStatus.REJECTED, OrderStatus.CANCELLED}:
        raise ConflictError(
            "Cannot confirm payment for a rejected or cancelled order",
            code="invalid_order_state",
        )
    if order.payment_method == PaymentMethod.PENDING_ONLINE:
        raise ConflictError(
            "Online payment orders must be verified through Razorpay, not manual confirmation",
            code="online_payment_requires_verification",
        )
    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("Order payment has already been confirmed", code="already_paid")

    now = datetime.now(UTC)
    order.payment_status = PaymentStatus.PAID
    order.paid_at = now
    order.paid_by_user_id = ctx.user.id
    order.version += 1
    db.add(
        PaymentTransaction(
            tenant_id=order.tenant_id,
            branch_id=order.branch_id,
            order_id=order.id,
            customer_user_id=order.customer_user_id,
            provider=PaymentProvider.MANUAL,
            payment_method=order.payment_method,
            status=PaymentTransactionStatus.CAPTURED,
            amount=order.total_amount,
            currency_code=order.currency_code,
            verified_at=now,
            verified_by_user_id=ctx.user.id,
            provider_payload={"note": payload.note or "Confirmed manually by staff"},
        )
    )
    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=order.status,
            to_status=order.status,
            changed_by_user_id=ctx.user.id,
            changed_by_name_snapshot=ctx.user.full_name,
            changed_by_role=primary_role(ctx.effective_roles),
            note=payload.note.strip() if payload.note else "Payment confirmed manually",
            created_at=now,
        )
    )
    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.payment_confirmed", detail)
    return detail


async def mark_branch_order_served(
    db: AsyncSession,
    ctx: TenantContext,
    order_id: UUID,
    payload: MarkServedRequest,
) -> OrderDetailResponse:
    assert ctx.branch is not None
    order = (
        await db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.tenant_id == ctx.tenant_id,
                Order.branch_id == ctx.branch.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this branch", code="order_not_found")

    if order.order_type != OrderType.DINE_IN:
        raise BadRequestError(
            "Only dine-in orders can be marked as served",
            code="invalid_order_type",
        )
    if payload.expected_version is not None and order.version != payload.expected_version:
        raise ConflictError(
            "Order was updated concurrently; please refresh and retry",
            code="concurrent_order_update",
        )
    if order.status != OrderStatus.READY:
        raise ConflictError(
            "Only ready dine-in orders can be marked as served",
            code="invalid_order_state",
        )

    now = datetime.now(UTC)
    order.served_at = now
    order.served_by_user_id = ctx.user.id
    order.version += 1
    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=order.status,
            to_status=order.status,
            changed_by_user_id=ctx.user.id,
            changed_by_name_snapshot=ctx.user.full_name,
            changed_by_role=primary_role(ctx.effective_roles),
            note=payload.note.strip() if payload.note else "Served to table",
            created_at=now,
        )
    )
    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.served", detail)
    return detail


async def expire_unpaid_online_order(
    db: AsyncSession,
    ctx: TenantContext,
    order_id: UUID,
) -> OrderDetailResponse:
    assert ctx.branch is not None
    order = (
        await db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.tenant_id == ctx.tenant_id,
                Order.branch_id == ctx.branch.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found in this branch", code="order_not_found")
    if order.payment_method != PaymentMethod.PENDING_ONLINE:
        raise BadRequestError(
            "Only online-payment orders can be expired via this endpoint",
            code="invalid_payment_method",
        )
    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("Cannot expire a paid order", code="already_paid")
    if order.status != OrderStatus.PLACED:
        raise ConflictError(
            "Only placed unpaid online orders can be expired",
            code="invalid_order_state",
        )

    now = datetime.now(UTC)
    prev_status = order.status
    order.status = OrderStatus.CANCELLED
    order.status_updated_at = now
    order.version += 1
    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=prev_status,
            to_status=OrderStatus.CANCELLED,
            changed_by_user_id=ctx.user.id,
            changed_by_name_snapshot=ctx.user.full_name,
            changed_by_role=primary_role(ctx.effective_roles),
            note="Unpaid online order expired and cancelled",
            created_at=now,
        )
    )
    inv_events = await restore_inventory_for_order(
        db,
        tenant_id=order.tenant_id,
        branch_id=order.branch_id,
        order_id=order.id,
        actor_user_id=ctx.user.id,
        actor_name=ctx.user.full_name,
        note="Restored on unpaid online order expiry",
    )
    await db.commit()
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.cancelled", detail)
    if inv_events:
        await broadcast_inventory_events(
            tenant_id=detail.tenant_id,
            branch_id=detail.branch_id,
            events=inv_events,
        )
    return detail


async def get_branch_kds_orders(db: AsyncSession, ctx: TenantContext) -> KdsOrdersResponse:
    assert ctx.branch is not None
    orders = list(
        (
            await db.execute(
                select(Order)
                .where(
                    Order.tenant_id == ctx.tenant_id,
                    Order.branch_id == ctx.branch.id,
                    Order.status.in_(
                        [
                            OrderStatus.PLACED,
                            OrderStatus.ACCEPTED,
                            OrderStatus.PREPARING,
                            OrderStatus.READY,
                        ]
                    ),
                    ~(
                        (Order.payment_method == PaymentMethod.PENDING_ONLINE)
                        & (Order.payment_status != PaymentStatus.PAID)
                    ),
                )
                .order_by(Order.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    hydrated = await _hydrate_orders_detail(db, orders)
    cfg = ctx.branch.branch_config or {}
    try:
        delay_threshold = max(5, int(cfg.get("default_prep_time_minutes", 15)))
    except (TypeError, ValueError):
        delay_threshold = 15

    return KdsOrdersResponse(
        branch_id=ctx.branch.id,
        delay_threshold_minutes=delay_threshold,
        incoming=[o for o in hydrated if o.status in {OrderStatus.PLACED, OrderStatus.ACCEPTED}],
        preparing=[o for o in hydrated if o.status == OrderStatus.PREPARING],
        ready=[o for o in hydrated if o.status == OrderStatus.READY],
    )


async def get_branch_order_stats(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> BranchOrderStatsResponse:
    assert ctx.branch is not None
    stmt = select(Order).where(
        Order.tenant_id == ctx.tenant_id,
        Order.branch_id == ctx.branch.id,
    )
    stmt = _apply_date_bounds(stmt, date_from=date_from, date_to=date_to)
    orders = list((await db.execute(stmt)).scalars().all())

    counts_by_status: dict[str, int] = defaultdict(int)
    counts_by_type: dict[str, int] = defaultdict(int)
    active = 0
    completed = 0
    rejected_or_cancelled = 0
    unpaid = 0
    total_revenue = Decimal("0.00")
    paid_revenue = Decimal("0.00")

    for o in orders:
        counts_by_status[o.status.value] += 1
        counts_by_type[o.order_type.value] += 1
        if o.status in ACTIVE_STATUSES:
            active += 1
        if o.status in {OrderStatus.COMPLETED, OrderStatus.DELIVERED}:
            completed += 1
        if o.status in {OrderStatus.REJECTED, OrderStatus.CANCELLED}:
            rejected_or_cancelled += 1
        else:
            total_revenue += o.total_amount
            if o.payment_status == PaymentStatus.PAID:
                paid_revenue += o.total_amount
            else:
                unpaid += 1

    return BranchOrderStatsResponse(
        branch_id=ctx.branch.id,
        total_orders=len(orders),
        active_orders=active,
        completed_orders=completed,
        rejected_or_cancelled_orders=rejected_or_cancelled,
        unpaid_orders=unpaid,
        total_revenue=total_revenue.quantize(Decimal("0.01")),
        paid_revenue=paid_revenue.quantize(Decimal("0.01")),
        counts_by_status=dict(counts_by_status),
        counts_by_order_type=dict(counts_by_type),
    )
