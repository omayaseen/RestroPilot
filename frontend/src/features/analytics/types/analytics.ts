export interface SalesPoint {
  period: string;
  order_count: number;
  paid_order_count: number;
  paid_revenue: string;
  gross_order_value: string;
}

export interface OrderTypeMetric {
  order_type: string;
  order_count: number;
  paid_revenue: string;
}

export interface StatusMetric {
  status: string;
  order_count: number;
}

export interface PaymentMethodMetric {
  payment_method: string;
  order_count: number;
  paid_amount: string;
  unpaid_amount: string;
}

export interface MenuItemPerformance {
  menu_item_id: string;
  item_name: string;
  quantity_sold: number;
  revenue: string;
}

export interface BranchComparisonMetric {
  branch_id: string;
  branch_name: string;
  branch_code: string;
  total_orders: number;
  paid_orders: number;
  paid_revenue: string;
  average_order_value: string;
}

export interface InventoryAlertRow {
  branch_name: string;
  item_name: string;
  quantity_on_hand: number;
  threshold: number;
  status: "low_stock" | "out_of_stock";
}

export interface TenantAnalyticsOverview {
  tenant_id: string;
  scoped_branch_id: string | null;
  granularity: "daily" | "weekly" | "monthly";
  recognised_paid_revenue: string;
  gross_order_value: string;
  unpaid_amount: string;
  refunded_amount: string;
  tax_collected: string;
  discounts_total: string;
  total_orders: number;
  paid_orders: number;
  cancelled_or_rejected_orders: number;
  average_order_value: string;
  sales_series: SalesPoint[];
  sales_by_order_type: OrderTypeMetric[];
  order_status_distribution: StatusMetric[];
  payment_method_breakdown: PaymentMethodMetric[];
  best_selling_items: MenuItemPerformance[];
  least_selling_items: MenuItemPerformance[];
  branch_comparison: BranchComparisonMetric[];
  inventory_insights: {
    tracked_items: number;
    low_stock_items: number;
    out_of_stock_items: number;
    alerts: InventoryAlertRow[];
  };
}

export interface OrderReportRow {
  id: string;
  order_number: string;
  branch_id: string;
  branch_name: string;
  order_type: string;
  status: string;
  payment_method: string;
  payment_status: string;
  subtotal: string;
  tax_amount: string;
  delivery_fee: string;
  discount_amount: string;
  total_amount: string;
  currency_code: string;
  created_at: string;
}

export interface PaginatedOrdersReport {
  items: OrderReportRow[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformAnalyticsOverview {
  total_restaurants: number;
  active_restaurants: number;
  suspended_restaurants: number;
  pending_applications: number;
  approved_applications: number;
  rejected_applications: number;
  suspended_applications: number;
  total_branches: number;
  platform_orders: number;
  platform_paid_orders: number;
  platform_paid_revenue: string;
  captured_transactions: number;
  failed_transactions: number;
  restaurant_activity: Array<{
    tenant_id: string;
    tenant_name: string;
    tenant_status: string;
    branch_count: number;
    order_count: number;
    paid_revenue: string;
  }>;
}
