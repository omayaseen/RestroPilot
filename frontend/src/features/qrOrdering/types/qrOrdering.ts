import type { OrderStatus, PaymentStatus } from "@/features/marketplace/types/marketplace";

export type TableSessionStatus = "open" | "closed";

export interface QrCodeRecord {
  id: string;
  table_id: string;
  token: string;
  scan_path: string;
  is_active: boolean;
  created_at: string;
  revoked_at: string | null;
  last_scanned_at: string | null;
}

export interface SessionOrderSummary {
  id: string;
  order_number: string;
  status: OrderStatus;
  payment_status: PaymentStatus;
  total_amount: string;
  currency_code: string;
  item_count: number;
  created_at: string;
}

export interface TableSessionRecord {
  id: string;
  tenant_id: string;
  branch_id: string;
  table_id: string;
  table_number_snapshot: string;
  qr_code_id: string | null;
  reservation_id: string | null;
  status: TableSessionStatus;
  guest_count: number | null;
  opened_at: string;
  expires_at: string;
  closed_at: string | null;
  notes: string | null;
  order_count: number;
  total_amount: string;
  orders: SessionOrderSummary[];
}

export interface QrTableOverviewItem {
  table_id: string;
  table_number: string;
  capacity: number;
  floor_id: string;
  floor_name: string;
  section_name: string | null;
  is_active: boolean;
  active_qr: QrCodeRecord | null;
  open_session: TableSessionRecord | null;
}

export interface PublicQrContextResponse {
  qr_code_id: string;
  qr_token: string;
  brand_id: string;
  brand_name: string;
  brand_slug: string;
  brand_logo_url: string | null;
  branch_id: string;
  branch_name: string;
  branch_code: string;
  currency_code: string;
  is_ordering_enabled: boolean;
  supports_dine_in: boolean;
  table_id: string;
  table_number: string;
  capacity: number;
  floor_name: string;
  section_name: string | null;
  open_session_id: string | null;
  open_session_order_count: number;
}

export interface PublicQrSessionResponse {
  session_token: string;
  session: TableSessionRecord;
  brand_slug: string;
  brand_name: string;
  branch_id: string;
  branch_name: string;
  currency_code: string;
  table_id: string;
  table_number: string;
}
