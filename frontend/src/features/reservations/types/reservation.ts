export type ReservationStatus =
  | "pending"
  | "confirmed"
  | "seated"
  | "completed"
  | "cancelled"
  | "no_show";

export type ReservationSource = "customer" | "staff" | "walk_in";

export interface BranchReservationConfig {
  duration_minutes: number;
  buffer_minutes: number;
  slot_interval_minutes: number;
  max_party_size: number;
  advance_days: number;
  auto_confirm: boolean;
  upcoming_window_minutes: number;
}

export interface TableOptionSummary {
  table_id: string;
  table_number: string;
  capacity: number;
  floor_id: string;
  floor_name: string;
  section_id: string | null;
  section_name: string | null;
}

export interface TableCombinationOption {
  table_ids: string[];
  table_numbers: string[];
  total_capacity: number;
  tables: TableOptionSummary[];
  scope: "single" | "same_section" | "same_floor" | "multi_floor";
}

export interface AvailabilitySlotResponse {
  start_time: string;
  end_time: string;
  starts_at: string;
  ends_at: string;
  duration_minutes: number;
  is_available: boolean;
  combinations: TableCombinationOption[];
}

export interface ReservationAvailabilityResponse {
  branch_id: string;
  branch_name: string;
  timezone: string;
  reservation_date: string;
  party_size: number;
  duration_minutes: number;
  buffer_minutes: number;
  is_closed: boolean;
  config: BranchReservationConfig;
  slots: AvailabilitySlotResponse[];
}

export interface ReservationTableSnapshot {
  table_id: string;
  table_number_snapshot: string;
  table_capacity_snapshot: number;
}

export interface ReservationRecord {
  id: string;
  tenant_id: string;
  brand_id: string;
  branch_id: string;
  customer_user_id: string | null;
  reference_code: string;
  source: ReservationSource;
  status: ReservationStatus;
  reservation_date: string;
  start_time: string;
  end_time: string;
  starts_at: string;
  ends_at: string;
  party_size: number;
  customer_name: string;
  customer_email: string | null;
  customer_phone: string;
  special_requests: string | null;
  staff_notes: string | null;
  brand_name_snapshot: string;
  branch_name_snapshot: string;
  confirmed_at: string | null;
  seated_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  no_show_at: string | null;
  cancellation_reason: string | null;
  last_modified_by_user_id: string | null;
  last_modified_by_name_snapshot: string | null;
  version: number;
  tables: ReservationTableSnapshot[];
  created_at: string;
  updated_at: string;
}

export const RESERVATION_STATUS_META: Record<
  ReservationStatus,
  { label: string; badgeClass: string }
> = {
  pending: {
    label: "Pending",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
  },
  confirmed: {
    label: "Confirmed",
    badgeClass: "border-indigo-200 bg-indigo-50 text-indigo-700",
  },
  seated: {
    label: "Seated",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-700",
  },
  completed: {
    label: "Completed",
    badgeClass: "border-slate-200 bg-slate-100 text-slate-700",
  },
  cancelled: {
    label: "Cancelled",
    badgeClass: "border-rose-200 bg-rose-50 text-rose-700",
  },
  no_show: {
    label: "No-Show",
    badgeClass: "border-blue-200 bg-blue-50 text-blue-800",
  },
};
