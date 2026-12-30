import type { OrderDetail, OrderStatus } from "@/features/marketplace/types/marketplace";
import type {
  BranchOrderFilters,
  BranchOrderStatsResponse,
  KdsOrdersResponse,
  PaginatedBranchOrdersResponse,
} from "@/features/operations/types/operations";
import { apiRequest } from "@/lib/apiClient";

export function fetchBranchOrders(
  tenantId: string,
  branchId: string,
  filters: BranchOrderFilters = {},
): Promise<PaginatedBranchOrdersResponse> {
  const qs = new URLSearchParams();
  if (filters.statuses?.length) {
    for (const s of filters.statuses) qs.append("status", s);
  }
  if (filters.order_type) qs.set("order_type", filters.order_type);
  if (filters.payment_status) qs.set("payment_status", filters.payment_status);
  if (filters.date_from) qs.set("date_from", filters.date_from);
  if (filters.date_to) qs.set("date_to", filters.date_to);
  if (filters.search?.trim()) qs.set("search", filters.search.trim());
  qs.set("page", String(filters.page ?? 1));
  qs.set("page_size", String(filters.page_size ?? 20));
  return apiRequest<PaginatedBranchOrdersResponse>(
    `/tenants/${tenantId}/branches/${branchId}/orders?${qs.toString()}`,
  );
}

export function fetchKdsOrders(tenantId: string, branchId: string): Promise<KdsOrdersResponse> {
  return apiRequest<KdsOrdersResponse>(`/tenants/${tenantId}/branches/${branchId}/orders/kds`);
}

export function fetchBranchOrderStats(
  tenantId: string,
  branchId: string,
  params?: { date_from?: string; date_to?: string },
): Promise<BranchOrderStatsResponse> {
  const qs = new URLSearchParams();
  if (params?.date_from) qs.set("date_from", params.date_from);
  if (params?.date_to) qs.set("date_to", params.date_to);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<BranchOrderStatsResponse>(
    `/tenants/${tenantId}/branches/${branchId}/orders/stats${query}`,
  );
}

export function transitionBranchOrder(
  tenantId: string,
  branchId: string,
  orderId: string,
  payload: { target_status: OrderStatus; note?: string; expected_version?: number },
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(
    `/tenants/${tenantId}/branches/${branchId}/orders/${orderId}/transition`,
    { method: "POST", body: payload },
  );
}

export function confirmBranchOrderPayment(
  tenantId: string,
  branchId: string,
  orderId: string,
  payload?: { note?: string; expected_version?: number },
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(
    `/tenants/${tenantId}/branches/${branchId}/orders/${orderId}/confirm-payment`,
    { method: "POST", body: payload ?? {} },
  );
}

export function markBranchOrderServed(
  tenantId: string,
  branchId: string,
  orderId: string,
  payload?: { note?: string; expected_version?: number },
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(
    `/tenants/${tenantId}/branches/${branchId}/orders/${orderId}/mark-served`,
    { method: "POST", body: payload ?? {} },
  );
}
