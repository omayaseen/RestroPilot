import type {
  InventoryAdjustmentReason,
  InventoryItemRecord,
  InventoryListResponse,
  PaginatedInventoryAdjustments,
} from "@/features/inventory/types/inventory";
import { apiRequest } from "@/lib/apiClient";

function basePath(tenantId: string, branchId: string): string {
  return `/tenants/${tenantId}/branches/${branchId}/inventory`;
}

export function fetchBranchInventory(
  tenantId: string,
  branchId: string,
): Promise<InventoryListResponse> {
  return apiRequest<InventoryListResponse>(basePath(tenantId, branchId));
}

export function upsertBranchInventory(
  tenantId: string,
  branchId: string,
  menuItemId: string,
  payload: {
    is_tracked: boolean;
    quantity_on_hand: number;
    low_stock_threshold: number;
    unit: string;
    auto_disable_on_zero: boolean;
    restore_availability: boolean;
    note?: string;
  },
): Promise<InventoryItemRecord> {
  return apiRequest<InventoryItemRecord>(`${basePath(tenantId, branchId)}/${menuItemId}`, {
    method: "PUT",
    body: payload,
  });
}

export function adjustBranchInventory(
  tenantId: string,
  branchId: string,
  menuItemId: string,
  payload: {
    reason: "manual_restock" | "manual_deduction" | "manual_set" | "spoilage";
    delta?: number;
    new_quantity?: number;
    restore_availability: boolean;
    note?: string;
  },
): Promise<InventoryItemRecord> {
  return apiRequest<InventoryItemRecord>(`${basePath(tenantId, branchId)}/${menuItemId}/adjust`, {
    method: "POST",
    body: payload,
  });
}

export function fetchInventoryAdjustments(
  tenantId: string,
  branchId: string,
  params?: { menu_item_id?: string; reason?: InventoryAdjustmentReason | ""; page?: number },
): Promise<PaginatedInventoryAdjustments> {
  const qs = new URLSearchParams();
  if (params?.menu_item_id) qs.set("menu_item_id", params.menu_item_id);
  if (params?.reason) qs.set("reason", params.reason);
  qs.set("page", String(params?.page ?? 1));
  qs.set("page_size", "20");
  return apiRequest<PaginatedInventoryAdjustments>(
    `${basePath(tenantId, branchId)}/adjustments?${qs.toString()}`,
  );
}
