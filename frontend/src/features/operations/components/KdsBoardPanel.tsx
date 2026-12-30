import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { RollingNumber } from "@/components/ui/MotionPrimitives";
import { ORDER_TYPE_LABELS, type OrderDetail } from "@/features/marketplace/types/marketplace";
import { fetchKdsOrders, transitionBranchOrder } from "@/features/operations/api/operationsApi";
import type { KdsOrdersResponse } from "@/features/operations/types/operations";
import { ApiError } from "@/lib/apiClient";
import { SPRING_CONTROLS } from "@/lib/motion";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

interface KdsBoardPanelProps {
  tenantId: string;
  branchId: string;
}

function minutesElapsed(iso: string, nowMs: number): number {
  const diff = nowMs - new Date(iso).getTime();
  return Math.max(0, Math.floor(diff / 60_000));
}

export function KdsBoardPanel({ tenantId, branchId }: KdsBoardPanelProps) {
  const [data, setData] = useState<KdsOrdersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await fetchKdsOrders(tenantId, branchId);
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load KDS queue.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    setLoading(true);
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(
    `/ws/tenants/${tenantId}/branches/${branchId}/orders`,
    {
      enabled: Boolean(tenantId && branchId),
      onEvent: (msg) => {
        if (msg.event.startsWith("order.")) {
          void load();
        }
      },
      onReconnect: () => {
        void load();
      },
    },
  );

  // REST polling fallback if WebSocket is disconnected.
  useEffect(() => {
    if (wsState === "connected") return;
    const id = window.setInterval(() => void load(), 10_000);
    return () => window.clearInterval(id);
  }, [wsState, load]);

  const handleTransition = async (order: OrderDetail, targetStatus: "accepted" | "preparing" | "ready") => {
    setBusyId(order.id);
    setError(null);
    try {
      await transitionBranchOrder(tenantId, branchId, order.id, {
        target_status: targetStatus,
        expected_version: order.version,
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update order status.");
      await load();
    } finally {
      setBusyId(null);
    }
  };

  const threshold = data?.delay_threshold_minutes ?? 15;

  const renderCard = (order: OrderDetail) => {
    const mins = minutesElapsed(order.created_at, nowMs);
    const isDelayed = mins >= threshold;
    return (
      <motion.article
        key={order.id}
        layout
        initial={{ opacity: 0, y: 12, scale: 0.96, filter: "blur(3px)" }}
        animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
        exit={{ opacity: 0, scale: 0.94, filter: "blur(2px)" }}
        transition={SPRING_CONTROLS}
        className={`rounded-2xl border p-4 text-xs shadow-sm transition-colors ${
          isDelayed
            ? "border-rose-300 bg-rose-50"
            : "border-[#E2E8F0] bg-white hover:border-blue-300"
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="font-mono text-sm font-bold text-slate-900">{order.order_number}</p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              {ORDER_TYPE_LABELS[order.order_type]}
              {order.table_label ? ` · Table ${order.table_label}` : ""}
            </p>
          </div>
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
              isDelayed
                ? "bg-rose-100 text-rose-700"
                : "bg-slate-100 text-slate-700"
            }`}
          >
            {mins}m {isDelayed ? "· DELAYED" : ""}
          </span>
        </div>

        <ul className="mt-3 space-y-2 border-t border-[#E2E8F0] pt-2.5">
          {order.items.map((item) => (
            <li key={item.id} className="space-y-0.5">
              <p className="font-semibold text-slate-900">
                {item.quantity} × {item.item_name_snapshot}
              </p>
              {item.options.length > 0 ? (
                <p className="pl-3 text-[11px] text-blue-800">
                  {item.options.map((o) => o.option_name_snapshot).join(", ")}
                </p>
              ) : null}
              {item.item_notes ? (
                <p className="pl-3 text-[11px] italic text-rose-700">Note: {item.item_notes}</p>
              ) : null}
            </li>
          ))}
        </ul>

        {order.customer_notes ? (
          <p className="mt-2 rounded-lg bg-white px-2.5 py-1.5 text-[11px] text-blue-900">
            Order note: {order.customer_notes}
          </p>
        ) : null}

        <div className="mt-3 flex gap-2 border-t border-[#E2E8F0] pt-3">
          {order.status === "placed" ? (
            <button
              type="button"
              disabled={busyId === order.id}
              onClick={() => void handleTransition(order, "accepted")}
              className="rp-btn-tactile w-full rounded-xl bg-blue-900 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-950 disabled:opacity-50"
            >
              Accept Order
            </button>
          ) : null}
          {order.status === "accepted" ? (
            <button
              type="button"
              disabled={busyId === order.id}
              onClick={() => void handleTransition(order, "preparing")}
              className="rp-btn-tactile w-full rounded-xl bg-sky-500 py-2 text-xs font-semibold text-slate-900 shadow-xs hover:bg-sky-400 disabled:opacity-50"
            >
              Start Preparing
            </button>
          ) : null}
          {order.status === "preparing" ? (
            <button
              type="button"
              disabled={busyId === order.id}
              onClick={() => void handleTransition(order, "ready")}
              className="rp-btn-tactile w-full rounded-xl bg-emerald-500 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-400 disabled:opacity-50"
            >
              Mark Ready
            </button>
          ) : null}
          {order.status === "ready" ? (
            <span className="w-full rounded-xl border border-emerald-200 bg-emerald-50 py-1.5 text-center text-[11px] font-medium text-emerald-700">
              Awaiting Handoff / Pickup
            </span>
          ) : null}
        </div>
      </motion.article>
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Kitchen Display System (KDS)</h2>
          <p className="text-xs text-slate-500">
            Delayed threshold: {threshold} min · Oldest tickets appear first.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] ${
              wsState === "connected"
                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border-amber-200 bg-blue-50 text-blue-800"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                wsState === "connected" ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            {wsState === "connected" ? "Live" : "Polling"}
          </span>
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-3 py-1 text-xs text-slate-800 hover:bg-slate-200"
          >
            Refresh
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {loading && !data ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
          Loading kitchen queue...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {[
            { key: "incoming", title: "Incoming", items: data?.incoming ?? [], accent: "text-blue-800" },
            { key: "preparing", title: "Preparing", items: data?.preparing ?? [], accent: "text-sky-700" },
            { key: "ready", title: "Ready", items: data?.ready ?? [], accent: "text-emerald-700" },
          ].map((col) => (
            <section
              key={col.key}
              className="flex flex-col gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4"
            >
              <div className="flex items-center justify-between">
                <h3 className={`text-sm font-semibold ${col.accent}`}>{col.title}</h3>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-800">
                  <RollingNumber value={col.items.length} />
                </span>
              </div>
              {col.items.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[#E2E8F0] py-8 text-center text-xs text-slate-500">
                  No orders
                </p>
              ) : (
                <AnimatePresence mode="popLayout">
                  {col.items.map(renderCard)}
                </AnimatePresence>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
