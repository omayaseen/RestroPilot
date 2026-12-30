import type {
  ReservationAvailabilityResponse,
  ReservationRecord,
  ReservationSource,
  ReservationStatus,
} from "@/features/reservations/types/reservation";
import { apiRequest } from "@/lib/apiClient";

export function fetchReservationAvailability(
  branchId: string,
  params: { date: string; party_size: number; duration_minutes?: number },
): Promise<ReservationAvailabilityResponse> {
  const qs = new URLSearchParams({
    date: params.date,
    party_size: String(params.party_size),
  });
  if (params.duration_minutes) qs.set("duration_minutes", String(params.duration_minutes));
  return apiRequest<ReservationAvailabilityResponse>(
    `/public/branches/${branchId}/reservations/availability?${qs.toString()}`,
    { skipAuth: true },
  );
}

export function createCustomerReservation(payload: {
  branch_id: string;
  reservation_date: string;
  start_time: string;
  party_size: number;
  duration_minutes?: number;
  preferred_table_ids?: string[];
  customer_name: string;
  customer_email?: string;
  customer_phone: string;
  special_requests?: string;
}): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>("/reservations", {
    method: "POST",
    body: payload,
  });
}

export function fetchMyReservations(): Promise<ReservationRecord[]> {
  return apiRequest<ReservationRecord[]>("/reservations/me");
}

export function cancelMyReservation(
  reservationId: string,
  reason?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(`/reservations/${reservationId}/cancel`, {
    method: "POST",
    body: reason ? { reason } : {},
  });
}

// Staff APIs

export function fetchBranchReservations(
  tenantId: string,
  branchId: string,
  params?: {
    view?: "day" | "week" | "all";
    date?: string;
    status?: ReservationStatus | "";
    search?: string;
  },
): Promise<ReservationRecord[]> {
  const qs = new URLSearchParams();
  if (params?.view) qs.set("view", params.view);
  if (params?.date) qs.set("date", params.date);
  if (params?.status) qs.set("status", params.status);
  if (params?.search?.trim()) qs.set("search", params.search.trim());
  const q = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<ReservationRecord[]>(
    `/tenants/${tenantId}/branches/${branchId}/reservations${q}`,
  );
}

export function createStaffReservation(
  tenantId: string,
  branchId: string,
  payload: {
    reservation_date: string;
    start_time: string;
    party_size: number;
    duration_minutes?: number;
    table_ids?: string[];
    customer_name: string;
    customer_email?: string;
    customer_phone: string;
    special_requests?: string;
    staff_notes?: string;
    source: ReservationSource;
    seat_immediately?: boolean;
  },
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(`/tenants/${tenantId}/branches/${branchId}/reservations`, {
    method: "POST",
    body: payload,
  });
}

export function assignReservationTables(
  tenantId: string,
  branchId: string,
  reservationId: string,
  tableIds: string[],
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/tables`,
    { method: "PATCH", body: { table_ids: tableIds } },
  );
}

export function confirmBranchReservation(
  tenantId: string,
  branchId: string,
  reservationId: string,
  staffNotes?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/confirm`,
    { method: "POST", body: staffNotes ? { staff_notes: staffNotes } : {} },
  );
}

export function cancelBranchReservation(
  tenantId: string,
  branchId: string,
  reservationId: string,
  reason?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/cancel`,
    { method: "POST", body: reason ? { reason } : {} },
  );
}

export function seatBranchReservation(
  tenantId: string,
  branchId: string,
  reservationId: string,
  staffNotes?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/seat`,
    { method: "POST", body: staffNotes ? { staff_notes: staffNotes } : {} },
  );
}

export function completeBranchReservation(
  tenantId: string,
  branchId: string,
  reservationId: string,
  staffNotes?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/complete`,
    { method: "POST", body: staffNotes ? { staff_notes: staffNotes } : {} },
  );
}

export function markBranchReservationNoShow(
  tenantId: string,
  branchId: string,
  reservationId: string,
  staffNotes?: string,
): Promise<ReservationRecord> {
  return apiRequest<ReservationRecord>(
    `/tenants/${tenantId}/branches/${branchId}/reservations/${reservationId}/no-show`,
    { method: "POST", body: staffNotes ? { staff_notes: staffNotes } : {} },
  );
}
