import type { OptionGroupType } from "@/features/menus/types/menu";
import type { DayOperatingHours } from "@/features/restaurants/types/restaurant";

export type OrderType = "dine_in" | "takeaway" | "delivery";
export type OrderStatus =
  | "placed"
  | "accepted"
  | "rejected"
  | "preparing"
  | "ready"
  | "out_for_delivery"
  | "delivered"
  | "completed"
  | "cancelled";
export type PaymentMethod = "pay_at_counter" | "cash_on_delivery" | "pending_online";
export type PaymentStatus =
  | "pending_payment"
  | "pay_at_counter"
  | "pay_on_delivery"
  | "paid"
  | "failed"
  | "refunded"
  | "partially_refunded";

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  placed: "Placed",
  accepted: "Accepted",
  rejected: "Rejected",
  preparing: "Preparing",
  ready: "Ready",
  out_for_delivery: "Out for Delivery",
  delivered: "Delivered",
  completed: "Completed",
  cancelled: "Cancelled",
};

export interface OrderStatusHistoryEntry {
  id: string;
  from_status: OrderStatus | null;
  to_status: OrderStatus;
  changed_by_user_id: string | null;
  changed_by_name_snapshot: string | null;
  changed_by_role: string | null;
  note: string | null;
  created_at: string;
}

export const ORDER_TYPE_LABELS: Record<OrderType, string> = {
  dine_in: "Dine-in",
  takeaway: "Takeaway",
  delivery: "Delivery",
};

export const PAYMENT_METHOD_LABELS: Record<PaymentMethod, string> = {
  pay_at_counter: "Pay at Counter",
  cash_on_delivery: "Cash on Delivery",
  pending_online: "Pending Online Payment",
};

export interface PublicBrandSummary {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  logo_url: string | null;
  cuisine_types: string[];
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  active_branch_count: number;
  ordering_branch_count: number;
  cities: string[];
  supported_order_types: OrderType[];
}

export interface PublicBranchSummary {
  id: string;
  name: string;
  code: string;
  timezone: string;
  address_line: string | null;
  city: string | null;
  state_region: string | null;
  postal_code: string | null;
  country_code: string | null;
  contact_phone: string | null;
  operating_hours: Record<string, DayOperatingHours>;
  is_ordering_enabled: boolean;
  supports_dine_in: boolean;
  supports_takeaway: boolean;
  supports_delivery: boolean;
  currency_code: string;
  tax_rate_percent: number;
  delivery_fee: string;
  default_prep_time_minutes: number;
  min_order_amount: string | null;
}

export interface PublicBrandDetail {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  logo_url: string | null;
  cuisine_types: string[];
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  branches: PublicBranchSummary[];
}

export interface CartIssue {
  line_index: number | null;
  menu_item_id: string | null;
  code: string;
  message: string;
  previous_unit_price: string | null;
  current_unit_price: string | null;
}

export interface CartQuotedLine {
  line_index: number;
  menu_item_id: string;
  item_name: string;
  quantity: number;
  base_unit_price: string;
  options_total: string;
  unit_price: string;
  line_total: string;
  item_notes: string | null;
  selected_options: Array<{
    option_id: string;
    group_id: string;
    group_name: string;
    group_type: OptionGroupType;
    name: string;
    price_adjustment: string;
  }>;
}

export interface CartQuoteResponse {
  is_valid: boolean;
  branch_id: string;
  branch_name: string;
  order_type: OrderType;
  currency_code: string;
  subtotal: string;
  tax_rate_percent: string;
  tax_amount: string;
  delivery_fee: string;
  discount_amount: string;
  total_amount: string;
  min_order_amount: string | null;
  items: CartQuotedLine[];
  issues: CartIssue[];
}

export interface OrderItemOptionSnapshot {
  id: string;
  menu_option_id: string;
  group_name_snapshot: string;
  group_type_snapshot: OptionGroupType;
  option_name_snapshot: string;
  price_adjustment_snapshot: string;
}

export interface OrderItemSnapshot {
  id: string;
  menu_item_id: string;
  item_name_snapshot: string;
  item_description_snapshot: string | null;
  item_version_snapshot: number;
  base_unit_price_snapshot: string;
  options_total_snapshot: string;
  unit_price_snapshot: string;
  quantity: number;
  line_total: string;
  item_notes: string | null;
  options: OrderItemOptionSnapshot[];
}

export interface OrderSummary {
  id: string;
  order_number: string;
  tenant_id: string;
  brand_id: string;
  branch_id: string;
  brand_name_snapshot: string;
  branch_name_snapshot: string;
  branch_code_snapshot: string;
  order_type: OrderType;
  status: OrderStatus;
  version: number;
  status_updated_at: string;
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  paid_at: string | null;
  served_at: string | null;
  table_label: string | null;
  table_session_id?: string | null;
  is_guest_order?: boolean;
  guest_name?: string | null;
  currency_code: string;
  subtotal: string;
  tax_amount: string;
  delivery_fee: string;
  discount_amount: string;
  total_amount: string;
  item_count: number;
  created_at: string;
}

export interface OrderDetail extends OrderSummary {
  customer_user_id: string | null;
  tax_rate_percent: string;
  table_id: string | null;
  dine_in_info: Record<string, unknown>;
  delivery_address: Record<string, unknown>;
  pickup_info: Record<string, unknown>;
  customer_notes: string | null;
  updated_at: string;
  items: OrderItemSnapshot[];
  status_history: OrderStatusHistoryEntry[];
}
