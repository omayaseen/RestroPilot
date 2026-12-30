import type {
  PaginatedPaymentsResponse,
  PaymentTransactionRecord,
  RazorpayOrderCreateResponse,
} from "@/features/payments/types/payment";
import { apiRequest } from "@/lib/apiClient";

export function createRazorpayOrder(orderId: string): Promise<RazorpayOrderCreateResponse> {
  return apiRequest<RazorpayOrderCreateResponse>(`/payments/orders/${orderId}/razorpay/create`, {
    method: "POST",
  });
}

export function verifyRazorpayPayment(
  orderId: string,
  payload: {
    razorpay_order_id: string;
    razorpay_payment_id: string;
    razorpay_signature: string;
  },
): Promise<PaymentTransactionRecord> {
  return apiRequest<PaymentTransactionRecord>(`/payments/orders/${orderId}/razorpay/verify`, {
    method: "POST",
    body: payload,
  });
}

export function simulateMockRazorpayCheckout(
  orderId: string,
  razorpayOrderId: string,
  succeed: boolean,
): Promise<PaymentTransactionRecord> {
  return apiRequest<PaymentTransactionRecord>(
    `/payments/orders/${orderId}/razorpay/simulate-test-checkout`,
    {
      method: "POST",
      body: { razorpay_order_id: razorpayOrderId, succeed },
    },
  );
}

export function fetchMyOrderPayments(orderId: string): Promise<PaymentTransactionRecord[]> {
  return apiRequest<PaymentTransactionRecord[]>(`/payments/orders/${orderId}`);
}

export function fetchBranchPayments(
  tenantId: string,
  branchId: string,
  page = 1,
): Promise<PaginatedPaymentsResponse> {
  return apiRequest<PaginatedPaymentsResponse>(
    `/tenants/${tenantId}/branches/${branchId}/payments?page=${page}&page_size=20`,
  );
}

export function expireUnpaidOrder(
  tenantId: string,
  branchId: string,
  orderId: string,
): Promise<unknown> {
  return apiRequest(`/tenants/${tenantId}/branches/${branchId}/orders/${orderId}/expire-unpaid`, {
    method: "POST",
  });
}
