import type {
  BranchEffectiveMenuResponse,
  ValidateSelectionResponse,
} from "@/features/menus/types/menu";
import type {
  CartQuoteResponse,
  OrderDetail,
  OrderSummary,
  OrderType,
  PaymentMethod,
  PublicBrandDetail,
  PublicBrandSummary,
} from "@/features/marketplace/types/marketplace";
import { apiRequest } from "@/lib/apiClient";

export function fetchPublicBrands(params?: {
  q?: string;
  cuisine?: string;
  city?: string;
  available_only?: boolean;
  order_type?: OrderType | "";
}): Promise<PublicBrandSummary[]> {
  const qs = new URLSearchParams();
  if (params?.q?.trim()) qs.set("q", params.q.trim());
  if (params?.cuisine?.trim()) qs.set("cuisine", params.cuisine.trim());
  if (params?.city?.trim()) qs.set("city", params.city.trim());
  if (params?.available_only) qs.set("available_only", "true");
  if (params?.order_type) qs.set("order_type", params.order_type);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<PublicBrandSummary[]>(`/public/brands${query}`, { skipAuth: true });
}

export function fetchPublicBrand(slug: string): Promise<PublicBrandDetail> {
  return apiRequest<PublicBrandDetail>(`/public/brands/${encodeURIComponent(slug)}`, {
    skipAuth: true,
  });
}

export function fetchPublicBranchMenu(branchId: string): Promise<BranchEffectiveMenuResponse> {
  return apiRequest<BranchEffectiveMenuResponse>(`/public/branches/${branchId}/menu`, {
    skipAuth: true,
  });
}

export function validatePublicItemSelection(
  branchId: string,
  itemId: string,
  payload: { quantity: number; selected_option_ids: string[] },
): Promise<ValidateSelectionResponse> {
  return apiRequest<ValidateSelectionResponse>(
    `/public/branches/${branchId}/menu/items/${itemId}/validate-selection`,
    { method: "POST", body: payload, skipAuth: true },
  );
}

export function quoteBranchCart(
  branchId: string,
  payload: {
    order_type: OrderType;
    items: Array<{
      menu_item_id: string;
      quantity: number;
      selected_option_ids: string[];
      item_notes?: string | null;
      expected_unit_price?: string | null;
    }>;
  },
): Promise<CartQuoteResponse> {
  return apiRequest<CartQuoteResponse>(`/public/branches/${branchId}/cart/quote`, {
    method: "POST",
    body: payload,
    skipAuth: true,
  });
}

export function placeCustomerOrder(
  payload: {
    branch_id: string;
    order_type: OrderType;
    payment_method: PaymentMethod;
    items: Array<{
      menu_item_id: string;
      quantity: number;
      selected_option_ids: string[];
      item_notes?: string | null;
      expected_unit_price?: string | null;
    }>;
    dine_in_info?: { table_label: string; guest_count?: number };
    qr_session_token?: string;
    delivery_address?: {
      recipient_name: string;
      phone: string;
      address_line: string;
      city: string;
      state_region?: string;
      postal_code?: string;
      instructions?: string;
    };
    pickup_info?: {
      contact_name: string;
      contact_phone: string;
      requested_pickup_time?: string;
      instructions?: string;
    };
    customer_notes?: string;
    idempotency_key: string;
  },
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>("/orders", {
    method: "POST",
    body: payload,
    headers: { "Idempotency-Key": payload.idempotency_key },
  });
}

export function fetchMyOrders(): Promise<OrderSummary[]> {
  return apiRequest<OrderSummary[]>("/orders/me");
}

export function fetchMyOrderDetail(orderId: string): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/${orderId}`);
}

export function cancelMyOrder(orderId: string, reason: string): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/${orderId}/cancel`, {
    method: "POST",
    body: { reason },
  });
}
