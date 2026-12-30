from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DbSession, TenantContext, require_branch_access
from app.modules.floor_plans import service
from app.modules.floor_plans.schemas import (
    DraftCreateRequest,
    DraftUpdateRequest,
    FloorCreateRequest,
    FloorPlanVersionDetail,
    FloorPlanVersionSummary,
    FloorResponse,
    FloorUpdateRequest,
    LiveFloorPlanResponse,
    LiveTableStateResponse,
    PublishVersionRequest,
    RestoreVersionRequest,
    SectionCreateRequest,
    SectionResponse,
    SectionUpdateRequest,
    TableCreateRequest,
    TableResponse,
    TableStatusUpdateRequest,
    TableUpdateRequest,
)
from app.modules.identity.models import RestaurantRole

floor_plan_router = APIRouter(
    prefix="/tenants/{tenant_id}/branches/{branch_id}/floor-plan",
    tags=["floor-plans"],
)

AnyBranchMember = Annotated[TenantContext, Depends(require_branch_access())]
OwnerOnly = Annotated[TenantContext, Depends(require_branch_access({RestaurantRole.OWNER}))]
TableOpsRoles = Annotated[
    TenantContext,
    Depends(
        require_branch_access({RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.WAITER})
    ),
]


# ---------------------------------------------------------------------------
# Floors
# ---------------------------------------------------------------------------


@floor_plan_router.get("/floors", response_model=list[FloorResponse])
async def list_floors(
    ctx: AnyBranchMember,
    db: DbSession,
    include_archived: Annotated[bool, Query()] = False,
) -> list[FloorResponse]:
    rows = await service.list_floors(db, ctx=ctx, include_archived=include_archived)
    return [FloorResponse.model_validate(r) for r in rows]


