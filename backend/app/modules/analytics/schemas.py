from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class SalesPoint(BaseModel):
    period: str
    order_count: int
    paid_order_count: int
    paid_revenue: Decimal
    gross_order_value: Decimal


class OrderTypeMetric(BaseModel):
    order_type: str
    order_count: int
    paid_revenue: Decimal


class StatusMetric(BaseModel):
    status: str
    order_count: int


class PaymentMethodMetric(BaseModel):
    payment_method: str
    order_count: int
    paid_amount: Decimal
    unpaid_amount: Decimal


class MenuItemPerformance(BaseModel):
    menu_item_id: UUID
    item_name: str
    quantity_sold: int
    revenue: Decimal


class BranchComparisonMetric(BaseModel):
    branch_id: UUID
    branch_name: str
    branch_code: str
    total_orders: int
    paid_orders: int
    paid_revenue: Decimal
    average_order_value: Decimal


class InventoryInsights(BaseModel):
    tracked_items: int
    low_stock_items: int
    out_of_stock_items: int
    alerts: list[dict] = Field(default_factory=list)


class TenantAnalyticsOverview(BaseModel):
    tenant_id: UUID
    scoped_branch_id: UUID | None
    granularity: str
    recognised_paid_revenue: Decimal
    gross_order_value: Decimal
    unpaid_amount: Decimal
    refunded_amount: Decimal
    tax_collected: Decimal
    discounts_total: Decimal
    total_orders: int
    paid_orders: int
    cancelled_or_rejected_orders: int
    average_order_value: Decimal
    sales_series: list[SalesPoint]
    sales_by_order_type: list[OrderTypeMetric]
    order_status_distribution: list[StatusMetric]
    payment_method_breakdown: list[PaymentMethodMetric]
    best_selling_items: list[MenuItemPerformance]
    least_selling_items: list[MenuItemPerformance]
    branch_comparison: list[BranchComparisonMetric]
    inventory_insights: InventoryInsights


class OrderReportRow(BaseModel):
    id: UUID
    order_number: str
    branch_id: UUID
    branch_name: str
    order_type: str
    status: str
    payment_method: str
    payment_status: str
    subtotal: Decimal
    tax_amount: Decimal
    delivery_fee: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    currency_code: str
    created_at: datetime


class PaginatedOrdersReport(BaseModel):
    items: list[OrderReportRow]
    total: int
    page: int
    page_size: int
    total_pages: int


class RestaurantActivityRow(BaseModel):
    tenant_id: UUID
    tenant_name: str
    tenant_status: str
    branch_count: int
    order_count: int
    paid_revenue: Decimal


class PlatformAnalyticsOverview(BaseModel):
    total_restaurants: int
    active_restaurants: int
    suspended_restaurants: int
    pending_applications: int
    approved_applications: int
    rejected_applications: int
    suspended_applications: int
    total_branches: int
    platform_orders: int
    platform_paid_orders: int
    platform_paid_revenue: Decimal
    captured_transactions: int
    failed_transactions: int
    restaurant_activity: list[RestaurantActivityRow]
