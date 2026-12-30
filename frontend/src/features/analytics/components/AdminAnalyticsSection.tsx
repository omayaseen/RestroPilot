import { useCallback, useEffect, useState } from "react";
import { fetchPlatformAnalytics } from "@/features/analytics/api/analyticsApi";
import type { PlatformAnalyticsOverview } from "@/features/analytics/types/analytics";
import { ApiError } from "@/lib/apiClient";

export function AdminAnalyticsSection() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState<PlatformAnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const ov = await fetchPlatformAnalytics({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setData(ov);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load platform analytics.");
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white p-3 text-xs">
        <span className="text-slate-500">Date Filter:</span>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1 text-slate-900"
        />
        <span className="text-slate-500">to</span>
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1 text-slate-900"
        />
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {loading && !data ? (
        <p className="text-xs text-slate-500">Loading platform metrics...</p>
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-xs text-slate-500">Restaurants</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{data.total_restaurants}</p>
              <p className="text-[11px] text-slate-500">
                {data.active_restaurants} active · {data.suspended_restaurants} suspended
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-xs text-slate-500">Applications</p>
              <p className="mt-1 text-2xl font-bold text-blue-800">{data.pending_applications}</p>
              <p className="text-[11px] text-slate-500">
                pending · {data.approved_applications} approved
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-xs text-slate-500">Total Branches / Orders</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {data.total_branches} / {data.platform_orders}
              </p>
              <p className="text-[11px] text-emerald-700">
                ₹{Number(data.platform_paid_revenue).toFixed(2)} paid revenue
              </p>
            </div>
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-xs text-slate-500">Payment Transactions</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">
                {data.captured_transactions}
              </p>
              <p className="text-[11px] text-rose-700">{data.failed_transactions} failed</p>
            </div>
          </div>

          <section className="overflow-x-auto rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-900">Restaurant Activity</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E2E8F0] text-[10px] uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Restaurant</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Branches</th>
                  <th className="py-2 pr-3">Orders</th>
                  <th className="py-2 text-right">Paid Revenue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100/70">
                {data.restaurant_activity.map((r) => (
                  <tr key={r.tenant_id}>
                    <td className="py-2 pr-3 font-medium text-slate-900">{r.tenant_name}</td>
                    <td className="py-2 pr-3 capitalize text-slate-700">{r.tenant_status}</td>
                    <td className="py-2 pr-3 text-slate-700">{r.branch_count}</td>
                    <td className="py-2 pr-3 text-slate-700">{r.order_count}</td>
                    <td className="py-2 text-right font-mono text-emerald-700">
                      ₹{Number(r.paid_revenue).toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      ) : null}
    </div>
  );
}
