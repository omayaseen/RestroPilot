import { useCallback, useEffect, useState } from "react";
import {
  ORDER_STATUS_LABELS,
  ORDER_TYPE_LABELS,
  type OrderDetail,
  type OrderStatus,
} from "@/features/marketplace/types/marketplace";
import {
  confirmBranchOrderPayment,
  fetchBranchOrders,
  transitionBranchOrder,
} from "@/features/operations/api/operationsApi";
import { expireUnpaidOrder } from "@/features/payments/api/paymentsApi";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

export function CashierBillingPanel({
  tenantId,
  branchId,
}: {
  tenantId: string;
  branchId: string;
}) {
  const [orders, setOrders] = useState<OrderDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetchBranchOrders(tenantId, branchId, {
        statuses: ["placed", "accepted", "preparing", "ready", "out_for_delivery"],
        page_size: 50,
      });
      setOrders(res.items);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load billing queue.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(`/ws/tenants/${tenantId}/branches/${branchId}/orders`, {
    onEvent: (msg) => {
      if (msg.event.startsWith("order.")) void load();
    },
    onReconnect: () => void load(),
  });

  const handlePay = async (order: OrderDetail) => {
    setError(null);
    setNotice(null);
    try {
      await confirmBranchOrderPayment(tenantId, branchId, order.id, {
        expected_version: order.version,
      });
      setNotice(`Payment confirmed for ${order.order_number}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not confirm payment.");
    }
  };

  const handleExpire = async (order: OrderDetail) => {
    setError(null);
    setNotice(null);
    try {
      await expireUnpaidOrder(tenantId, branchId, order.id);
      setNotice(`Expired unpaid online order ${order.order_number} and restored stock.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not expire order.");
    }
  };

  const handleTransition = async (order: OrderDetail, target: OrderStatus) => {
    setError(null);
    setNotice(null);
    try {
      await transitionBranchOrder(tenantId, branchId, order.id, {
        target_status: target,
        expected_version: order.version,
      });
      setNotice(`Order ${order.order_number} updated to ${ORDER_STATUS_LABELS[target]}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Cashier & Settlement Desk</h2>
          <p className="text-xs text-slate-500">
            Manual payment confirmation and order handoff (no external gateway).
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
            wsState === "connected"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-amber-200 bg-blue-50 text-blue-800"
          }`}
        >
          {wsState === "connected" ? "Live" : "REST"}
        </span>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}

      {loading ? (
        <p className="text-xs text-slate-500">Loading billing queue...</p>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-slate-500">
          No open orders awaiting settlement or handoff.
        </div>
      ) : (
        <div className="space-y-3">
          {orders.map((o) => (
            <article
              key={o.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs"
            >
              <div>
                <p className="font-mono text-sm font-bold text-slate-900">{o.order_number}</p>
                <p className="text-slate-500">
                  {ORDER_TYPE_LABELS[o.order_type]} · {ORDER_STATUS_LABELS[o.status]} · Payment:{" "}
                  <span
                    className={
                      o.payment_status === "paid"
                        ? "text-emerald-700"
                        : o.payment_status === "failed"
                          ? "text-rose-700"
                          : o.payment_status === "refunded" ||
                              o.payment_status === "partially_refunded"
                            ? "text-sky-700"
                            : "text-blue-800"
                    }
                  >
                    {o.payment_status.replace(/_/g, " ")}
                  </span>
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="mr-2 font-mono text-sm font-bold text-slate-900">
                  {o.currency_code} {o.total_amount}
                </span>
                {o.payment_status !== "paid" && o.payment_method !== "pending_online" ? (
                  <button
                    type="button"
                    onClick={() => void handlePay(o)}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 font-semibold text-emerald-800"
                  >
                    Confirm Paid
                  </button>
                ) : null}
                {o.payment_method === "pending_online" &&
                o.payment_status !== "paid" &&
                o.status === "placed" ? (
                  <button
                    type="button"
                    onClick={() => void handleExpire(o)}
                    className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 font-semibold text-rose-700"
                  >
                    Expire Unpaid
                  </button>
                ) : null}
                {o.status === "ready" && o.order_type !== "delivery" ? (
                  <button
                    type="button"
                    onClick={() => void handleTransition(o, "completed")}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Complete Order
                  </button>
                ) : null}
                {o.status === "ready" && o.order_type === "delivery" ? (
                  <button
                    type="button"
                    onClick={() => void handleTransition(o, "out_for_delivery")}
                    className="rounded-lg bg-indigo-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Dispatch Delivery
                  </button>
                ) : null}
                {o.status === "out_for_delivery" ? (
                  <button
                    type="button"
                    onClick={() => void handleTransition(o, "delivered")}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Mark Delivered
                  </button>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
