import type { OrderStatus, PaymentStatus } from "@/features/marketplace/types/marketplace";

export type DiningSectionType =
  | "indoor"
  | "outdoor"
  | "terrace"
  | "private_dining"
  | "bar"
  | "lounge"
  | "patio"
  | "other";

export type TableShape = "round" | "square" | "rectangle" | "oval" | "custom";

export type FacilityType =
  | "wall"
  | "door"
  | "window"
  | "partition"
  | "kitchen"
  | "reception"
  | "counter"
  | "restroom"
  | "bar"
  | "other";

export type FloorPlanVersionStatus = "draft" | "published" | "archived";

export type TableOperationalOverride = "occupied" | "cleaning" | "unavailable";

export type LiveTableStatus =
  | "available"
  | "reserved"
  | "occupied"
  | "awaiting_service"
  | "awaiting_payment"
  | "cleaning"
  | "unavailable";

export type TableStatusAction = "available" | "occupied" | "cleaning" | "unavailable";

export interface SnapshotFloor {
  id: string;
  name: string;
  width: number;
  height: number;
  canvas_settings: Record<string, unknown>;
  display_order: number;
  is_active: boolean;
}

export interface SnapshotSection {
  id: string;
  floor_id: string;
  name: string;
  section_type: DiningSectionType;
  pos_x: number;
  pos_y: number;
  width: number;
  height: number;
  visual_props: Record<string, unknown>;
  is_active: boolean;
}

export interface SnapshotTable {
  id: string;
  floor_id: string;
  section_id: string | null;
  table_number: string;
  capacity: number;
  shape: TableShape;
  pos_x: number;
  pos_y: number;
  width: number;
  height: number;
  rotation: number;
  description: string | null;
  visual_props: Record<string, unknown>;
  is_active: boolean;
}

export interface SnapshotElement {
  id: string;
  floor_id: string;
  element_type: FacilityType;
  label: string | null;
  pos_x: number;
  pos_y: number;
  width: number;
  height: number;
  rotation: number;
  visual_props: Record<string, unknown>;
}

export interface FloorPlanLayoutSnapshot {
  floors: SnapshotFloor[];
  sections: SnapshotSection[];
  tables: SnapshotTable[];
  elements: SnapshotElement[];
}

export interface FloorPlanVersionSummary {
  id: string;
  tenant_id: string;
  branch_id: string;
  version_number: number;
  status: FloorPlanVersionStatus;
  is_active_published: boolean;
  edit_revision: number;
  title: string | null;
  notes: string | null;
  restored_from_version_id: string | null;
  created_by_user_id: string | null;
  published_by_user_id: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  floor_count: number;
  table_count: number;
}

export interface FloorPlanVersionDetail extends FloorPlanVersionSummary {
  layout_snapshot: FloorPlanLayoutSnapshot;
}

export interface LiveTableOrderSummary {
  id: string;
  order_number: string;
  status: OrderStatus;
  payment_status: PaymentStatus;
  total_amount: string;
  currency_code: string;
  item_count: number;
  version: number;
  served_at: string | null;
  paid_at: string | null;
  customer_notes: string | null;
  table_label: string | null;
  created_at: string;
  status_updated_at: string;
}

export interface LiveTableReservationSummary {
  id: string;
  reference_code: string;
  status: string;
  customer_name: string;
  party_size: number;
  starts_at: string;
  ends_at: string;
  special_requests: string | null;
}

export interface LiveTableSessionSummary {
  id: string;
  opened_at: string;
  expires_at: string;
  guest_count: number | null;
  order_count: number;
}

export interface LiveTableStateResponse {
  table_id: string;
  floor_id: string;
  section_id: string | null;
  table_number: string;
  capacity: number;
  shape: TableShape;
  is_active: boolean;
  operational_status_override: TableOperationalOverride | null;
  live_status: LiveTableStatus;
  active_orders: LiveTableOrderSummary[];
  active_reservation: LiveTableReservationSummary | null;
  upcoming_reservations: LiveTableReservationSummary[];
  active_session: LiveTableSessionSummary | null;
}

export interface LiveFloorPlanResponse {
  branch_id: string;
  tenant_id: string;
  published_version: FloorPlanVersionSummary | null;
  layout: FloorPlanLayoutSnapshot;
  tables: LiveTableStateResponse[];
  status_counts: Record<string, number>;
  generated_at: string;
}

export type CanvasSelectionKind = "table" | "section" | "element";

export interface CanvasSelectionItem {
  kind: CanvasSelectionKind;
  id: string;
}

export const LIVE_STATUS_META: Record<
  LiveTableStatus,
  { label: string; fill: string; stroke: string; badgeClass: string }
> = {
  available: {
    label: "Available",
    fill: "#ecfdf5",
    stroke: "#059669",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-700",
  },
  reserved: {
    label: "Reserved",
    fill: "#eef2ff",
    stroke: "#4f46e5",
    badgeClass: "border-indigo-200 bg-indigo-50 text-indigo-700",
  },
  occupied: {
    label: "Occupied",
    fill: "#eff6ff",
    stroke: "#1e3a8a",
    badgeClass: "border-blue-200 bg-blue-50 text-blue-800",
  },
  awaiting_service: {
    label: "Awaiting Service",
    fill: "#fffbeb",
    stroke: "#d97706",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
  },
  awaiting_payment: {
    label: "Awaiting Payment",
    fill: "#fdf2f8",
    stroke: "#db2777",
    badgeClass: "border-pink-200 bg-pink-50 text-pink-700",
  },
  cleaning: {
    label: "Cleaning",
    fill: "#ecfeff",
    stroke: "#0891b2",
    badgeClass: "border-cyan-200 bg-cyan-50 text-cyan-700",
  },
  unavailable: {
    label: "Unavailable",
    fill: "#f5f5f4",
    stroke: "#a8a29e",
    badgeClass: "border-slate-200 bg-slate-100 text-slate-600",
  },
};

export const SECTION_TYPE_LABELS: Record<DiningSectionType, string> = {
  indoor: "Indoor",
  outdoor: "Outdoor",
  terrace: "Terrace",
  private_dining: "Private Dining",
  bar: "Bar",
  lounge: "Lounge",
  patio: "Patio",
  other: "Other",
};

export const FACILITY_TYPE_LABELS: Record<FacilityType, string> = {
  wall: "Wall",
  door: "Door",
  window: "Window",
  partition: "Partition",
  kitchen: "Kitchen",
  reception: "Reception",
  counter: "Counter",
  restroom: "Restroom",
  bar: "Bar",
  other: "Other",
};
