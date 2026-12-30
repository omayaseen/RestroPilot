import { CheckCircle2, Printer, Trash2, UtensilsCrossed, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { FoodImage } from "@/components/ui/FoodImage";
import { RollingNumber, SegmentedPillTabs, TactileStepper } from "@/components/ui/MotionPrimitives";
import { Skeleton } from "@/components/ui/Skeleton";
import { fetchLiveFloorPlan } from "@/features/floorPlan/api/floorPlanApi";
import {
  fetchPublicBranchMenu,
  placeCustomerOrder,
  quoteBranchCart,
} from "@/features/marketplace/api/marketplaceApi";
import { ItemCustomizationModal } from "@/features/marketplace/components/ItemCustomizationModal";
import type { CartBranchMeta, CartLineItem } from "@/features/marketplace/context/CartContext";
import {
  ORDER_TYPE_LABELS,
  type CartQuoteResponse,
  type OrderDetail,
  type OrderType,
  type PaymentMethod,
} from "@/features/marketplace/types/marketplace";
import type { BranchEffectiveMenuResponse, EffectiveMenuItem } from "@/features/menus/types/menu";
import { confirmBranchOrderPayment } from "@/features/operations/api/operationsApi";
import { ApiError } from "@/lib/apiClient";

export function StaffPosPanel({
  tenantId,
  branchId,
  brandName,
  branchName,
  currencyCode = "INR",
}: {
  tenantId: string;
  branchId: string;
  brandName: string;
  branchName: string;
  currencyCode?: string;
}) {
  const [menu, setMenu] = useState<BranchEffectiveMenuResponse | null>(null);
  const [tables, setTables] = useState<Array<{ id: string; table_number: string }>>([]);
  const [activeCatId, setActiveCatId] = useState<string>("all");
  const [loading, setLoading] = useState(true);

  const [items, setItems] = useState<CartLineItem[]>([]);
  const [orderType, setOrderType] = useState<OrderType>("dine_in");
  const [tableLabel, setTableLabel] = useState("T1");
  const [customerName, setCustomerName] = useState("Walk-in Guest");
  const [customerPhone, setCustomerPhone] = useState("0000000000");
  const [addressLine, setAddressLine] = useState("");
  const [city, setCity] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("pay_at_counter");
  const [markPaidImmediately, setMarkPaidImmediately] = useState(true);
  const [notes, setNotes] = useState("");

  const [quote, setQuote] = useState<CartQuoteResponse | null>(null);
  const [customizing, setCustomizing] = useState<EffectiveMenuItem | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<OrderDetail | null>(null);

  const loadPos = useCallback(async () => {
    setLoading(true);
    try {
      const [menuData, floorData] = await Promise.all([
        fetchPublicBranchMenu(branchId),
        fetchLiveFloorPlan(tenantId, branchId).catch(() => null),
      ]);
      setMenu(menuData);
      if (floorData) {
        const list = floorData.tables.map((t) => ({ id: t.table_id, table_number: t.table_number }));
        setTables(list);
        if (list[0]) setTableLabel(list[0].table_number);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load POS menu.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    void loadPos();
  }, [loadPos]);

  useEffect(() => {
    if (items.length === 0) {
      setQuote(null);
      return;
    }
    void quoteBranchCart(branchId, {
      order_type: orderType,
      items: items.map((i) => ({
        menu_item_id: i.menuItemId,
        quantity: i.quantity,
        selected_option_ids: i.selectedOptionIds,
        item_notes: i.itemNotes || null,
      })),
    })
      .then(setQuote)
      .catch(() => setQuote(null));
  }, [branchId, orderType, items]);

  const branchMeta: CartBranchMeta = useMemo(
    () => ({
      branchId,
      branchName,
      brandName,
      brandSlug: "",
      currencyCode,
    }),
    [branchId, branchName, brandName, currencyCode],
  );

  const addLine = (line: Omit<CartLineItem, "lineKey">) => {
    const key = `${line.menuItemId}|${[...line.selectedOptionIds].sort().join(",")}|${line.itemNotes}`;
    setItems((prev) => {
      const idx = prev.findIndex((i) => i.lineKey === key);
      if (idx >= 0) {
        return prev.map((i, k) =>
          k === idx ? { ...i, quantity: Math.min(100, i.quantity + line.quantity) } : i,
        );
      }
      return [...prev, { ...line, lineKey: key }];
    });
    setCustomizing(null);
  };

  const quickAdd = (item: EffectiveMenuItem) => {
    if (!item.effective_is_available) return;
    if (item.option_groups.some((g) => g.is_required)) {
      setCustomizing(item);
      return;
    }
    addLine({
      menuItemId: item.id,
      itemName: item.name,
      unitPrice: item.effective_price,
      quantity: 1,
      selectedOptionIds: [],
      selectedOptionLabels: [],
      itemNotes: "",
    });
  };

  const handleCheckoutPos = async () => {
    if (items.length === 0) return;
    setError(null);
    setSubmitting(true);
    try {
      const key =
        typeof crypto !== "undefined" && crypto.randomUUID
          ? crypto.randomUUID()
          : `pos-${Date.now()}`;
      const created = await placeCustomerOrder({
        branch_id: branchId,
        order_type: orderType,
        payment_method: orderType === "delivery" && paymentMethod === "pay_at_counter"
          ? "cash_on_delivery"
          : paymentMethod,
        items: items.map((i) => ({
          menu_item_id: i.menuItemId,
          quantity: i.quantity,
          selected_option_ids: i.selectedOptionIds,
          item_notes: i.itemNotes || null,
        })),
        dine_in_info: orderType === "dine_in" ? { table_label: tableLabel || "Counter" } : undefined,
        pickup_info:
          orderType === "takeaway"
            ? { contact_name: customerName || "Walk-in", contact_phone: customerPhone || "0000000000" }
            : undefined,
        delivery_address:
          orderType === "delivery"
            ? {
                recipient_name: customerName || "Guest",
                phone: customerPhone || "0000000000",
                address_line: addressLine || "Counter Entry",
                city: city || "Local",
              }
            : undefined,
        customer_notes: notes.trim() || undefined,
        idempotency_key: key,
      });

      let finalOrder = created;
      if (
        markPaidImmediately &&
        paymentMethod !== "pending_online" &&
        created.payment_status !== "paid"
      ) {
        finalOrder = await confirmBranchOrderPayment(tenantId, branchId, created.id, {
          note: "Collected at POS terminal",
          expected_version: created.version,
        });
      }

      setReceipt(finalOrder);
      setItems([]);
      setNotes("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit POS order.");
    } finally {
      setSubmitting(false);
    }
  };

  const categories = menu?.categories ?? [];
  const allItems = categories.flatMap((c) =>
    activeCatId === "all" || activeCatId === c.id ? c.items : [],
  );

  if (loading) {
    return <Skeleton className="h-96 w-full rounded-2xl" />;
  }

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      {/* Left: Visual Menu Catalog */}
      <div className="space-y-4 xl:col-span-8">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveCatId("all")}
            className={`rounded-full px-4 py-1.5 text-xs font-semibold transition ${
              activeCatId === "all"
                ? "bg-blue-900 text-white"
                : "border border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300"
            }`}
          >
            All Items
          </button>
          {categories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => setActiveCatId(cat.id)}
              className={`rounded-full px-4 py-1.5 text-xs font-semibold transition ${
                activeCatId === cat.id
                  ? "bg-blue-900 text-white"
                  : "border border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300"
              }`}
            >
              {cat.name}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
          {allItems.map((item) => {
            const disabled = !item.effective_is_available;
            return (
              <button
                key={item.id}
                type="button"
                disabled={disabled}
                onClick={() => quickAdd(item)}
                className={`rp-card group flex flex-col overflow-hidden rounded-2xl text-left transition ${
                  disabled
                    ? "cursor-not-allowed opacity-50"
                    : "hover:border-blue-500 hover:shadow-md active:scale-[0.98]"
                }`}
              >
                <div className="relative h-24 w-full overflow-hidden">
                  <FoodImage src={item.image_urls[0]} alt={item.name} className="h-full w-full" />
                  {item.option_groups.some((g) => g.is_required) ? (
                    <span className="absolute top-1.5 right-1.5 rounded-full bg-white/90 px-2 py-0.5 text-[9px] font-bold text-blue-800">
                      Options
                    </span>
                  ) : null}
                </div>
                <div className="flex flex-1 flex-col justify-between p-2.5">
                  <p className="line-clamp-2 text-xs font-bold text-slate-900">{item.name}</p>
                  <p className="mt-1 font-mono text-xs font-bold text-blue-800">
                    {currencyCode} {item.effective_price}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Right: POS Ticket */}
      <aside className="xl:col-span-4">
        <div className="rp-card sticky top-20 space-y-4 rounded-2xl p-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="font-display flex items-center gap-2 text-base font-bold text-slate-900">
              <UtensilsCrossed className="h-4 w-4 text-blue-800" />
              POS Ticket
            </h2>
            {items.length > 0 ? (
              <button
                type="button"
                onClick={() => setItems([])}
                className="text-[11px] font-semibold text-rose-600 hover:underline"
              >
                Clear
              </button>
            ) : null}
          </div>

          <SegmentedPillTabs
            layoutId="rp-pos-ordertype"
            variant="navy"
            size="sm"
            value={orderType}
            onChange={setOrderType}
            className="w-full"
            options={(["dine_in", "takeaway", "delivery"] as OrderType[]).map((ot) => ({
              value: ot,
              label: ORDER_TYPE_LABELS[ot],
            }))}
          />

          {orderType === "dine_in" ? (
            <select
              value={tableLabel}
              onChange={(e) => setTableLabel(e.target.value)}
              className="rp-input w-full rounded-xl px-3 py-2 text-xs"
            >
              {tables.length > 0 ? (
                tables.map((t) => (
                  <option key={t.id} value={t.table_number}>
                    Table {t.table_number}
                  </option>
                ))
              ) : (
                <option value="Counter">Counter</option>
              )}
            </select>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <input
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="Guest name"
                className="rp-input rounded-xl px-3 py-1.5 text-xs"
              />
              <input
                value={customerPhone}
                onChange={(e) => setCustomerPhone(e.target.value)}
                placeholder="Phone"
                className="rp-input rounded-xl px-3 py-1.5 text-xs"
              />
              {orderType === "delivery" ? (
                <>
                  <input
                    value={addressLine}
                    onChange={(e) => setAddressLine(e.target.value)}
                    placeholder="Street address"
                    className="rp-input col-span-2 rounded-xl px-3 py-1.5 text-xs"
                  />
                  <input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="City"
                    className="rp-input col-span-2 rounded-xl px-3 py-1.5 text-xs"
                  />
                </>
              ) : null}
            </div>
          )}

          {items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] py-8 text-center text-xs text-slate-400">
              Tap dishes to add to ticket
            </div>
          ) : (
            <ul className="max-h-56 divide-y divide-slate-100 overflow-y-auto text-xs">
              {items.map((item) => (
                <li key={item.lineKey} className="space-y-1.5 py-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900">{item.itemName}</p>
                      {item.selectedOptionLabels.length > 0 ? (
                        <p className="text-[10px] text-slate-500">
                          {item.selectedOptionLabels.join(", ")}
                        </p>
                      ) : null}
                    </div>
                    <span className="font-mono font-bold text-slate-900">
                      {currencyCode} {(Number(item.unitPrice) * item.quantity).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <TactileStepper
                      size="sm"
                      min={0}
                      max={100}
                      value={item.quantity}
                      onChange={(nextQty) =>
                        setItems((prev) =>
                          prev
                            .map((i) =>
                              i.lineKey === item.lineKey ? { ...i, quantity: nextQty } : i,
                            )
                            .filter((i) => i.quantity > 0),
                        )
                      }
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setItems((prev) => prev.filter((i) => i.lineKey !== item.lineKey))
                      }
                      className="text-rose-500 transition hover:text-rose-700 active:scale-90"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Kitchen notes..."
            className="rp-input w-full rounded-xl px-3 py-1.5 text-xs"
          />

          <div className="space-y-1 border-t border-slate-100 pt-2 text-xs text-slate-600">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span className="font-mono">{currencyCode} {quote?.subtotal ?? "0.00"}</span>
            </div>
            <div className="flex justify-between">
              <span>Tax</span>
              <span className="font-mono">{currencyCode} {quote?.tax_amount ?? "0.00"}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-slate-900">
              <span>Total</span>
              <span className="inline-flex items-center gap-1 font-mono text-blue-800">
                {currencyCode} <RollingNumber value={quote?.total_amount ?? "0.00"} />
              </span>
            </div>
          </div>

          <div className="space-y-2">
            <select
              value={paymentMethod}
              onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
              className="rp-input w-full rounded-xl px-3 py-2 text-xs"
            >
              <option value="pay_at_counter">Cash / Card at Counter</option>
              <option value="pending_online">Online Payment Link</option>
            </select>
            {paymentMethod !== "pending_online" ? (
              <label className="flex items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={markPaidImmediately}
                  onChange={(e) => setMarkPaidImmediately(e.target.checked)}
                  className="accent-blue-900"
                />
                Mark paid immediately on submit
              </label>
            ) : null}
          </div>

          {error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          ) : null}

          <button
            type="button"
            disabled={items.length === 0 || submitting}
            onClick={() => void handleCheckoutPos()}
            className="rp-btn-tactile w-full rounded-full bg-blue-900 py-3 text-xs font-bold text-white shadow-sm hover:bg-blue-950 disabled:bg-slate-300 disabled:text-slate-500"
          >
            {submitting ? (
              "Submitting..."
            ) : (
              <span className="inline-flex items-center justify-center gap-1">
                Submit Order · {currencyCode} <RollingNumber value={quote?.total_amount ?? "0.00"} />
              </span>
            )}
          </button>
        </div>
      </aside>

      {customizing ? (
        <ItemCustomizationModal
          branch={branchMeta}
          item={customizing}
          orderingEnabled={true}
          onClose={() => setCustomizing(null)}
          onAdd={addLine}
        />
      ) : null}

      {/* Printable POS Receipt Modal */}
      {receipt ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs"
        >
          <div className="rp-printable-receipt w-full max-w-sm rounded-3xl border border-[#E2E8F0] bg-white p-6 shadow-2xl">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2 text-emerald-700">
                <CheckCircle2 className="h-5 w-5" />
                <span className="text-sm font-bold">Order Created</span>
              </div>
              <button
                type="button"
                onClick={() => setReceipt(null)}
                className="rp-no-print rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-4 border-y border-dashed border-slate-300 py-3 text-center">
              <p className="font-display text-base font-extrabold text-slate-900">
                {receipt.brand_name_snapshot}
              </p>
              <p className="text-xs text-slate-500">{receipt.branch_name_snapshot}</p>
              <p className="mt-1 font-mono text-sm font-bold text-slate-900">
                {receipt.order_number}
              </p>
            </div>
            <ul className="my-3 space-y-1.5 text-xs">
              {receipt.items.map((it) => (
                <li key={it.id} className="flex justify-between">
                  <span>
                    {it.quantity}× {it.item_name_snapshot}
                  </span>
                  <span className="font-mono">{receipt.currency_code} {it.line_total}</span>
                </li>
              ))}
            </ul>
            <div className="border-t border-dashed border-slate-300 pt-2 text-xs">
              <div className="flex justify-between">
                <span>Tax</span>
                <span className="font-mono">{receipt.currency_code} {receipt.tax_amount}</span>
              </div>
              <div className="mt-1 flex justify-between text-sm font-bold">
                <span>Total</span>
                <span className="font-mono">{receipt.currency_code} {receipt.total_amount}</span>
              </div>
              <p className="mt-1 text-center text-[11px] uppercase text-slate-500">
                Status: {receipt.payment_status.replaceAll("_", " ")}
              </p>
            </div>
            <div className="rp-no-print mt-4 flex gap-2">
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-slate-900 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <Printer className="h-3.5 w-3.5" />
                Print Receipt
              </button>
              <button
                type="button"
                onClick={() => setReceipt(null)}
                className="rounded-full border border-[#E2E8F0] px-4 py-2 text-xs font-semibold text-slate-700"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
