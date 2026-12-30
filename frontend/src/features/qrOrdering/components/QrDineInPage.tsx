import {
  CheckCircle2,
  Clock,
  Plus,
  QrCode,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  UtensilsCrossed,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { FoodImage } from "@/components/ui/FoodImage";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge, getOrderStatusTone } from "@/components/ui/StatusBadge";
import { fetchPublicBranchMenu } from "@/features/marketplace/api/marketplaceApi";
import { ItemCustomizationModal } from "@/features/marketplace/components/ItemCustomizationModal";
import { useCart, type CartBranchMeta } from "@/features/marketplace/context/CartContext";
import { ORDER_STATUS_LABELS, type OrderDetail } from "@/features/marketplace/types/marketplace";
import type { BranchEffectiveMenuResponse, EffectiveMenuItem } from "@/features/menus/types/menu";
import {
  fetchGuestQrOrder,
  fetchPublicQrContext,
  fetchPublicQrSession,
  openOrJoinQrSession,
} from "@/features/qrOrdering/api/qrApi";
import type {
  PublicQrContextResponse,
  PublicQrSessionResponse,
} from "@/features/qrOrdering/types/qrOrdering";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

export function QrDineInPage({ qrToken }: { qrToken: string }) {
  const { cart, itemCount, estimatedSubtotal, addItem, setQrContext } = useCart();
  const { search } = useRouter();
  const params = new URLSearchParams(search);
  const justOrderedNum = params.get("ordered");
  const justOrderedId = params.get("orderId");

  const [ctx, setCtx] = useState<PublicQrContextResponse | null>(null);
  const [sessionData, setSessionData] = useState<PublicQrSessionResponse | null>(null);
  const [menu, setMenu] = useState<BranchEffectiveMenuResponse | null>(null);
  const [activeCatId, setActiveCatId] = useState<string>("all");
  const [customizingItem, setCustomizingItem] = useState<EffectiveMenuItem | null>(null);
  const [recentOrder, setRecentOrder] = useState<OrderDetail | null>(null);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qrCtx = await fetchPublicQrContext(qrToken);
      setCtx(qrCtx);

      if (!qrCtx.is_ordering_enabled || !qrCtx.supports_dine_in) {
        setError("Dine-in QR ordering is currently paused at this branch.");
        return;
      }

      const [sess, menuRes] = await Promise.all([
        openOrJoinQrSession(qrToken),
        fetchPublicBranchMenu(qrCtx.branch_id),
      ]);
      setSessionData(sess);
      setMenu(menuRes);
      setQrContext({
        qrToken,
        sessionToken: sess.session_token,
        tableNumber: sess.table_number,
        branchId: sess.branch_id,
      });

      if (justOrderedId) {
        try {
          const detail = await fetchGuestQrOrder(sess.session_token, justOrderedId);
          setRecentOrder(detail);
        } catch {
          setRecentOrder(null);
        }
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "This table QR code is invalid or no longer active.",
      );
    } finally {
      setLoading(false);
    }
  }, [qrToken, setQrContext, justOrderedId]);

  useEffect(() => {
    void load();
  }, [load]);

  const refreshSession = useCallback(async () => {
    if (!sessionData) return;
    setRefreshing(true);
    try {
      const updated = await fetchPublicQrSession(sessionData.session_token);
      setSessionData(updated);
      if (justOrderedId) {
        try {
          setRecentOrder(await fetchGuestQrOrder(updated.session_token, justOrderedId));
        } catch {
          // ignore
        }
      }
    } catch {
      // session may have closed
    } finally {
      setRefreshing(false);
    }
  }, [sessionData, justOrderedId]);

  useEffect(() => {
    if (!sessionData || sessionData.session.orders.length === 0) return;
    const timer = window.setInterval(() => {
      void refreshSession();
    }, 8000);
    return () => window.clearInterval(timer);
  }, [sessionData, refreshSession]);

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-36 w-full rounded-[26px]" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Skeleton className="h-28 w-full rounded-2xl" />
          <Skeleton className="h-28 w-full rounded-2xl" />
        </div>
      </div>
    );
  }

  if (error || !ctx || !sessionData) {
    return (
      <EmptyState
        icon={<QrCode className="h-6 w-6" />}
        title="QR Table Unavailable"
        description={error || "Unable to open this table session. Please ask a server for help."}
        action={
          <Link
            to="/"
            className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
          >
            Browse Marketplace
          </Link>
        }
      />
    );
  }

  const branchMeta: CartBranchMeta = {
    branchId: ctx.branch_id,
    branchName: ctx.branch_name,
    brandName: ctx.brand_name,
    brandSlug: ctx.brand_slug,
    currencyCode: ctx.currency_code,
  };

  const handleAddConfirmed = (item: Parameters<typeof addItem>[1]) => {
    addItem(branchMeta, item, {
      replaceBranch: cart.branch?.branchId !== ctx.branch_id,
    });
    setQrContext({
      qrToken,
      sessionToken: sessionData.session_token,
      tableNumber: sessionData.table_number,
      branchId: sessionData.branch_id,
    });
    setNotice(`Added ${item.quantity} × ${item.itemName} to your Table ${ctx.table_number} order.`);
    setCustomizingItem(null);
    window.setTimeout(() => setNotice(null), 3200);
  };

  const categories = menu?.categories ?? [];
  const displayed =
    activeCatId === "all" ? categories : categories.filter((c) => c.id === activeCatId);

  return (
    <PageTransition className="space-y-6 pb-24">
      {/* Guest Order Confirmation Callout */}
      {justOrderedNum ? (
        <div className="rp-card flex flex-wrap items-center justify-between gap-3 rounded-2xl border-emerald-200 bg-emerald-50/90 p-4">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            <div>
              <p className="text-sm font-bold text-emerald-950">
                Order {justOrderedNum} sent straight to the kitchen!
              </p>
              <p className="text-xs text-emerald-800">
                No account needed. You can keep adding rounds below for Table {ctx.table_number}.
              </p>
            </div>
          </div>
          {recentOrder ? (
            <StatusBadge
              label={ORDER_STATUS_LABELS[recentOrder.status]}
              tone={getOrderStatusTone(recentOrder.status)}
              dot
            />
          ) : null}
        </div>
      ) : null}

      {/* Verified Table Hero Card */}
      <section className="rp-card overflow-hidden rounded-[26px] border-blue-200/80 bg-gradient-to-br from-[#EFF6FF] via-white to-[#F8FAFC] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge
                label={`Verified Table · ${ctx.floor_name}${ctx.section_name ? ` / ${ctx.section_name}` : ""}`}
                tone="green"
                dot
              />
              <StatusBadge label="No sign-in required" tone="orange" />
            </div>
            <h1 className="font-display mt-3 text-2xl font-extrabold text-slate-900 sm:text-3xl">
              {ctx.brand_name} — Table {ctx.table_number}
            </h1>
            <p className="mt-1 text-xs text-slate-600 sm:text-sm">
              {ctx.branch_name} · Seats {ctx.capacity} · Order multiple rounds in one active table
              session.
            </p>
          </div>

          <Link
            to="/checkout"
            className="inline-flex items-center gap-2 rounded-full bg-blue-900 px-5 py-2.5 text-xs font-semibold text-white shadow-sm shadow-blue-900/20 transition hover:bg-blue-950"
          >
            <ShoppingBag className="h-4 w-4" />
            Checkout ({itemCount}) · {ctx.currency_code} {estimatedSubtotal}
          </Link>
        </div>

        {/* Active Session Rounds Tracker */}
        {sessionData.session.orders.length > 0 ? (
          <div className="mt-5 border-t border-[#E2E8F0] pt-4">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Table Session Orders ({sessionData.session.orders.length})
              </p>
              <button
                type="button"
                onClick={() => void refreshSession()}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-800 hover:underline"
              >
                <RefreshCw className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`} />
                Refresh status
              </button>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {sessionData.session.orders.map((o) => (
                <div
                  key={o.id}
                  className="inline-flex items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs shadow-2xs"
                >
                  <span className="font-mono font-bold text-slate-900">{o.order_number}</span>
                  <StatusBadge
                    label={ORDER_STATUS_LABELS[o.status]}
                    tone={getOrderStatusTone(o.status)}
                    dot
                  />
                  <span className="font-mono text-slate-500">
                    {o.currency_code} {Number(o.total_amount).toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </section>

      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
          {notice}
        </div>
      ) : null}

      {/* Category Pills */}
      {categories.length > 0 ? (
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <button
            type="button"
            onClick={() => setActiveCatId("all")}
            className={`shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition ${
              activeCatId === "all"
                ? "bg-blue-900 text-white shadow-xs"
                : "border border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300"
            }`}
          >
            All dishes
          </button>
          {categories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => setActiveCatId(cat.id)}
              className={`shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition ${
                activeCatId === cat.id
                  ? "bg-blue-900 text-white shadow-xs"
                  : "border border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300"
              }`}
            >
              {cat.name}
            </button>
          ))}
        </div>
      ) : null}

      {/* Menu Grid */}
      {displayed.length === 0 ? (
        <EmptyState
          icon={<UtensilsCrossed className="h-6 w-6" />}
          title="No dishes available"
          description="This branch has no active items in this category right now."
        />
      ) : (
        <div className="space-y-7">
          {displayed.map((cat) => (
            <section key={cat.id} className="space-y-3">
              <h2 className="font-display text-xl font-bold text-slate-900">{cat.name}</h2>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {cat.items.map((item) => {
                  const disabled = !item.effective_is_available;
                  return (
                    <article
                      key={item.id}
                      className={`rp-card flex gap-3.5 rounded-2xl p-3.5 ${
                        disabled ? "opacity-60" : "hover:border-blue-300"
                      }`}
                    >
                      <div className="h-24 w-24 shrink-0 overflow-hidden rounded-xl">
                        <FoodImage
                          src={item.image_urls[0]}
                          alt={item.name}
                          className="h-full w-full"
                        />
                      </div>
                      <div className="flex min-w-0 flex-1 flex-col justify-between">
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h3 className="font-display text-sm font-bold text-slate-900">
                              {item.name}
                            </h3>
                            <span className="shrink-0 font-mono text-sm font-bold text-blue-800">
                              {ctx.currency_code} {Number(item.effective_price).toFixed(2)}
                            </span>
                          </div>
                          {item.description ? (
                            <p className="mt-1 line-clamp-2 text-xs text-slate-500">
                              {item.description}
                            </p>
                          ) : null}
                          <div className="mt-1.5 flex flex-wrap gap-1.5">
                            {item.base_prep_time_minutes ? (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                                <Clock className="h-2.5 w-2.5" />
                                {item.base_prep_time_minutes}m
                              </span>
                            ) : null}
                            {item.option_groups.length > 0 ? (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-800">
                                <Sparkles className="h-2.5 w-2.5" />
                                Options
                              </span>
                            ) : null}
                          </div>
                        </div>
                        <div className="mt-2 flex justify-end">
                          <button
                            type="button"
                            disabled={disabled}
                            onClick={() => setCustomizingItem(item)}
                            className="inline-flex items-center gap-1 rounded-full bg-blue-900 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-blue-950 disabled:bg-slate-200 disabled:text-slate-500"
                          >
                            <Plus className="h-3.5 w-3.5" />
                            {disabled ? "Sold out" : "Add"}
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Sticky Bottom Cart Bar (mobile/tablet; desktop uses header button) */}
      {itemCount > 0 ? (
        <div className="rp-no-print fixed right-4 bottom-4 left-4 z-30 mx-auto max-w-lg sm:hidden">
          <Link
            to="/checkout"
            className="flex items-center justify-between rounded-2xl bg-blue-900 px-5 py-3.5 text-sm font-semibold text-white shadow-xl shadow-blue-950/20 transition hover:bg-blue-950"
          >
            <span className="inline-flex items-center gap-2">
              <span className="flex h-6 min-w-6 items-center justify-center rounded-full bg-white text-xs font-bold text-blue-800">
                {itemCount}
              </span>
              Review Table {ctx.table_number} Order
            </span>
            <span className="font-mono">
              {ctx.currency_code} {estimatedSubtotal}
            </span>
          </Link>
        </div>
      ) : null}

      {customizingItem ? (
        <ItemCustomizationModal
          branch={branchMeta}
          item={customizingItem}
          orderingEnabled={ctx.is_ordering_enabled && ctx.supports_dine_in}
          onClose={() => setCustomizingItem(null)}
          onAdd={handleAddConfirmed}
        />
      ) : null}
    </PageTransition>
  );
}
