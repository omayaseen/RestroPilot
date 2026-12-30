import type {
  FloorPlanLayoutSnapshot,
  FloorPlanVersionDetail,
  FloorPlanVersionSummary,
  LiveFloorPlanResponse,
  LiveTableStateResponse,
  TableStatusAction,
} from "@/features/floorPlan/types/floorPlan";
import { apiRequest } from "@/lib/apiClient";

function basePath(tenantId: string, branchId: string): string {
  return `/tenants/${tenantId}/branches/${branchId}/floor-plan`;
}

export function fetchFloorPlanVersions(
  tenantId: string,
  branchId: string,
): Promise<FloorPlanVersionSummary[]> {
  return apiRequest<FloorPlanVersionSummary[]>(`${basePath(tenantId, branchId)}/versions`);
}

export function fetchFloorPlanVersion(
  tenantId: string,
  branchId: string,
  versionId: string,
): Promise<FloorPlanVersionDetail> {
  return apiRequest<FloorPlanVersionDetail>(
    `${basePath(tenantId, branchId)}/versions/${versionId}`,
  );
}

export function createFloorPlanDraft(
  tenantId: string,
  branchId: string,
  payload?: {
    title?: string;
    notes?: string;
    source_version_id?: string;
    layout_snapshot?: FloorPlanLayoutSnapshot;
  },
): Promise<FloorPlanVersionDetail> {
  return apiRequest<FloorPlanVersionDetail>(`${basePath(tenantId, branchId)}/draft`, {
    method: "POST",
    body: payload ?? {},
  });
}

export function updateFloorPlanDraft(
  tenantId: string,
  branchId: string,
  versionId: string,
  payload: {
    expected_edit_revision: number;
    title?: string | null;
    notes?: string | null;
    layout_snapshot: FloorPlanLayoutSnapshot;
  },
): Promise<FloorPlanVersionDetail> {
  return apiRequest<FloorPlanVersionDetail>(
    `${basePath(tenantId, branchId)}/versions/${versionId}`,
    {
      method: "PUT",
      body: payload,
    },
  );
}

export function publishFloorPlanVersion(
  tenantId: string,
  branchId: string,
  versionId: string,
  payload?: {
    expected_edit_revision?: number;
    title?: string;
    notes?: string;
  },
): Promise<FloorPlanVersionDetail> {
  return apiRequest<FloorPlanVersionDetail>(
    `${basePath(tenantId, branchId)}/versions/${versionId}/publish`,
    {
      method: "POST",
      body: payload ?? {},
    },
  );
}

export function restoreFloorPlanVersion(
  tenantId: string,
  branchId: string,
  versionId: string,
  payload: {
    title?: string;
    notes?: string;
    publish_immediately: boolean;
  },
): Promise<FloorPlanVersionDetail> {
  return apiRequest<FloorPlanVersionDetail>(
    `${basePath(tenantId, branchId)}/versions/${versionId}/restore`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function fetchLiveFloorPlan(
  tenantId: string,
  branchId: string,
): Promise<LiveFloorPlanResponse> {
  return apiRequest<LiveFloorPlanResponse>(`${basePath(tenantId, branchId)}/live`);
}

export function updateLiveTableStatus(
  tenantId: string,
  branchId: string,
  tableId: string,
  status: TableStatusAction,
): Promise<LiveTableStateResponse> {
  return apiRequest<LiveTableStateResponse>(
    `${basePath(tenantId, branchId)}/tables/${tableId}/status`,
    {
      method: "POST",
      body: { status },
    },
  );
}
