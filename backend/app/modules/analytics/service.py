import csv
import io
import math
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.analytics.schemas import (
    BranchComparisonMetric,
    InventoryInsights,
    MenuItemPerformance,
    OrderReportRow,
    OrderTypeMetric,
    PaginatedOrdersReport,
    PaymentMethodMetric,
    PlatformAnalyticsOverview,
    RestaurantActivityRow,
    SalesPoint,
    StatusMetric,
    TenantAnalyticsOverview,
)
from app.modules.inventory.models import BranchMenuItemInventory
from app.modules.menus.models import MenuItem
from app.modules.onboarding.models import (
    RestaurantApplication,
    RestaurantApplicationStatus,
)
from app.modules.orders.models import Order, OrderItem, OrderStatus, PaymentStatus
from app.modules.payments.models import PaymentTransaction, PaymentTransactionStatus
from app.modules.tenants.models import Branch, Tenant, TenantStatus

_NON_CANCELLED_STATUSES = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
    OrderStatus.COMPLETED,
)
_CANCELLED_STATUSES = (OrderStatus.CANCELLED, OrderStatus.REJECTED)
_RECOGNISED_PAID_STATUSES = (PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED)


def _money(raw: object) -> Decimal:
    if raw is None:
        return Decimal("0.00")
    return Decimal(str(raw)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _resolve_scope_branch_ids(
    ctx: TenantContext, requested_branch_id: UUID | None
) -> list[UUID] | None:
    allowed = ctx.allowed_branch_ids  # None => tenant-wide
    if requested_branch_id is not None:
        if allowed is not None and requested_branch_id not in allowed:
            raise ForbiddenError(
                "You do not have analytics access to this branch",
                code="branch_access_denied",
            )
        return [requested_branch_id]
    if allowed is not None:
        return list(allowed)
    return None


def _date_conditions(col, date_from: date | None, date_to: date | None) -> list:
    conds = []
    if date_from is not None:
        conds.append(col >= datetime.combine(date_from, time.min, tzinfo=UTC))
    if date_to is not None:
        conds.append(col < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC))
    return conds


