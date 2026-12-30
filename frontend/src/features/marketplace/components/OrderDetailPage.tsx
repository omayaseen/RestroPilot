import { ArrowLeft, CheckCircle2, CreditCard, RefreshCw, Wifi } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import {
  StatusBadge,
  getOrderStatusTone,
  getPaymentStatusTone,
} from "@/components/ui/StatusBadge";
import { cancelMyOrder, fetchMyOrderDetail } from "@/features/marketplace/api/marketplaceApi";
import {
  ORDER_STATUS_LABELS,
  ORDER_TYPE_LABELS,
  PAYMENT_METHOD_LABELS,
  type OrderDetail,
  type OrderStatus,
} from "@/features/marketplace/types/marketplace";
import { fetchMyOrderPayments } from "@/features/payments/api/paymentsApi";
import { RazorpayPaymentModal } from "@/features/payments/components/RazorpayPaymentModal";
import type { PaymentTransactionRecord } from "@/features/payments/types/payment";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

const DINE_IN_TAKEAWAY_STEPS: OrderStatus[] = [
  "placed",
  "accepted",
  "preparing",
  "ready",
  "completed",
];
const DELIVERY_STEPS: OrderStatus[] = [
  "placed",
  "accepted",
  "preparing",
  "ready",
  "out_for_delivery",
  "delivered",
];

