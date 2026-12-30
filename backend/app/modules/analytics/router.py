from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.api.deps import DbSession, PlatformAdminUser, TenantContext, require_tenant_access
from app.modules.analytics import service
from app.modules.analytics.schemas import (
    PaginatedOrdersReport,
    PlatformAnalyticsOverview,
    TenantAnalyticsOverview,
)
from app.modules.identity.models import RestaurantRole

tenant_analytics_router = APIRouter(
    prefix="/tenants/{tenant_id}/analytics",
    tags=["Analytics"],
)
admin_analytics_router = APIRouter(
    prefix="/admin/analytics",
    tags=["Admin Analytics"],
)

AnalyticsRoles = Annotated[
    TenantContext,
    Depends(require_tenant_access({RestaurantRole.OWNER, RestaurantRole.MANAGER})),
]


@tenant_analytics_router.get("/overview", response_model=TenantAnalyticsOverview)
async def api_tenant_analytics_overview(
    ctx: AnalyticsRoles,
    db: DbSession,
    branch_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    granularity: Annotated[str, Query(pattern=r"^(daily|weekly|monthly)$")] = "daily",
) -> TenantAnalyticsOverview:
    return await service.get_tenant_analytics_overview(
        db,
        ctx=ctx,
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
        granularity=granularity,
    )


@tenant_analytics_router.get("/orders-report", response_model=PaginatedOrdersReport)
async def api_tenant_orders_report(
    ctx: AnalyticsRoles,
    db: DbSession,
    branch_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PaginatedOrdersReport:
    return await service.list_orders_report(
        db,
        ctx=ctx,
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@tenant_analytics_router.get("/export.csv")
async def api_tenant_analytics_csv(
    ctx: AnalyticsRoles,
    db: DbSession,
    branch_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> Response:
    csv_body = await service.export_orders_csv(
        db,
        ctx=ctx,
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
    )
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="restropilot-orders-report.csv"'},
    )


@admin_analytics_router.get("/overview", response_model=PlatformAnalyticsOverview)
async def api_platform_admin_analytics(
    _admin: PlatformAdminUser,
    db: DbSession,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> PlatformAnalyticsOverview:
    return await service.get_platform_admin_analytics(db, date_from=date_from, date_to=date_to)