async def get_tenant_analytics_overview(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    branch_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    granularity: str = "daily",
) -> TenantAnalyticsOverview:
    scope_ids = _resolve_scope_branch_ids(ctx, branch_id)
    if branch_id is not None:
        br = (
            await db.execute(
                select(Branch.id).where(Branch.id == branch_id, Branch.tenant_id == ctx.tenant_id)
            )
        ).scalar_one_or_none()
        if br is None:
            raise NotFoundError("Branch not found in this restaurant", code="branch_not_found")

    base_conds = [Order.tenant_id == ctx.tenant_id]
    if scope_ids is not None:
        base_conds.append(Order.branch_id.in_(scope_ids))
    base_conds.extend(_date_conditions(Order.created_at, date_from, date_to))

    is_active_ord = Order.status.in_(_NON_CANCELLED_STATUSES)
    is_paid_ord = is_active_ord & Order.payment_status.in_(_RECOGNISED_PAID_STATUSES)

    # 1. KPI Summary via SQL aggregation
    kpi_row = (
        await db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid_ord, 1), else_=0)), 0),
                func.coalesce(
                    func.sum(case((Order.status.in_(_CANCELLED_STATUSES), 1), else_=0)), 0
                ),
                func.coalesce(func.sum(case((is_paid_ord, Order.total_amount), else_=0)), 0),
                func.coalesce(func.sum(case((is_active_ord, Order.total_amount), else_=0)), 0),
                func.coalesce(
                    func.sum(case((is_active_ord & ~is_paid_ord, Order.total_amount), else_=0)),
                    0,
                ),
                func.coalesce(func.sum(case((is_paid_ord, Order.tax_amount), else_=0)), 0),
                func.coalesce(func.sum(case((is_paid_ord, Order.discount_amount), else_=0)), 0),
            ).where(*base_conds)
        )
    ).one()

    total_orders = int(kpi_row[0] or 0)
    paid_orders = int(kpi_row[1] or 0)
    cancelled_or_rejected = int(kpi_row[2] or 0)
    gross_paid_rev = _money(kpi_row[3])
    gross_order_value = _money(kpi_row[4])
    unpaid_amount = _money(kpi_row[5])
    tax_collected = _money(kpi_row[6])
    discounts_total = _money(kpi_row[7])

    # Refunded total across all payment_transactions for reporting.
    # For recognised_paid_revenue, only deduct refunds belonging to orders included
    # in gross_paid_rev (i.e. non-cancelled paid/partially_refunded orders) so
    # cancelled + refunded orders are never double-subtracted.
    tx_conds = [PaymentTransaction.tenant_id == ctx.tenant_id]
    if scope_ids is not None:
        tx_conds.append(PaymentTransaction.branch_id.in_(scope_ids))
    tx_conds.extend(_date_conditions(PaymentTransaction.created_at, date_from, date_to))
    refunded_total = _money(
        (
            await db.execute(
                select(func.coalesce(func.sum(PaymentTransaction.refunded_amount), 0)).where(
                    *tx_conds
                )
            )
        ).scalar_one()
    )
    refunded_on_recognised = _money(
        (
            await db.execute(
                select(func.coalesce(func.sum(PaymentTransaction.refunded_amount), 0))
                .join(Order, PaymentTransaction.order_id == Order.id)
                .where(*base_conds, is_paid_ord)
            )
        ).scalar_one()
    )
    recognised_paid_revenue = max(
        Decimal("0.00"), gross_paid_rev - refunded_on_recognised
    ).quantize(Decimal("0.01"))
    avg_order_value = (
        (recognised_paid_revenue / Decimal(paid_orders)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if paid_orders > 0
        else Decimal("0.00")
    )

    # 2. Time series (daily / weekly / monthly) using PostgreSQL date_trunc
    trunc_unit = {"daily": "day", "weekly": "week", "monthly": "month"}.get(granularity, "day")
    bucket = func.date_trunc(trunc_unit, Order.created_at).label("bucket")
    series_rows = (
        await db.execute(
            select(
                bucket,
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid_ord, 1), else_=0)), 0),
                func.coalesce(func.sum(case((is_paid_ord, Order.total_amount), else_=0)), 0),
                func.coalesce(func.sum(case((is_active_ord, Order.total_amount), else_=0)), 0),
            )
            .where(*base_conds)
            .group_by(bucket)
            .order_by(bucket.asc())
        )
    ).all()
    sales_series = [
        SalesPoint(
            period=r[0].date().isoformat() if hasattr(r[0], "date") else str(r[0])[:10],
            order_count=int(r[1]),
            paid_order_count=int(r[2]),
            paid_revenue=_money(r[3]),
            gross_order_value=_money(r[4]),
        )
        for r in series_rows
    ]

    # 3. Order type breakdown
    ot_rows = (
        await db.execute(
            select(
                Order.order_type,
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid_ord, Order.total_amount), else_=0)), 0),
            )
            .where(*base_conds)
            .group_by(Order.order_type)
            .order_by(func.count(Order.id).desc())
        )
    ).all()
    sales_by_order_type = [
        OrderTypeMetric(
            order_type=r[0].value if hasattr(r[0], "value") else str(r[0]),
            order_count=int(r[1]),
            paid_revenue=_money(r[2]),
        )
        for r in ot_rows
    ]

    # 4. Status distribution
    st_rows = (
        await db.execute(
            select(Order.status, func.count(Order.id))
            .where(*base_conds)
            .group_by(Order.status)
            .order_by(func.count(Order.id).desc())
        )
    ).all()
    order_status_distribution = [
        StatusMetric(
            status=r[0].value if hasattr(r[0], "value") else str(r[0]),
            order_count=int(r[1]),
        )
        for r in st_rows
    ]

    # 5. Payment method breakdown
    pm_rows = (
        await db.execute(
            select(
                Order.payment_method,
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid_ord, Order.total_amount), else_=0)), 0),
                func.coalesce(
                    func.sum(case((is_active_ord & ~is_paid_ord, Order.total_amount), else_=0)),
                    0,
                ),
            )
            .where(*base_conds)
            .group_by(Order.payment_method)
        )
    ).all()
    payment_method_breakdown = [
        PaymentMethodMetric(
            payment_method=r[0].value if hasattr(r[0], "value") else str(r[0]),
            order_count=int(r[1]),
            paid_amount=_money(r[2]),
            unpaid_amount=_money(r[3]),
        )
        for r in pm_rows
    ]

    # 6. Best / Least selling items (excluding cancelled/rejected orders)
    item_rows = (
        await db.execute(
            select(
                OrderItem.menu_item_id,
                OrderItem.item_name_snapshot,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
                func.coalesce(func.sum(OrderItem.line_total), 0).label("rev"),
            )
            .join(
                Order, (Order.id == OrderItem.order_id) & (Order.tenant_id == OrderItem.tenant_id)
            )
            .where(*base_conds, is_active_ord)
            .group_by(OrderItem.menu_item_id, OrderItem.item_name_snapshot)
            .order_by(func.sum(OrderItem.quantity).desc(), OrderItem.item_name_snapshot.asc())
        )
    ).all()
    all_perf = [
        MenuItemPerformance(
            menu_item_id=r[0],
            item_name=r[1],
            quantity_sold=int(r[2]),
            revenue=_money(r[3]),
        )
        for r in item_rows
    ]
    best_selling = all_perf[:10]
    least_selling = sorted(all_perf, key=lambda x: (x.quantity_sold, x.item_name))[:10]

    # 7. Branch comparison
    br_rows = (
        await db.execute(
            select(
                Branch.id,
                Branch.name,
                Branch.code,
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid_ord, 1), else_=0)), 0),
                func.coalesce(func.sum(case((is_paid_ord, Order.total_amount), else_=0)), 0),
            )
            .select_from(Branch)
            .outerjoin(
                Order,
                (Order.branch_id == Branch.id)
                & (Order.tenant_id == Branch.tenant_id)
                & (
                    Order.created_at >= datetime.combine(date_from, time.min, tzinfo=UTC)
                    if date_from is not None
                    else True
                )
                & (
                    Order.created_at
                    < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
                    if date_to is not None
                    else True
                ),
            )
            .where(
                Branch.tenant_id == ctx.tenant_id,
                *([] if scope_ids is None else [Branch.id.in_(scope_ids)]),
            )
            .group_by(Branch.id, Branch.name, Branch.code)
            .order_by(Branch.name.asc())
        )
    ).all()
    branch_comparison = []
    for bid, bname, bcode, b_tot, b_paid, b_rev in br_rows:
        paid_cnt = int(b_paid or 0)
        rev = _money(b_rev)
        aov = (
            (rev / Decimal(paid_cnt)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if paid_cnt > 0
            else Decimal("0.00")
        )
        branch_comparison.append(
            BranchComparisonMetric(
                branch_id=bid,
                branch_name=bname,
                branch_code=bcode,
                total_orders=int(b_tot or 0),
                paid_orders=paid_cnt,
                paid_revenue=rev,
                average_order_value=aov,
            )
        )

    # 8. Inventory low-stock insights
    inv_conds = [
        BranchMenuItemInventory.tenant_id == ctx.tenant_id,
        BranchMenuItemInventory.is_tracked.is_(True),
    ]
    if scope_ids is not None:
        inv_conds.append(BranchMenuItemInventory.branch_id.in_(scope_ids))
    inv_rows = (
        await db.execute(
            select(BranchMenuItemInventory, MenuItem.name, Branch.name)
            .join(MenuItem, MenuItem.id == BranchMenuItemInventory.menu_item_id)
            .join(Branch, Branch.id == BranchMenuItemInventory.branch_id)
            .where(*inv_conds)
        )
    ).all()
    low_count = 0
    out_count = 0
    alerts: list[dict] = []
    for inv, item_name, br_name in inv_rows:
        if inv.quantity_on_hand <= 0:
            out_count += 1
            alerts.append(
                {
                    "branch_name": br_name,
                    "item_name": item_name,
                    "quantity_on_hand": inv.quantity_on_hand,
                    "threshold": inv.low_stock_threshold,
                    "status": "out_of_stock",
                }
            )
        elif inv.quantity_on_hand <= inv.low_stock_threshold:
            low_count += 1
            alerts.append(
                {
                    "branch_name": br_name,
                    "item_name": item_name,
                    "quantity_on_hand": inv.quantity_on_hand,
                    "threshold": inv.low_stock_threshold,
                    "status": "low_stock",
                }
            )

    return TenantAnalyticsOverview(
        tenant_id=ctx.tenant_id,
        scoped_branch_id=branch_id,
        granularity=granularity,
        recognised_paid_revenue=recognised_paid_revenue,
        gross_order_value=gross_order_value,
        unpaid_amount=unpaid_amount,
        refunded_amount=refunded_total,
        tax_collected=tax_collected,
        discounts_total=discounts_total,
        total_orders=total_orders,
        paid_orders=paid_orders,
        cancelled_or_rejected_orders=cancelled_or_rejected,
        average_order_value=avg_order_value,
        sales_series=sales_series,
        sales_by_order_type=sales_by_order_type,
        order_status_distribution=order_status_distribution,
        payment_method_breakdown=payment_method_breakdown,
        best_selling_items=best_selling,
        least_selling_items=least_selling,
        branch_comparison=branch_comparison,
        inventory_insights=InventoryInsights(
            tracked_items=len(inv_rows),
            low_stock_items=low_count,
            out_of_stock_items=out_count,
            alerts=alerts[:20],
        ),
    )


async def list_orders_report(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    branch_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaginatedOrdersReport:
    scope_ids = _resolve_scope_branch_ids(ctx, branch_id)
    conds = [Order.tenant_id == ctx.tenant_id]
    if scope_ids is not None:
        conds.append(Order.branch_id.in_(scope_ids))
    conds.extend(_date_conditions(Order.created_at, date_from, date_to))

    stmt = select(Order).where(*conds)
    total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    offset = (page - 1) * page_size
    orders = (
        (await db.execute(stmt.order_by(Order.created_at.desc()).offset(offset).limit(page_size)))
        .scalars()
        .all()
    )

    return PaginatedOrdersReport(
        items=[
            OrderReportRow(
                id=o.id,
                order_number=o.order_number,
                branch_id=o.branch_id,
                branch_name=o.branch_name_snapshot,
                order_type=o.order_type.value,
                status=o.status.value,
                payment_method=o.payment_method.value,
                payment_status=o.payment_status.value,
                subtotal=o.subtotal,
                tax_amount=o.tax_amount,
                delivery_fee=o.delivery_fee,
                discount_amount=o.discount_amount,
                total_amount=o.total_amount,
                currency_code=o.currency_code,
                created_at=o.created_at,
            )
            for o in orders
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total > 0 else 1,
    )


async def export_orders_csv(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    branch_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    report = await list_orders_report(
        db,
        ctx=ctx,
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
        page=1,
        page_size=5000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "order_number",
            "branch_name",
            "order_type",
            "status",
            "payment_method",
            "payment_status",
            "subtotal",
            "tax_amount",
            "delivery_fee",
            "discount_amount",
            "total_amount",
            "currency_code",
            "created_at",
        ]
    )
    for row in report.items:
        writer.writerow(
            [
                row.order_number,
                row.branch_name,
                row.order_type,
                row.status,
                row.payment_method,
                row.payment_status,
                f"{row.subtotal:.2f}",
                f"{row.tax_amount:.2f}",
                f"{row.delivery_fee:.2f}",
                f"{row.discount_amount:.2f}",
                f"{row.total_amount:.2f}",
                row.currency_code,
                row.created_at.isoformat(),
            ]
        )
    return buf.getvalue()


async def get_platform_admin_analytics(
    db: AsyncSession,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> PlatformAnalyticsOverview:
    # Tenant & application counts
    t_row = (
        await db.execute(
            select(
                func.count(Tenant.id),
                func.coalesce(
                    func.sum(case((Tenant.status == TenantStatus.ACTIVE, 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Tenant.status == TenantStatus.SUSPENDED, 1), else_=0)), 0
                ),
            )
        )
    ).one()

    app_rows = dict(
        (
            await db.execute(
                select(RestaurantApplication.status, func.count(RestaurantApplication.id)).group_by(
                    RestaurantApplication.status
                )
            )
        ).all()
    )
    total_branches = int((await db.execute(select(func.count(Branch.id)))).scalar_one())

    ord_conds = _date_conditions(Order.created_at, date_from, date_to)
    is_paid = Order.status.in_(_NON_CANCELLED_STATUSES) & Order.payment_status.in_(
        _RECOGNISED_PAID_STATUSES
    )
    ord_row = (
        await db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid, 1), else_=0)), 0),
                func.coalesce(func.sum(case((is_paid, Order.total_amount), else_=0)), 0),
            ).where(*ord_conds)
        )
    ).one()

    tx_conds = _date_conditions(PaymentTransaction.created_at, date_from, date_to)
    tx_rows = dict(
        (
            await db.execute(
                select(PaymentTransaction.status, func.count(PaymentTransaction.id))
                .where(*tx_conds)
                .group_by(PaymentTransaction.status)
            )
        ).all()
    )

    # Per-restaurant activity summary (zero customer PII)
    branch_counts = dict(
        (
            await db.execute(
                select(Branch.tenant_id, func.count(Branch.id)).group_by(Branch.tenant_id)
            )
        ).all()
    )
    act_rows = (
        await db.execute(
            select(
                Tenant.id,
                Tenant.name,
                Tenant.status,
                func.count(Order.id),
                func.coalesce(func.sum(case((is_paid, Order.total_amount), else_=0)), 0),
            )
            .select_from(Tenant)
            .outerjoin(
                Order,
                (Order.tenant_id == Tenant.id)
                & (
                    Order.created_at >= datetime.combine(date_from, time.min, tzinfo=UTC)
                    if date_from is not None
                    else True
                )
                & (
                    Order.created_at
                    < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
                    if date_to is not None
                    else True
                ),
            )
            .group_by(Tenant.id, Tenant.name, Tenant.status)
            .order_by(
                func.coalesce(func.sum(case((is_paid, Order.total_amount), else_=0)), 0).desc()
            )
            .limit(50)
        )
    ).all()

    return PlatformAnalyticsOverview(
        total_restaurants=int(t_row[0] or 0),
        active_restaurants=int(t_row[1] or 0),
        suspended_restaurants=int(t_row[2] or 0),
        pending_applications=int(app_rows.get(RestaurantApplicationStatus.PENDING, 0)),
        approved_applications=int(app_rows.get(RestaurantApplicationStatus.APPROVED, 0)),
        rejected_applications=int(app_rows.get(RestaurantApplicationStatus.REJECTED, 0)),
        suspended_applications=int(app_rows.get(RestaurantApplicationStatus.SUSPENDED, 0)),
        total_branches=total_branches,
        platform_orders=int(ord_row[0] or 0),
        platform_paid_orders=int(ord_row[1] or 0),
        platform_paid_revenue=_money(ord_row[2]),
        captured_transactions=int(tx_rows.get(PaymentTransactionStatus.CAPTURED, 0)),
        failed_transactions=int(tx_rows.get(PaymentTransactionStatus.FAILED, 0)),
        restaurant_activity=[
            RestaurantActivityRow(
                tenant_id=tid,
                tenant_name=name,
                tenant_status=st.value if hasattr(st, "value") else str(st),
                branch_count=int(branch_counts.get(tid, 0)),
                order_count=int(ocnt or 0),
                paid_revenue=_money(prev),
            )
            for tid, name, st, ocnt, prev in act_rows
        ],
    )
