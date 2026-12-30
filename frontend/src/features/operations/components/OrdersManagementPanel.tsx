import { useCallback, useEffect, useState } from "react";
import {
  ORDER_STATUS_LABELS,
  ORDER_TYPE_LABELS,
  type OrderDetail,
  type OrderStatus,
  type OrderType,
} from "@/features/marketplace/types/marketplace";
import {
  confirmBranchOrderPayment,
  fetchBranchOrders,
  fetchBranchOrderStats,
  transitionBranchOrder,
} from "@/features/operations/api/operationsApi";
import type {
  BranchOrderStatsResponse,
  PaginatedBranchOrdersResponse,
} from "@/features/operations/types/operations";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

interface OrdersManagementPanelProps {
  tenantId: string;
  branchId: string;
}

export function OrdersManagementPanel({ tenantId, branchId }: OrdersManagementPanelProps) {
  const [ordersData, setOrdersData] = useState<PaginatedBranchOrdersResponse | null>(null);
  const [stats, setStats] = useState<BranchOrderStatsResponse | null>(null);
  const [selectedOrder, setSelectedOrder] = useState<OrderDetail | null>(null);

  const [statusFilter, setStatusFilter] = useState<OrderStatus | "">("");
  const [typeFilter, setTypeFilter] = useState<OrderType | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const [reasonNote, setReasonNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, st] = await Promise.all([
        fetchBranchOrders(tenantId, branchId, {
          statuses: statusFilter ? [statusFilter] : undefined,
          order_type: typeFilter,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          search: search || undefined,
          page,
          page_size: 15,
        }),
        fetchBranchOrderStats(tenantId, branchId, {
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }),
      ]);
      setOrdersData(list);
      setStats(st);
      if (selectedOrder) {
        const fresh = list.items.find((o) => o.id === selectedOrder.id);
        if (fresh) setSelectedOrder(fresh);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load branch orders.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, statusFilter, typeFilter, dateFrom, dateTo, search, page, selectedOrder]);

  useEffect(() => {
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

  const runTransition = async (order: OrderDetail, targetStatus: OrderStatus, requireNote = false) => {
    if (requireNote && reasonNote.trim().length < 3) {
      setError("Please enter a reason (at least 3 characters) before rejecting or cancelling.");
      return;
    }
    setError(null);
    setNotice(null);
    try {
      const updated = await transitionBranchOrder(tenantId, branchId, order.id, {
        target_status: targetStatus,
        note: reasonNote.trim() || undefined,
        expected_version: order.version,
      });
      setSelectedOrder(updated);
      setReasonNote("");
      setNotice(`Order ${updated.order_number} moved to ${ORDER_STATUS_LABELS[updated.status]}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Transition failed.");
    }
  };

  const runConfirmPayment = async (order: OrderDetail) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await confirmBranchOrderPayment(tenantId, branchId, order.id, {
        expected_version: order.version,
      });
      setSelectedOrder(updated);
      setNotice(`Payment confirmed for ${updated.order_number}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not confirm payment.");
    }
  };

  return (
    <div className="space-y-5">
      {/* KPI Stats */}
      {stats ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {[
            { label: "Total Orders", value: stats.total_orders },
            { label: "Active", value: stats.active_orders },
            { label: "Completed", value: stats.completed_orders },
            { label: "Unpaid Active", value: stats.unpaid_orders },
            { label: "Paid Revenue", value: `₹${stats.paid_revenue}` },
          ].map((kpi) => (
            <div
              key={kpi.label}
              className="rounded-xl border border-[#E2E8F0] bg-white p-3.5"
            >
              <p className="text-[11px] text-slate-500">{kpi.label}</p>
              <p className="mt-1 text-lg font-bold text-slate-900">{kpi.value}</p>
            </div>
          ))}
        </div>
      ) : null}

      {/* Filters */}
      <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <input
          placeholder="Search order # or table..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
        />
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as OrderStatus | "");
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
        >
          <option value="">All Statuses</option>
          {(Object.keys(ORDER_STATUS_LABELS) as OrderStatus[]).map((s) => (
            <option key={s} value={s}>
              {ORDER_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
        <select
          value={typeFilter}
          onChange={(e) => {
            setTypeFilter(e.target.value as OrderType | "");
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
        >
          <option value="">All Types</option>
          <option value="dine_in">Dine-in</option>
          <option value="takeaway">Takeaway</option>
          <option value="delivery">Delivery</option>
        </select>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
        />
        <span
          className={`ml-auto rounded-full border px-2.5 py-0.5 text-[11px] ${
            wsState === "connected"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-amber-200 bg-blue-50 text-blue-800"
          }`}
        >
          {wsState === "connected" ? "Live WS" : "Manual/REST"}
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

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-2 lg:col-span-7">
          {loading && !ordersData ? (
            <p className="text-xs text-slate-500">Loading orders...</p>
          ) : !ordersData || ordersData.items.length === 0 ? (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-slate-500">
              No orders match your filters.
            </div>
          ) : (
            <>
              {ordersData.items.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  onClick={() => setSelectedOrder(o)}
                  className={`flex w-full items-center justify-between gap-3 rounded-xl border p-4 text-left text-xs transition ${
                    selectedOrder?.id === o.id
                      ? "border-amber-500/60 bg-blue-50"
                      : "border-[#E2E8F0] bg-white hover:border-[#CBD5E1]"
                  }`}
                >
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-900">{o.order_number}</p>
                    <p className="mt-0.5 text-slate-500">
                      {ORDER_TYPE_LABELS[o.order_type]}
                      {o.table_label ? ` · Table ${o.table_label}` : ""} · {o.item_count} item(s)
                    </p>
                  </div>
                  <div className="text-right">
                    <span className="rounded-full border border-[#CBD5E1] bg-slate-100 px-2 py-0.5 text-[10px] capitalize text-blue-900">
                      {ORDER_STATUS_LABELS[o.status]}
                    </span>
                    <p className="mt-1 font-mono font-semibold text-slate-900">
                      {o.currency_code} {o.total_amount}
                    </p>
                  </div>
                </button>
              ))}
              {ordersData.total_pages > 1 ? (
                <div className="flex items-center justify-between pt-2 text-xs text-slate-500">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded border border-[#CBD5E1] px-3 py-1 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <span>
                    Page {ordersData.page} of {ordersData.total_pages}
                  </span>
                  <button
                    type="button"
                    disabled={page >= ordersData.total_pages}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded border border-[#CBD5E1] px-3 py-1 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              ) : null}
            </>
          )}
        </div>

        {/* Selected Order Detail & Actions */}
        <div className="lg:col-span-5">
          {selectedOrder ? (
            <div className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5 text-xs">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-mono text-sm font-bold text-blue-800">
                    {selectedOrder.order_number}
                  </p>
                  <p className="text-slate-500">
                    {ORDER_TYPE_LABELS[selectedOrder.order_type]} ·{" "}
                    {ORDER_STATUS_LABELS[selectedOrder.status]} · Payment:{" "}
                    <span className="capitalize text-slate-900">
                      {selectedOrder.payment_status.replace(/_/g, " ")}
                    </span>
                  </p>
                </div>
                <span className="font-mono text-sm font-bold text-slate-900">
                  {selectedOrder.currency_code} {selectedOrder.total_amount}
                </span>
              </div>

              <ul className="space-y-1.5 border-y border-[#E2E8F0] py-3">
                {selectedOrder.items.map((item) => (
                  <li key={item.id}>
                    <div className="flex justify-between">
                      <span className="text-slate-900">
                        {item.quantity} × {item.item_name_snapshot}
                      </span>
                      <span className="font-mono">{item.line_total}</span>
                    </div>
                    {item.options.length > 0 ? (
                      <p className="pl-3 text-[11px] text-slate-500">
                        {item.options.map((o) => o.option_name_snapshot).join(", ")}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>

              <input
                placeholder="Reason / note (required for reject or cancel)"
                value={reasonNote}
                onChange={(e) => setReasonNote(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
              />

              <div className="flex flex-wrap gap-2">
                {selectedOrder.status === "placed" ? (
                  <>
                    <button
                      type="button"
                      onClick={() => void runTransition(selectedOrder, "accepted")}
                      className="rounded-lg bg-blue-900 px-3 py-1.5 font-semibold text-white"
                    >
                      Accept
                    </button>
                    <button
                      type="button"
                      onClick={() => void runTransition(selectedOrder, "rejected", true)}
                      className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-rose-700"
                    >
                      Reject
                    </button>
                  </>
                ) : null}
                {selectedOrder.status === "accepted" ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "preparing")}
                    className="rounded-lg bg-sky-500 px-3 py-1.5 font-semibold text-slate-900"
                  >
                    Start Preparing
                  </button>
                ) : null}
                {selectedOrder.status === "preparing" ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "ready")}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Mark Ready
                  </button>
                ) : null}
                {selectedOrder.status === "ready" && selectedOrder.order_type !== "delivery" ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "completed")}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Complete Order
                  </button>
                ) : null}
                {selectedOrder.status === "ready" && selectedOrder.order_type === "delivery" ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "out_for_delivery")}
                    className="rounded-lg bg-indigo-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Out for Delivery
                  </button>
                ) : null}
                {selectedOrder.status === "out_for_delivery" ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "delivered")}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-white"
                  >
                    Mark Delivered
                  </button>
                ) : null}
                {(selectedOrder.status === "placed" || selectedOrder.status === "accepted") ? (
                  <button
                    type="button"
                    onClick={() => void runTransition(selectedOrder, "cancelled", true)}
                    className="rounded-lg border border-rose-200 px-3 py-1.5 text-rose-700"
                  >
                    Cancel
                  </button>
                ) : null}
                {selectedOrder.payment_status !== "paid" &&
                selectedOrder.status !== "rejected" &&
                selectedOrder.status !== "cancelled" ? (
                  <button
                    type="button"
                    onClick={() => void runConfirmPayment(selectedOrder)}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-emerald-800"
                  >
                    Confirm Payment
                  </button>
                ) : null}
              </div>

              {selectedOrder.status_history.length > 0 ? (
                <div className="border-t border-[#E2E8F0] pt-3">
                  <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Status History
                  </h4>
                  <ul className="space-y-1.5 text-[11px] text-slate-700">
                    {selectedOrder.status_history.map((h) => (
                      <li key={h.id} className="rounded bg-[#F8FAFC] px-2.5 py-1.5">
                        <span className="font-semibold text-slate-900">
                          {ORDER_STATUS_LABELS[h.to_status]}
                        </span>{" "}
                        · {h.changed_by_name_snapshot || "System"} ({h.changed_by_role || "system"})
                        <span className="ml-2 text-slate-500">
                          {new Date(h.created_at).toLocaleTimeString()}
                        </span>
                        {h.note ? <p className="text-slate-500">{h.note}</p> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-slate-500">
              Select an order to view details, history, and lifecycle actions.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
