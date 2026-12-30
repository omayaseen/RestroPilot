import type { OrderDetail, PaymentMethod } from "@/features/marketplace/types/marketplace";
import type {
  PublicQrContextResponse,
  PublicQrSessionResponse,
  QrCodeRecord,
  QrTableOverviewItem,
  TableSessionRecord,
} from "@/features/qrOrdering/types/qrOrdering";
import { apiRequest } from "@/lib/apiClient";

// Public QR endpoints

export function fetchPublicQrContext(qrToken: string): Promise<PublicQrContextResponse> {
  return apiRequest<PublicQrContextResponse>(`/public/qr/${encodeURIComponent(qrToken)}`, {
    skipAuth: true,
  });
}

export function openOrJoinQrSession(qrToken: string): Promise<PublicQrSessionResponse> {
  return apiRequest<PublicQrSessionResponse>(`/public/qr/${encodeURIComponent(qrToken)}/session`, {
    method: "POST",
  });
}

export function fetchPublicQrSession(sessionToken: string): Promise<PublicQrSessionResponse> {
  return apiRequest<PublicQrSessionResponse>(
    `/public/qr/sessions/${encodeURIComponent(sessionToken)}`,
    { skipAuth: true },
  );
}

export function placeGuestQrOrder(payload: {
  branch_id: string;
  qr_session_token: string;
  payment_method?: PaymentMethod;
  items: Array<{
    menu_item_id: string;
    quantity: number;
    selected_option_ids: string[];
    item_notes?: string | null;
    expected_unit_price?: string | null;
  }>;
  guest_name?: string;
  guest_count?: number;
  customer_notes?: string;
  idempotency_key: string;
}): Promise<OrderDetail> {
  return apiRequest<OrderDetail>("/public/qr/orders", {
    method: "POST",
    body: payload,
    headers: { "Idempotency-Key": payload.idempotency_key },
  });
}

export function fetchGuestQrOrder(
  sessionToken: string,
  orderId: string,
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(
    `/public/qr/sessions/${encodeURIComponent(sessionToken)}/orders/${encodeURIComponent(orderId)}`,
    { skipAuth: true },
  );
}

// Staff QR & Session endpoints

function staffBase(tenantId: string, branchId: string): string {
  return `/tenants/${tenantId}/branches/${branchId}/qr`;
}

export function fetchQrTables(tenantId: string, branchId: string): Promise<QrTableOverviewItem[]> {
  return apiRequest<QrTableOverviewItem[]>(`${staffBase(tenantId, branchId)}/tables`);
}

export function generateTableQr(
  tenantId: string,
  branchId: string,
  tableId: string,
): Promise<QrCodeRecord> {
  return apiRequest<QrCodeRecord>(`${staffBase(tenantId, branchId)}/tables/${tableId}/generate`, {
    method: "POST",
  });
}

export function revokeTableQr(
  tenantId: string,
  branchId: string,
  tableId: string,
): Promise<QrCodeRecord> {
  return apiRequest<QrCodeRecord>(`${staffBase(tenantId, branchId)}/tables/${tableId}/revoke`, {
    method: "POST",
  });
}

export function fetchBranchTableSessions(
  tenantId: string,
  branchId: string,
  includeClosed = false,
): Promise<TableSessionRecord[]> {
  const qs = includeClosed ? "?include_closed=true" : "";
  return apiRequest<TableSessionRecord[]>(`${staffBase(tenantId, branchId)}/sessions${qs}`);
}

export function openStaffTableSession(
  tenantId: string,
  branchId: string,
  tableId: string,
  payload?: { guest_count?: number; reservation_id?: string; notes?: string },
): Promise<TableSessionRecord> {
  return apiRequest<TableSessionRecord>(
    `${staffBase(tenantId, branchId)}/tables/${tableId}/sessions/open`,
    { method: "POST", body: payload ?? {} },
  );
}

export function closeStaffTableSession(
  tenantId: string,
  branchId: string,
  sessionId: string,
): Promise<TableSessionRecord> {
  return apiRequest<TableSessionRecord>(
    `${staffBase(tenantId, branchId)}/sessions/${sessionId}/close`,
    { method: "POST" },
  );
}
