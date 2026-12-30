import { useCallback, useEffect, useState } from "react";
import { ORDER_STATUS_LABELS, type OrderDetail } from "@/features/marketplace/types/marketplace";
import {
  fetchBranchOrders,
  markBranchOrderServed,
  transitionBranchOrder,
} from "@/features/operations/api/operationsApi";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

export function WaiterServicePanel({
  tenantId,
  branchId,
}: {
  tenantId: string;
  branchId: string;
}) {
  const [orders, setOrders] = useState<OrderDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetchBranchOrders(tenantId, branchId, {
        order_type: "dine_in",
        statuses: ["placed", "accepted", "preparing", "ready"],
        page_size: 50,
      });
      setOrders(res.items);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dine-in orders.");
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

  const handleServe = async (order: OrderDetail) => {
    setError(null);
    try {
      await markBranchOrderServed(tenantId, branchId, order.id, {
        expected_version: order.version,
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to mark order served.");
    }
  };

  const handleComplete = async (order: OrderDetail) => {
    setError(null);
    try {
      await transitionBranchOrder(tenantId, branchId, order.id, {
        target_status: "completed",
        expected_version: order.version,
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to complete order.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Waiter Floor Service (Dine-in)</h2>
          <p className="text-xs text-slate-500">Track active dine-in tables and serve ready dishes.</p>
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

      {loading ? (
        <p className="text-xs text-slate-500">Loading dine-in orders...</p>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-slate-500">
          No active dine-in orders.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {orders.map((o) => (
            <article
              key={o.id}
              className="rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-block rounded bg-blue-100 px-2 py-0.5 font-semibold text-blue-800">
                    {o.table_label ? `Table ${o.table_label}` : "No Table"}
                  </span>
                  <p className="mt-1 font-mono text-sm font-bold text-slate-900">{o.order_number}</p>
                </div>
                <span className="rounded-full border border-[#CBD5E1] bg-slate-100 px-2 py-0.5 text-[10px] text-slate-800">
                  {ORDER_STATUS_LABELS[o.status]}
                </span>
              </div>
              <ul className="mt-3 space-y-1 border-t border-[#E2E8F0] pt-2 text-slate-700">
                {o.items.map((item) => (
                  <li key={item.id}>
                    {item.quantity} × {item.item_name_snapshot}
                  </li>
                ))}
              </ul>
              {o.status === "ready" ? (
                <div className="mt-3 flex gap-2 border-t border-[#E2E8F0] pt-3">
                  {!o.served_at ? (
                    <button
                      type="button"
                      onClick={() => void handleServe(o)}
                      className="flex-1 rounded-lg bg-sky-500 py-1.5 font-semibold text-slate-900"
                    >
                      Mark Served
                    </button>
                  ) : (
                    <span className="self-center text-[11px] text-emerald-700">Served ✓</span>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleComplete(o)}
                    className="flex-1 rounded-lg bg-emerald-500 py-1.5 font-semibold text-white"
                  >
                    Complete
                  </button>
                </div>
              ) : null}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
