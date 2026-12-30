import type {
  PaginatedOrdersReport,
  PlatformAnalyticsOverview,
  TenantAnalyticsOverview,
} from "@/features/analytics/types/analytics";
import { apiRequest } from "@/lib/apiClient";
import { getAccessToken } from "@/lib/authStorage";
import { env } from "@/lib/env";

function buildQuery(params: {
  branch_id?: string;
  date_from?: string;
  date_to?: string;
  granularity?: string;
  page?: number;
  page_size?: number;
}): string {
  const qs = new URLSearchParams();
  if (params.branch_id) qs.set("branch_id", params.branch_id);
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (params.granularity) qs.set("granularity", params.granularity);
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const str = qs.toString();
  return str ? `?${str}` : "";
}

export function fetchTenantAnalytics(
  tenantId: string,
  params: {
    branch_id?: string;
    date_from?: string;
    date_to?: string;
    granularity?: "daily" | "weekly" | "monthly";
  },
): Promise<TenantAnalyticsOverview> {
  return apiRequest<TenantAnalyticsOverview>(
    `/tenants/${tenantId}/analytics/overview${buildQuery(params)}`,
  );
}

export function fetchTenantOrdersReport(
  tenantId: string,
  params: {
    branch_id?: string;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  },
): Promise<PaginatedOrdersReport> {
  return apiRequest<PaginatedOrdersReport>(
    `/tenants/${tenantId}/analytics/orders-report${buildQuery(params)}`,
  );
}

export async function downloadTenantOrdersCsv(
  tenantId: string,
  params: { branch_id?: string; date_from?: string; date_to?: string },
): Promise<void> {
  const token = getAccessToken();
  const url = `${env.apiBaseUrl}/tenants/${tenantId}/analytics/export.csv${buildQuery(params)}`;
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error("Failed to export CSV report");
  }
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = "restropilot-orders-report.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objUrl);
}

export function fetchPlatformAnalytics(params?: {
  date_from?: string;
  date_to?: string;
}): Promise<PlatformAnalyticsOverview> {
  return apiRequest<PlatformAnalyticsOverview>(
    `/admin/analytics/overview${buildQuery(params ?? {})}`,
  );
}
