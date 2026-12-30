import { ArrowRight, ShoppingBag } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import {
  StatusBadge,
  getOrderStatusTone,
  getPaymentStatusTone,
} from "@/components/ui/StatusBadge";
import { fetchMyOrders } from "@/features/marketplace/api/marketplaceApi";
import {
  ORDER_STATUS_LABELS,
  ORDER_TYPE_LABELS,
  PAYMENT_METHOD_LABELS,
  type OrderSummary,
} from "@/features/marketplace/types/marketplace";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";

export function OrderHistoryPage() {
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchMyOrders()
      .then(setOrders)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load orders."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="mx-auto max-w-4xl space-y-3">
        <Skeleton className="h-24 w-full rounded-2xl" />
        <Skeleton className="h-24 w-full rounded-2xl" />
        <Skeleton className="h-24 w-full rounded-2xl" />
      </div>
    );
  }

  return (
    <PageTransition className="mx-auto max-w-4xl space-y-6 pb-10">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-slate-900 sm:text-3xl">
          My Orders
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Track active orders and revisit past receipts.
        </p>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {orders.length === 0 ? (
        <EmptyState
          icon={<ShoppingBag className="h-6 w-6" />}
          title="No orders yet"
          description="Browse restaurants on the marketplace and place your first order."
          action={
            <Link
              to="/"
              className="rounded-full bg-blue-900 px-5 py-2.5 text-xs font-semibold text-white hover:bg-blue-950"
            >
              Browse Restaurants
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {orders.map((o) => (
            <Link
              key={o.id}
              to={`/orders/${o.id}`}
              className="rp-card rp-card-hover flex flex-wrap items-center justify-between gap-4 rounded-2xl p-5"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold text-slate-900">
                    {o.order_number}
                  </span>
                  <StatusBadge
                    label={ORDER_STATUS_LABELS[o.status]}
                    tone={getOrderStatusTone(o.status)}
                    dot
                  />
                  <StatusBadge
                    label={
                      o.payment_status === "paid"
                        ? "Paid"
                        : o.payment_status === "failed"
                          ? "Failed"
                          : PAYMENT_METHOD_LABELS[o.payment_method]
                    }
                    tone={getPaymentStatusTone(o.payment_status)}
                  />
                </div>
                <p className="font-display mt-1.5 text-base font-bold text-slate-900">
                  {o.brand_name_snapshot}{" "}
                  <span className="font-sans text-xs font-medium text-slate-500">
                    · {o.branch_name_snapshot}
                  </span>
                </p>
                <p className="text-xs text-slate-500">
                  {ORDER_TYPE_LABELS[o.order_type]} · {o.item_count} item
                  {o.item_count === 1 ? "" : "s"} · {new Date(o.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span className="font-mono text-base font-bold text-blue-800">
                  {o.currency_code} {o.total_amount}
                </span>
                <ArrowRight className="h-4 w-4 text-slate-400" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </PageTransition>
  );
}
