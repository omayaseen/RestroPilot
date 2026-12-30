import type { PaymentMethod } from "@/features/marketplace/types/marketplace";

export type PaymentProvider = "manual" | "razorpay";

export type PaymentTransactionStatus =
  | "created"
  | "authorized"
  | "captured"
  | "failed"
  | "refunded"
  | "partially_refunded";

export interface PaymentTransactionRecord {
  id: string;
  tenant_id: string;
  branch_id: string;
  order_id: string;
  customer_user_id: string | null;
  provider: PaymentProvider;
  payment_method: PaymentMethod;
  status: PaymentTransactionStatus;
  amount: string;
  currency_code: string;
  provider_order_id: string | null;
  provider_payment_id: string | null;
  failure_code: string | null;
  failure_reason: string | null;
  refunded_amount: string;
  refund_reference: string | null;
  refund_status: string | null;
  verified_at: string | null;
  verified_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface RazorpayOrderCreateResponse {
  transaction_id: string;
  order_id: string;
  order_number: string;
  razorpay_order_id: string;
  key_id: string;
  amount_paise: number;
  amount: string;
  currency_code: string;
  mode: "mock" | "live_test";
}

export interface PaginatedPaymentsResponse {
  items: PaymentTransactionRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
