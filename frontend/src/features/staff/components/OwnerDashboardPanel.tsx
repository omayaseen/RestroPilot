import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  ChefHat,
  CreditCard,
  DollarSign,
  LayoutGrid,
  ShoppingBag,
  TrendingUp,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { RollingNumber, SegmentedPillTabs } from "@/components/ui/MotionPrimitives";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge, getOrderStatusTone } from "@/components/ui/StatusBadge";
import { SPRING_CONTROLS } from "@/lib/motion";
import { fetchTenantAnalytics } from "@/features/analytics/api/analyticsApi";
import type { TenantAnalyticsOverview } from "@/features/analytics/types/analytics";
import type { WorkspaceTabKey } from "@/features/auth/utils/roleRouting";
import { fetchLiveFloorPlan } from "@/features/floorPlan/api/floorPlanApi";
import type { LiveFloorPlanResponse } from "@/features/floorPlan/types/floorPlan";
import { fetchBranchInventory } from "@/features/inventory/api/inventoryApi";
import type { InventoryListResponse } from "@/features/inventory/types/inventory";
import { ORDER_STATUS_LABELS, ORDER_TYPE_LABELS } from "@/features/marketplace/types/marketplace";
import { fetchBranchOrders } from "@/features/operations/api/operationsApi";
import type { PaginatedBranchOrdersResponse } from "@/features/operations/types/operations";
import { fetchBranchReservations } from "@/features/reservations/api/reservationApi";
import type { ReservationRecord } from "@/features/reservations/types/reservation";

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export function OwnerDashboardPanel({
  tenantId,
  branchId,
  branchName,
  onNavigateTab,
}: {
  tenantId: string;
  branchId: string;
  branchName: string;
  onNavigateTab: (tab: WorkspaceTabKey) => void;
}) {
  const [rangeDays, setRangeDays] = useState<7 | 30 | 90>(30);
  const [analytics, setAnalytics] = useState<TenantAnalyticsOverview | null>(null);
  const [orders, setOrders] = useState<PaginatedBranchOrdersResponse | null>(null);
  const [floor, setFloor] = useState<LiveFloorPlanResponse | null>(null);
  const [reservations, setReservations] = useState<ReservationRecord[]>([]);
  const [inventory, setInventory] = useState<InventoryListResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!tenantId || !branchId) return;
    setLoading(true);
    try {
      const [aRes, oRes, fRes, rRes, iRes] = await Promise.all([
        fetchTenantAnalytics(tenantId, {
          branch_id: branchId,
          date_from: isoDaysAgo(rangeDays),
          date_to: isoDaysAgo(0),
          granularity: rangeDays === 90 ? "weekly" : "daily",
        }).catch(() => null),
        fetchBranchOrders(tenantId, branchId, { page: 1, page_size: 6 }).catch(() => null),
        fetchLiveFloorPlan(tenantId, branchId).catch(() => null),
        fetchBranchReservations(tenantId, branchId).catch(() => []),
        fetchBranchInventory(tenantId, branchId).catch(() => null),
      ]);
      setAnalytics(aRes);
      setOrders(oRes);
      setFloor(fRes);
      setReservations(rRes.slice(0, 5));
      setInventory(iRes);
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, rangeDays]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !analytics) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-28 rounded-2xl" />
        </div>
        <Skeleton className="h-72 rounded-2xl" />
      </div>
    );
  }

  const maxRev = Math.max(
    ...(analytics?.sales_series ?? []).map((p) => Number(p.paid_revenue)),
    1,
  );
  const lowStockItems = (inventory?.items ?? []).filter(
    (i) => i.stock_status === "low_stock" || i.stock_status === "out_of_stock",
  );
  const occupiedCount = floor
    ? (floor.status_counts.occupied ?? 0) +
      (floor.status_counts.awaiting_service ?? 0) +
      (floor.status_counts.awaiting_payment ?? 0)
    : 0;
  const totalTables = floor ? floor.tables.length : 0;

  return (
    <div className="space-y-6">
      {/* Welcome & Date Range Strip */}
      <section className="flex flex-col gap-3 rounded-2xl border border-[#E2E8F0] bg-gradient-to-r from-[#EFF6FF] via-white to-[#F8FAFC] p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-blue-800">
            Live Operations Summary
          </p>
          <h2 className="font-display mt-0.5 text-xl font-extrabold text-slate-900">
            {branchName} Snapshot
          </h2>
          <p className="text-xs text-slate-500">
            Real-time metrics pulled directly from PostgreSQL orders, payments, floor, and stock.
          </p>
        </div>

        <SegmentedPillTabs
          layoutId="rp-owner-range-pill"
          variant="navy"
          size="sm"
          value={String(rangeDays) as "7" | "30" | "90"}
          onChange={(val) => setRangeDays(Number(val) as 7 | 30 | 90)}
          options={[
            { value: "7", label: "Last 7d" },
            { value: "30", label: "Last 30d" },
            { value: "90", label: "Last 90d" },
          ]}
        />
      </section>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <motion.div
          initial={{ opacity: 0, y: 10, filter: "blur(3px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ ...SPRING_CONTROLS, delay: 0 }}
          className="rp-card rp-card-hover group rounded-2xl p-5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Paid Revenue</span>
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 transition-transform duration-200 group-hover:scale-110">
              <DollarSign className="h-4 w-4" />
            </span>
          </div>
          <p className="font-display mt-2 flex items-baseline text-2xl font-extrabold text-slate-900">
            <span>₹</span>
            <RollingNumber value={Number(analytics?.recognised_paid_revenue ?? 0).toFixed(2)} />
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {analytics?.paid_orders ?? 0} settled · ₹{Number(analytics?.unpaid_amount ?? 0).toFixed(2)} pending
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10, filter: "blur(3px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ ...SPRING_CONTROLS, delay: 0.04 }}
          className="rp-card rp-card-hover group rounded-2xl p-5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Total Orders</span>
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-800 transition-transform duration-200 group-hover:scale-110">
              <ShoppingBag className="h-4 w-4" />
            </span>
          </div>
          <p className="font-display mt-2 text-2xl font-extrabold text-slate-900">
            <RollingNumber value={analytics?.total_orders ?? 0} />
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            AOV ₹{Number(analytics?.average_order_value ?? 0).toFixed(2)}
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10, filter: "blur(3px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ ...SPRING_CONTROLS, delay: 0.08 }}
          className="rp-card rp-card-hover group rounded-2xl p-5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Table Occupancy</span>
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-50 text-sky-600 transition-transform duration-200 group-hover:scale-110">
              <LayoutGrid className="h-4 w-4" />
            </span>
          </div>
          <p className="font-display mt-2 flex items-baseline gap-1 text-2xl font-extrabold text-slate-900">
            <RollingNumber value={occupiedCount} />
            <span className="text-slate-400">/</span>
            <RollingNumber value={totalTables} />
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {floor?.status_counts.available ?? 0} available · {floor?.status_counts.reserved ?? 0} reserved
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10, filter: "blur(3px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ ...SPRING_CONTROLS, delay: 0.12 }}
          className="rp-card rp-card-hover group rounded-2xl p-5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Low-Stock Alerts</span>
            <span
              className={`flex h-9 w-9 items-center justify-center rounded-xl transition-transform duration-200 group-hover:scale-110 ${
                lowStockItems.length > 0
                  ? "bg-amber-50 text-amber-600"
                  : "bg-emerald-50 text-emerald-600"
              }`}
            >
              <AlertTriangle className="h-4 w-4" />
            </span>
          </div>
          <p className="font-display mt-2 text-2xl font-extrabold text-slate-900">
            <RollingNumber value={lowStockItems.length} />
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {lowStockItems.length > 0
              ? lowStockItems[0].item_name
              : "All tracked items healthy"}
          </p>
        </motion.div>
      </div>

      {/* Quick Actions */}
      <div className="flex flex-wrap gap-2">
        {[
          { label: "Open POS", tab: "pos" as WorkspaceTabKey, icon: <CreditCard className="h-3.5 w-3.5" /> },
          { label: "Kitchen KDS", tab: "kitchen" as WorkspaceTabKey, icon: <ChefHat className="h-3.5 w-3.5" /> },
          { label: "Live Floor", tab: "live_floor" as WorkspaceTabKey, icon: <LayoutGrid className="h-3.5 w-3.5" /> },
          { label: "Reservations", tab: "reservations" as WorkspaceTabKey, icon: <CalendarDays className="h-3.5 w-3.5" /> },
          { label: "Full Analytics", tab: "analytics" as WorkspaceTabKey, icon: <TrendingUp className="h-3.5 w-3.5" /> },
        ].map((qa) => (
          <motion.button
            key={qa.tab}
            type="button"
            whileHover={{ y: -1 }}
            whileTap={{ scale: 0.96 }}
            transition={SPRING_CONTROLS}
            onClick={() => onNavigateTab(qa.tab)}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-2xs transition hover:border-blue-300 hover:bg-blue-50 hover:text-blue-900"
          >
            {qa.icon}
            {qa.label}
          </motion.button>
        ))}
      </div>

      {/* Revenue Chart & Top Dishes */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="rp-card rounded-2xl p-5 lg:col-span-8">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-display text-base font-bold text-slate-900">
                Paid Revenue Trend
              </h3>
              <p className="text-xs text-slate-500">Settled payments across selected window</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigateTab("analytics")}
              className="inline-flex items-center gap-1 text-xs font-semibold text-blue-800 hover:underline"
            >
              Details <ArrowRight className="h-3 w-3" />
            </button>
          </div>
          {!analytics || analytics.sales_series.length === 0 ? (
            <p className="py-12 text-center text-xs text-slate-400">
              No settled orders in this date range.
            </p>
          ) : (
            <div className="mt-5 flex h-48 items-end gap-2.5 overflow-x-auto pb-2">
              {analytics.sales_series.map((pt, idx) => {
                const pct = Math.max(8, (Number(pt.paid_revenue) / maxRev) * 100);
                return (
                  <div
                    key={`${rangeDays}-${pt.period}`}
                    className="flex h-full min-w-11 flex-1 flex-col items-center justify-end gap-1"
                  >
                    <span className="font-mono text-[10px] font-semibold tabular-nums text-slate-600">
                      ₹{Number(pt.paid_revenue).toFixed(0)}
                    </span>
                    <div className="flex w-full flex-1 items-end justify-center">
                      <motion.div
                        initial={{ scaleY: 0, opacity: 0.4 }}
                        animate={{ scaleY: 1, opacity: 1 }}
                        transition={{
                          ...SPRING_CONTROLS,
                          delay: Math.min(idx * 0.025, 0.25),
                        }}
                        style={{ height: `${pct}%`, transformOrigin: "bottom center" }}
                        className="w-full max-w-11 rounded-t-lg bg-gradient-to-t from-blue-900 to-sky-500 transition-colors hover:from-blue-950 hover:to-sky-600"
                        title={`${pt.period}: ₹${pt.paid_revenue} (${pt.order_count} orders)`}
                      />
                    </div>
                    <span className="text-[10px] font-medium text-slate-400">
                      {pt.period.slice(5)}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="rp-card rounded-2xl p-5 lg:col-span-4">
          <h3 className="font-display text-base font-bold text-slate-900">Popular Dishes</h3>
          <p className="text-xs text-slate-500">Top sellers by units sold</p>
          <ul className="mt-4 space-y-2.5">
            {(analytics?.best_selling_items ?? []).slice(0, 5).map((item, idx) => (
              <li
                key={item.menu_item_id}
                className="flex items-center justify-between gap-2 rounded-xl border border-slate-100 bg-[#F8FAFC] px-3 py-2.5 text-xs"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-blue-100 font-mono text-[10px] font-bold text-blue-800">
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{item.item_name}</p>
                    <p className="text-[10px] text-slate-500">{item.quantity_sold} sold</p>
                  </div>
                </div>
                <span className="shrink-0 font-mono font-bold text-slate-900">
                  ₹{Number(item.revenue).toFixed(2)}
                </span>
              </li>
            ))}
            {(analytics?.best_selling_items ?? []).length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">No sales yet.</p>
            ) : null}
          </ul>
        </section>
      </div>

      {/* Recent Orders & Upcoming Reservations */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="rp-card overflow-hidden rounded-2xl lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h3 className="font-display text-base font-bold text-slate-900">Recent Orders</h3>
            <button
              type="button"
              onClick={() => onNavigateTab("orders")}
              className="text-xs font-semibold text-blue-800 hover:underline"
            >
              View all
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[10px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-2.5">Order</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-5 py-2.5 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(orders?.items ?? []).map((o) => (
                  <tr key={o.id} className="hover:bg-[#F8FAFC]/60">
                    <td className="px-5 py-3">
                      <p className="font-mono font-bold text-slate-900">{o.order_number}</p>
                      <p className="text-[10px] text-slate-400">
                        {o.is_guest_order ? `Guest${o.guest_name ? ` · ${o.guest_name}` : ""}` : ""}
                        {o.table_label ? ` Table ${o.table_label}` : ""}
                      </p>
                    </td>
                    <td className="px-3 py-3 text-slate-600">{ORDER_TYPE_LABELS[o.order_type]}</td>
                    <td className="px-3 py-3">
                      <StatusBadge
                        label={ORDER_STATUS_LABELS[o.status]}
                        tone={getOrderStatusTone(o.status)}
                        dot
                      />
                    </td>
                    <td className="px-5 py-3 text-right font-mono font-bold text-slate-900">
                      {o.currency_code} {o.total_amount}
                    </td>
                  </tr>
                ))}
                {(orders?.items ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-5 py-8 text-center text-slate-400">
                      No orders yet.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </section>

        <section className="rp-card rounded-2xl p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-base font-bold text-slate-900">Reservations</h3>
            <button
              type="button"
              onClick={() => onNavigateTab("reservations")}
              className="text-xs font-semibold text-blue-800 hover:underline"
            >
              Manage
            </button>
          </div>
          <ul className="mt-3 space-y-2.5">
            {reservations.map((r) => (
              <li
                key={r.id}
                className="flex items-center justify-between gap-2 rounded-xl border border-slate-100 bg-[#F8FAFC] px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900">{r.customer_name}</p>
                  <p className="text-[11px] text-slate-500">
                    {r.reservation_date} · {r.start_time.slice(0, 5)} · {r.party_size} guests
                  </p>
                </div>
                <StatusBadge
                  label={r.status}
                  tone={
                    r.status === "confirmed" || r.status === "seated"
                      ? "green"
                      : r.status === "pending"
                        ? "amber"
                        : "neutral"
                  }
                />
              </li>
            ))}
            {reservations.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">No upcoming reservations.</p>
            ) : null}
          </ul>

          {lowStockItems.length > 0 ? (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold text-amber-900">Inventory Warnings</span>
                <button
                  type="button"
                  onClick={() => onNavigateTab("inventory")}
                  className="font-semibold text-amber-800 underline"
                >
                  Restock
                </button>
              </div>
              <ul className="mt-1.5 space-y-1 text-[11px] text-amber-800">
                {lowStockItems.slice(0, 3).map((item) => (
                  <li key={item.menu_item_id}>
                    {item.item_name}: <strong>{item.quantity_on_hand}</strong> {item.unit} left
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}