@floor_plan_router.post(
    "/floors",
    response_model=FloorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_floor(
    payload: FloorCreateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorResponse:
    row = await service.create_floor(db, ctx=ctx, payload=payload)
    return FloorResponse.model_validate(row)


@floor_plan_router.patch("/floors/{floor_id}", response_model=FloorResponse)
async def update_floor(
    floor_id: UUID,
    payload: FloorUpdateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorResponse:
    row = await service.update_floor(db, ctx=ctx, floor_id=floor_id, payload=payload)
    return FloorResponse.model_validate(row)


@floor_plan_router.delete("/floors/{floor_id}", response_model=FloorResponse)
async def archive_floor(
    floor_id: UUID,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorResponse:
    row = await service.archive_floor(db, ctx=ctx, floor_id=floor_id)
    return FloorResponse.model_validate(row)


# ---------------------------------------------------------------------------
# Dining Sections
# ---------------------------------------------------------------------------


@floor_plan_router.get("/sections", response_model=list[SectionResponse])
async def list_sections(
    ctx: AnyBranchMember,
    db: DbSession,
    floor_id: Annotated[UUID | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
) -> list[SectionResponse]:
    rows = await service.list_sections(
        db, ctx=ctx, floor_id=floor_id, include_archived=include_archived
    )
    return [SectionResponse.model_validate(r) for r in rows]


@floor_plan_router.post(
    "/sections",
    response_model=SectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_section(
    payload: SectionCreateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> SectionResponse:
    row = await service.create_section(db, ctx=ctx, payload=payload)
    return SectionResponse.model_validate(row)


@floor_plan_router.patch("/sections/{section_id}", response_model=SectionResponse)
async def update_section(
    section_id: UUID,
    payload: SectionUpdateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> SectionResponse:
    row = await service.update_section(db, ctx=ctx, section_id=section_id, payload=payload)
    return SectionResponse.model_validate(row)


@floor_plan_router.delete("/sections/{section_id}", response_model=SectionResponse)
async def archive_section(
    section_id: UUID,
    ctx: OwnerOnly,
    db: DbSession,
) -> SectionResponse:
    row = await service.archive_section(db, ctx=ctx, section_id=section_id)
    return SectionResponse.model_validate(row)


# ---------------------------------------------------------------------------
# Dining Tables
# ---------------------------------------------------------------------------


@floor_plan_router.get("/tables", response_model=list[TableResponse])
async def list_tables(
    ctx: AnyBranchMember,
    db: DbSession,
    floor_id: Annotated[UUID | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
) -> list[TableResponse]:
    rows = await service.list_tables(
        db, ctx=ctx, floor_id=floor_id, include_archived=include_archived
    )
    return [TableResponse.model_validate(r) for r in rows]


@floor_plan_router.post(
    "/tables",
    response_model=TableResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_table(
    payload: TableCreateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> TableResponse:
    row = await service.create_table(db, ctx=ctx, payload=payload)
    return TableResponse.model_validate(row)


@floor_plan_router.patch("/tables/{table_id}", response_model=TableResponse)
async def update_table(
    table_id: UUID,
    payload: TableUpdateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> TableResponse:
    row = await service.update_table(db, ctx=ctx, table_id=table_id, payload=payload)
    return TableResponse.model_validate(row)


@floor_plan_router.delete("/tables/{table_id}", response_model=TableResponse)
async def archive_table(
    table_id: UUID,
    ctx: OwnerOnly,
    db: DbSession,
) -> TableResponse:
    row = await service.archive_table(db, ctx=ctx, table_id=table_id)
    return TableResponse.model_validate(row)


@floor_plan_router.post("/tables/{table_id}/status", response_model=LiveTableStateResponse)
async def update_table_status(
    table_id: UUID,
    payload: TableStatusUpdateRequest,
    ctx: TableOpsRoles,
    db: DbSession,
) -> LiveTableStateResponse:
    return await service.update_table_operational_status(
        db, ctx=ctx, table_id=table_id, action=payload.status
    )


# ---------------------------------------------------------------------------
# Versioned Layout Management (Draft / Publish / Restore)
# ---------------------------------------------------------------------------


@floor_plan_router.get("/versions", response_model=list[FloorPlanVersionSummary])
async def list_versions(ctx: AnyBranchMember, db: DbSession) -> list[FloorPlanVersionSummary]:
    return await service.list_versions(db, ctx=ctx)


@floor_plan_router.get("/versions/{version_id}", response_model=FloorPlanVersionDetail)
async def get_version(
    version_id: UUID,
    ctx: AnyBranchMember,
    db: DbSession,
) -> FloorPlanVersionDetail:
    return await service.get_version_detail(db, ctx=ctx, version_id=version_id)


@floor_plan_router.post(
    "/draft",
    response_model=FloorPlanVersionDetail,
    status_code=status.HTTP_201_CREATED,
)
async def create_draft(
    payload: DraftCreateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorPlanVersionDetail:
    return await service.create_draft(db, ctx=ctx, payload=payload)


@floor_plan_router.put("/versions/{version_id}", response_model=FloorPlanVersionDetail)
async def update_draft(
    version_id: UUID,
    payload: DraftUpdateRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorPlanVersionDetail:
    return await service.update_draft(db, ctx=ctx, version_id=version_id, payload=payload)


@floor_plan_router.post("/versions/{version_id}/publish", response_model=FloorPlanVersionDetail)
async def publish_version(
    version_id: UUID,
    payload: PublishVersionRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorPlanVersionDetail:
    return await service.publish_version(db, ctx=ctx, version_id=version_id, payload=payload)


@floor_plan_router.post(
    "/versions/{version_id}/restore",
    response_model=FloorPlanVersionDetail,
    status_code=status.HTTP_201_CREATED,
)
async def restore_version(
    version_id: UUID,
    payload: RestoreVersionRequest,
    ctx: OwnerOnly,
    db: DbSession,
) -> FloorPlanVersionDetail:
    return await service.restore_version(db, ctx=ctx, version_id=version_id, payload=payload)


# ---------------------------------------------------------------------------
# Live Operations Mode
# ---------------------------------------------------------------------------


@floor_plan_router.get("/live", response_model=LiveFloorPlanResponse)
async def get_live_floor_plan(
    ctx: AnyBranchMember,
    db: DbSession,
) -> LiveFloorPlanResponse:
    return await service.get_live_floor_plan(db, ctx=ctx)
