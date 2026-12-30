import { useCallback, useEffect, useState } from "react";
import {
  downloadTenantOrdersCsv,
  fetchTenantAnalytics,
  fetchTenantOrdersReport,
} from "@/features/analytics/api/analyticsApi";
import type {
  PaginatedOrdersReport,
  TenantAnalyticsOverview,
} from "@/features/analytics/types/analytics";
import type { Branch } from "@/features/staff/types/staff";
import { ApiError } from "@/lib/apiClient";

export function AnalyticsDashboardPanel({
  tenantId,
  branches,
}: {
  tenantId: string;
  branches: Branch[];
}) {
  const [branchId, setBranchId] = useState<string>("");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [granularity, setGranularity] = useState<"daily" | "weekly" | "monthly">("daily");
  const [page, setPage] = useState(1);

  const [data, setData] = useState<TenantAnalyticsOverview | null>(null);
  const [report, setReport] = useState<PaginatedOrdersReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, rep] = await Promise.all([
        fetchTenantAnalytics(tenantId, {
          branch_id: branchId || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          granularity,
        }),
        fetchTenantOrdersReport(tenantId, {
          branch_id: branchId || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          page,
          page_size: 15,
        }),
      ]);
      setData(ov);
      setReport(rep);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, dateFrom, dateTo, granularity, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleExport = async () => {
    try {
      await downloadTenantOrdersCsv(tenantId, {
        branch_id: branchId || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
    } catch {
      setError("Could not export CSV report.");
    }
  };

  const maxRev = Math.max(
    1,
    ...(data?.sales_series.map((p) => Number(p.paid_revenue)) ?? [1]),
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Business Analytics &amp; Reports</h2>
          <p className="text-xs text-slate-500">
            SQL-aggregated revenue (excludes unpaid, failed, cancelled &amp; refunded amounts).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleExport()}
          className="rounded-lg bg-blue-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
        >
          Export CSV
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white p-3 text-xs">
        <select
          value={branchId}
          onChange={(e) => {
            setBranchId(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-slate-900"
        >
          <option value="">All Accessible Branches</option>
          {branches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name} ({b.code})
            </option>
          ))}
        </select>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900"
        />
        <span className="text-slate-500">to</span>
        <input
          type="date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900"
        />
        <div className="ml-auto flex gap-1">
          {(["daily", "weekly", "monthly"] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGranularity(g)}
              className={`rounded-lg px-2.5 py-1 capitalize ${
                granularity === g
                  ? "bg-blue-900 font-semibold text-white"
                  : "border border-[#CBD5E1] bg-slate-100 text-slate-700"
              }`}
            >
              {g}
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {loading && !data ? (
        <p className="text-xs text-slate-500">Loading analytics...</p>
      ) : data ? (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
              <p className="text-[11px] text-emerald-800">Recognised Paid Revenue</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">
                ₹{Number(data.recognised_paid_revenue).toFixed(2)}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[11px] text-slate-500">Total Orders</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">{data.total_orders}</p>
              <p className="text-[10px] text-slate-500">
                {data.paid_orders} paid · {data.cancelled_or_rejected_orders} cancelled
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[11px] text-slate-500">Average Order Value</p>
              <p className="mt-1 font-mono text-xl font-bold text-blue-800">
                ₹{Number(data.average_order_value).toFixed(2)}
              </p>
            </div>
            <div className="rounded-2xl border border-amber-200 bg-blue-50 p-4">
              <p className="text-[11px] text-blue-900">Unpaid Active Value</p>
              <p className="mt-1 font-mono text-xl font-bold text-blue-800">
                ₹{Number(data.unpaid_amount).toFixed(2)}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[11px] text-slate-500">Refunds / Tax</p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900">
                -₹{Number(data.refunded_amount).toFixed(2)}
              </p>
              <p className="text-[10px] text-slate-500">
                Tax: ₹{Number(data.tax_collected).toFixed(2)}
              </p>
            </div>
          </div>

          {/* Revenue Series Chart (pure SVG) */}
          <section className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Paid Revenue Over Time ({data.granularity})
            </h3>
            {data.sales_series.length === 0 ? (
              <p className="mt-3 text-xs text-slate-500">No sales in selected date range.</p>
            ) : (
              <div className="mt-4 flex h-44 items-end gap-2 overflow-x-auto pb-2">
                {data.sales_series.map((pt) => {
                  const pct = Math.max(6, (Number(pt.paid_revenue) / maxRev) * 100);
                  return (
                    <div
                      key={pt.period}
                      className="flex h-full min-w-12 flex-1 flex-col items-center justify-end gap-1"
                    >
                      <span className="font-mono text-[10px] text-emerald-700">
                        ₹{Number(pt.paid_revenue).toFixed(0)}
                      </span>
                      <div className="flex w-full flex-1 items-end justify-center">
                        <div
                          className="w-full max-w-12 rounded-t-md bg-emerald-500 transition hover:bg-emerald-400"
                          style={{ height: `${pct}%` }}
                          title={`${pt.period}: ₹${pt.paid_revenue} (${pt.order_count} orders)`}
                        />
                      </div>
                      <span className="text-[10px] text-slate-500">{pt.period.slice(5)}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Breakdowns Grid */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Sales by Order Type</h3>
              {data.sales_by_order_type.map((m) => (
                <div key={m.order_type} className="flex justify-between text-slate-700">
                  <span className="capitalize">{m.order_type.replace("_", " ")}</span>
                  <span className="font-mono">
                    {m.order_count} · ₹{Number(m.paid_revenue).toFixed(2)}
                  </span>
                </div>
              ))}
            </div>

            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Payment Method Breakdown</h3>
              {data.payment_method_breakdown.map((m) => (
                <div key={m.payment_method} className="flex justify-between text-slate-700">
                  <span className="capitalize">{m.payment_method.replace(/_/g, " ")}</span>
                  <span className="font-mono">
                    <span className="text-emerald-700">₹{Number(m.paid_amount).toFixed(2)}</span>
                    {" / "}
                    <span className="text-blue-800">₹{Number(m.unpaid_amount).toFixed(2)}</span>
                  </span>
                </div>
              ))}
            </div>

            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Order Status Distribution</h3>
              {data.order_status_distribution.map((s) => (
                <div key={s.status} className="flex justify-between text-slate-700">
                  <span className="capitalize">{s.status.replace(/_/g, " ")}</span>
                  <span className="font-mono font-bold text-slate-900">{s.order_count}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Menu Performance & Branch Comparison */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Best-Selling Menu Items</h3>
              {data.best_selling_items.length === 0 ? (
                <p className="text-slate-500">No items sold yet.</p>
              ) : (
                data.best_selling_items.map((item) => (
                  <div key={item.menu_item_id} className="flex justify-between text-slate-700">
                    <span>{item.item_name}</span>
                    <span className="font-mono">
                      {item.quantity_sold} sold · ₹{Number(item.revenue).toFixed(2)}
                    </span>
                  </div>
                ))
              )}
            </div>

            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Branch Comparison</h3>
              {data.branch_comparison.map((b) => (
                <div key={b.branch_id} className="flex justify-between text-slate-700">
                  <span>
                    {b.branch_name} <span className="text-slate-500">({b.branch_code})</span>
                  </span>
                  <span className="font-mono">
                    {b.paid_orders}/{b.total_orders} paid · ₹{Number(b.paid_revenue).toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Paginated Detailed Orders Report */}
          {report ? (
            <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">
                  Orders Report ({report.total} total)
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                    className="rounded border border-[#CBD5E1] px-2 py-1 text-slate-700 disabled:opacity-40"
                  >
                    Prev
                  </button>
                  <span className="text-slate-500">
                    Page {report.page} / {report.total_pages}
                  </span>
                  <button
                    type="button"
                    disabled={page >= report.total_pages}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded border border-[#CBD5E1] px-2 py-1 text-slate-700 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#E2E8F0] text-[10px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Order</th>
                      <th className="py-2 pr-3">Branch</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3">Payment</th>
                      <th className="py-2 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100/70">
                    {report.items.map((row) => (
                      <tr key={row.id}>
                        <td className="py-2 pr-3 font-mono text-slate-900">{row.order_number}</td>
                        <td className="py-2 pr-3 text-slate-700">{row.branch_name}</td>
                        <td className="py-2 pr-3 capitalize text-slate-700">
                          {row.status.replace(/_/g, " ")}
                        </td>
                        <td className="py-2 pr-3 capitalize text-slate-700">
                          {row.payment_status.replace(/_/g, " ")}
                        </td>
                        <td className="py-2 text-right font-mono text-slate-900">
                          {row.currency_code} {Number(row.total_amount).toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
