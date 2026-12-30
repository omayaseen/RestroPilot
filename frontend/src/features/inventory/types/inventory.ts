export type StockStatus = "untracked" | "in_stock" | "low_stock" | "out_of_stock";

export type InventoryAdjustmentReason =
  | "initial_setup"
  | "manual_restock"
  | "manual_deduction"
  | "manual_set"
  | "order_deduction"
  | "order_restore"
  | "spoilage";

export interface InventoryItemRecord {
  menu_item_id: string;
  item_name: string;
  category_name: string;
  base_is_available: boolean;
  effective_is_available: boolean;
  inventory_id: string | null;
  is_tracked: boolean;
  quantity_on_hand: number | null;
  low_stock_threshold: number | null;
  unit: string;
  auto_disable_on_zero: boolean;
  auto_disabled_by_stock: boolean;
  stock_status: StockStatus;
  updated_at: string | null;
}

export interface InventoryListResponse {
  branch_id: string;
  tracked_count: number;
  low_stock_count: number;
  out_of_stock_count: number;
  items: InventoryItemRecord[];
}

export interface InventoryAdjustmentRecord {
  id: string;
  inventory_id: string;
  branch_id: string;
  menu_item_id: string;
  item_name: string | null;
  order_id: string | null;
  reason: InventoryAdjustmentReason;
  quantity_delta: number;
  quantity_before: number;
  quantity_after: number;
  note: string | null;
  performed_by_user_id: string | null;
  performed_by_name_snapshot: string | null;
  created_at: string;
}

export interface PaginatedInventoryAdjustments {
  items: InventoryAdjustmentRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
