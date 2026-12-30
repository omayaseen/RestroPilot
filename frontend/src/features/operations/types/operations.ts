import type {
  OrderDetail,
  OrderStatus,
  OrderType,
  PaymentStatus,
} from "@/features/marketplace/types/marketplace";

export interface PaginatedBranchOrdersResponse {
  items: OrderDetail[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface KdsOrdersResponse {
  branch_id: string;
  delay_threshold_minutes: number;
  incoming: OrderDetail[];
  preparing: OrderDetail[];
  ready: OrderDetail[];
}

export interface BranchOrderStatsResponse {
  branch_id: string;
  total_orders: number;
  active_orders: number;
  completed_orders: number;
  rejected_or_cancelled_orders: number;
  unpaid_orders: number;
  total_revenue: string;
  paid_revenue: string;
  counts_by_status: Record<string, number>;
  counts_by_order_type: Record<string, number>;
}

export interface BranchOrderFilters {
  statuses?: OrderStatus[];
  order_type?: OrderType | "";
  payment_status?: PaymentStatus | "";
  date_from?: string;
  date_to?: string;
  search?: string;
  page?: number;
  page_size?: number;
}