export function OrderDetailPage({ orderId }: { orderId: string }) {
  const { search } = useRouter();
  const isJustConfirmed = new URLSearchParams(search).get("confirmed") === "1";

  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [showCancel, setShowCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [payments, setPayments] = useState<PaymentTransactionRecord[]>([]);
  const [payModalOpen, setPayModalOpen] = useState(false);
  const [payNotice, setPayNotice] = useState<string | null>(null);

  const loadOrder = useCallback(async () => {
    try {
      const [data, payList] = await Promise.all([
        fetchMyOrderDetail(orderId),
        fetchMyOrderPayments(orderId).catch(() => [] as PaymentTransactionRecord[]),
      ]);
      setOrder(data);
      setPayments(payList);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Order not found.");
    } finally {
      setLoading(false);
    }
  }, [orderId]);

  useEffect(() => {
    setLoading(true);
    void loadOrder();
  }, [loadOrder]);

  const wsState = useRealtimeSocket(`/ws/orders/${orderId}`, {
    enabled: Boolean(orderId),
    onEvent: (evt) => {
      if (evt.order && typeof evt.order === "object") {
        setOrder(evt.order as OrderDetail);
      } else {
        void loadOrder();
      }
    },
    onReconnect: () => {
      void loadOrder();
    },
  });

  useEffect(() => {
    if (wsState === "connected" || !order) return;
    if (["completed", "delivered", "cancelled", "rejected"].includes(order.status)) return;
    const timer = window.setInterval(() => void loadOrder(), 12000);
    return () => window.clearInterval(timer);
  }, [wsState, order, loadOrder]);

  const handleCancel = async () => {
    if (!order || cancelReason.trim().length < 3) return;
    setCancelling(true);
    setError(null);
    try {
      const updated = await cancelMyOrder(order.id, cancelReason.trim());
      setOrder(updated);
      setShowCancel(false);
      setCancelReason("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to cancel order.");
    } finally {
      setCancelling(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-44 w-full rounded-2xl" />
        <Skeleton className="h-56 w-full rounded-2xl" />
      </div>
    );
  }

  if (!order) {
    return (
      <div className="mx-auto max-w-lg rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center text-sm text-rose-700">
        {error || "Order not found."}
        <div className="mt-4">
          <Link to="/orders" className="font-semibold underline">
            Back to My Orders
          </Link>
        </div>
      </div>
    );
  }

  const steps = order.order_type === "delivery" ? DELIVERY_STEPS : DINE_IN_TAKEAWAY_STEPS;
  const activeStepIdx = steps.indexOf(order.status);
  const isTerminalNegative = order.status === "cancelled" || order.status === "rejected";

  return (
    <PageTransition className="mx-auto max-w-3xl space-y-5 pb-12">
      <div className="flex items-center justify-between gap-3">
        <Link
          to="/orders"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-blue-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to My Orders
        </Link>
        <button
          type="button"
          onClick={() => void loadOrder()}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:border-blue-300"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {isJustConfirmed ? (
        <div className="flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-semibold text-emerald-900">
          <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
          Order placed! Tracking live updates for {order.order_number}.
        </div>
      ) : null}

      {payNotice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
          {payNotice}
        </div>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      ) : null}

      {order.payment_method === "pending_online" &&
      (order.payment_status === "pending_payment" || order.payment_status === "failed") &&
      order.status === "placed" ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-200 bg-[#EFF6FF] p-4 text-xs">
          <div className="flex items-start gap-2.5">
            <CreditCard className="mt-0.5 h-5 w-5 shrink-0 text-blue-800" />
            <div>
              <p className="font-bold text-slate-900">
                {order.payment_status === "failed"
                  ? "Online payment failed — retry to confirm your order"
                  : "Complete online payment to send this order to the kitchen"}
              </p>
              <p className="text-slate-600">
                Total due: {order.currency_code} {order.total_amount}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setPayModalOpen(true)}
            className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
          >
            {order.payment_status === "failed" ? "Retry Payment" : "Pay Now (Razorpay)"}
          </button>
        </div>
      ) : null}

      <div className="rp-card rounded-3xl p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-mono text-xs font-semibold text-slate-500">{order.order_number}</p>
            <h1 className="font-display mt-1 text-2xl font-extrabold text-slate-900">
              {order.brand_name_snapshot}
            </h1>
            <p className="text-xs text-slate-500">
              {order.branch_name_snapshot} · {ORDER_TYPE_LABELS[order.order_type]}
              {order.table_label ? ` · Table ${order.table_label}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              label={wsState === "connected" ? "Live Updates" : "Auto-refresh"}
              tone={wsState === "connected" ? "green" : "neutral"}
              dot
            />
            <StatusBadge
              label={ORDER_STATUS_LABELS[order.status]}
              tone={getOrderStatusTone(order.status)}
            />
            <StatusBadge
              label={
                order.payment_status === "paid"
                  ? "Paid"
                  : order.payment_status === "failed"
                    ? "Payment Failed"
                    : PAYMENT_METHOD_LABELS[order.payment_method]
              }
              tone={getPaymentStatusTone(order.payment_status)}
            />
          </div>
        </div>

        {/* Live Progress Timeline */}
        <div className="mt-6 border-t border-slate-100 pt-5">
          {isTerminalNegative ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-700">
              This order was {ORDER_STATUS_LABELS[order.status].toLowerCase()}.
            </div>
          ) : (
            <div className="flex items-start justify-between gap-1 overflow-x-auto pb-2">
              {steps.map((step, idx) => {
                const done = activeStepIdx >= idx;
                const current = activeStepIdx === idx;
                return (
                  <div key={step} className="flex min-w-[72px] flex-1 flex-col items-center">
                    <div
                      className={`flex h-7 w-7 items-center justify-center rounded-full text-[11px] font-bold transition ${
                        done
                          ? current
                            ? "bg-blue-900 text-white ring-4 ring-blue-100"
                            : "bg-emerald-500 text-white"
                          : "bg-slate-100 text-slate-400"
                      }`}
                    >
                      {done && !current ? "✓" : idx + 1}
                    </div>
                    <span
                      className={`mt-1.5 text-center text-[10px] font-semibold ${
                        done ? "text-slate-900" : "text-slate-400"
                      }`}
                    >
                      {ORDER_STATUS_LABELS[step]}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Cancel Option while placed */}
        {order.status === "placed" ? (
          <div className="mt-4 border-t border-slate-100 pt-4">
            {!showCancel ? (
              <button
                type="button"
                onClick={() => setShowCancel(true)}
                className="text-xs font-semibold text-rose-600 hover:underline"
              >
                Cancel order
              </button>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  value={cancelReason}
                  onChange={(e) => setCancelReason(e.target.value)}
                  placeholder="Reason for cancellation (min 3 chars)"
                  className="rp-input flex-1 rounded-xl px-3 py-2 text-xs"
                />
                <button
                  type="button"
                  disabled={cancelling || cancelReason.trim().length < 3}
                  onClick={() => void handleCancel()}
                  className="rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  Confirm cancel
                </button>
                <button
                  type="button"
                  onClick={() => setShowCancel(false)}
                  className="rounded-xl border border-[#E2E8F0] px-3 py-2 text-xs font-semibold text-slate-600"
                >
                  Keep order
                </button>
              </div>
            )}
          </div>
        ) : null}
      </div>

      {/* Items Snapshot */}
      <div className="rp-card rounded-2xl p-5">
        <h2 className="font-display text-sm font-bold text-slate-900">Order Items</h2>
        <ul className="mt-3 divide-y divide-slate-100 text-xs">
          {order.items.map((item) => (
            <li key={item.id} className="flex items-start justify-between gap-3 py-3">
              <div>
                <p className="font-semibold text-slate-900">
                  {item.quantity} × {item.item_name_snapshot}
                </p>
                {item.options.length > 0 ? (
                  <p className="text-[11px] text-slate-500">
                    {item.options.map((o) => o.option_name_snapshot).join(", ")}
                  </p>
                ) : null}
                {item.item_notes ? (
                  <p className="italic text-slate-500">“{item.item_notes}”</p>
                ) : null}
              </div>
              <span className="font-mono font-semibold text-slate-900">
                {order.currency_code} {item.line_total}
              </span>
            </li>
          ))}
        </ul>

        <div className="mt-3 space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-600">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span className="font-mono">{order.currency_code} {order.subtotal}</span>
          </div>
          <div className="flex justify-between">
            <span>Tax ({order.tax_rate_percent}%)</span>
            <span className="font-mono">{order.currency_code} {order.tax_amount}</span>
          </div>
          {Number(order.delivery_fee) > 0 ? (
            <div className="flex justify-between">
              <span>Delivery fee</span>
              <span className="font-mono">{order.currency_code} {order.delivery_fee}</span>
            </div>
          ) : null}
          <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold text-slate-900">
            <span>Total</span>
            <span className="font-mono text-blue-800">
              {order.currency_code} {order.total_amount}
            </span>
          </div>
        </div>
      </div>

      {/* Payment History & Status History */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rp-card rounded-2xl p-5">
          <h2 className="font-display text-sm font-bold text-slate-900">Payment History</h2>
          {payments.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No online payment transactions yet.</p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {payments.map((tx) => (
                <li
                  key={tx.id}
                  className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold uppercase text-slate-800">{tx.provider}</span>
                    <StatusBadge
                      label={tx.status}
                      tone={tx.status === "captured" ? "green" : tx.status === "failed" ? "red" : "amber"}
                    />
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">
                    {tx.provider_payment_id || tx.provider_order_id || "—"} · {tx.currency_code}{" "}
                    {tx.amount}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rp-card rounded-2xl p-5">
          <h2 className="font-display flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <Wifi className="h-3.5 w-3.5 text-emerald-600" />
            Status History
          </h2>
          <ul className="mt-3 space-y-2 text-xs">
            {order.status_history.map((h) => (
              <li key={h.id} className="rounded-xl border border-slate-100 bg-[#F8FAFC] px-3 py-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    {ORDER_STATUS_LABELS[h.to_status]}
                  </span>
                  <span className="text-[10px] text-slate-400">
                    {new Date(h.created_at).toLocaleTimeString()}
                  </span>
                </div>
                {h.note ? <p className="mt-0.5 text-[11px] text-slate-600">{h.note}</p> : null}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {payModalOpen ? (
        <RazorpayPaymentModal
          orderId={order.id}
          orderNumber={order.order_number}
          amount={order.total_amount}
          currencyCode={order.currency_code}
          onClose={() => setPayModalOpen(false)}
          onSuccess={() => {
            setPayModalOpen(false);
            setPayNotice("Online payment verified! Your order is confirmed.");
            void loadOrder();
          }}
          onFailure={(msg) => {
            setError(msg);
            void loadOrder();
          }}
        />
      ) : null}
    </PageTransition>
  );
}
