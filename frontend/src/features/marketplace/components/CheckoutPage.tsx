import {
  AlertCircle,
  ArrowLeft,
  CreditCard,
  Lock,
  Minus,
  Plus,
  QrCode,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageTransition } from "@/components/ui/PageTransition";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useAuth } from "@/features/auth/context/AuthContext";
import {
  fetchPublicBrand,
  placeCustomerOrder,
  quoteBranchCart,
} from "@/features/marketplace/api/marketplaceApi";
import { useCart } from "@/features/marketplace/context/CartContext";
import {
  ORDER_TYPE_LABELS,
  PAYMENT_METHOD_LABELS,
  type CartQuoteResponse,
  type OrderType,
  type PaymentMethod,
  type PublicBranchSummary,
} from "@/features/marketplace/types/marketplace";
import { placeGuestQrOrder } from "@/features/qrOrdering/api/qrApi";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

const DRAFT_KEY = "restropilot_checkout_draft_v1";

function makeIdempotencyKey(): string {
  return typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `ord-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

interface CheckoutDraft {
  orderType?: OrderType;
  paymentMethod?: PaymentMethod;
  tableLabel?: string;
  guestCount?: string;
  contactName?: string;
  contactPhone?: string;
  pickupTime?: string;
  addressLine?: string;
  city?: string;
  stateRegion?: string;
  postalCode?: string;
  deliveryInstructions?: string;
  customerNotes?: string;
}

function loadDraft(): CheckoutDraft {
  try {
    const raw = window.sessionStorage.getItem(DRAFT_KEY);
    return raw ? (JSON.parse(raw) as CheckoutDraft) : {};
  } catch {
    return {};
  }
}

export function CheckoutPage() {
  const { user, isAuthenticated } = useAuth();
  const {
    cart,
    updateQuantity,
    removeItem,
    removeByMenuItemIds,
    syncLinePrices,
    clearQrContext,
    clearCart,
  } = useCart();
  const activeQr =
    cart.qrContext && cart.branch && cart.qrContext.branchId === cart.branch.branchId
      ? cart.qrContext
      : null;
  const { navigate } = useRouter();
  const initialDraft = useMemo(() => loadDraft(), []);

  const [branchInfo, setBranchInfo] = useState<PublicBranchSummary | null>(null);
  const [orderType, setOrderType] = useState<OrderType>(
    activeQr ? "dine_in" : initialDraft.orderType || "takeaway",
  );
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>(
    initialDraft.paymentMethod || "pay_at_counter",
  );
  const [quote, setQuote] = useState<CartQuoteResponse | null>(null);
  const [quoting, setQuoting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const idempotencyKeyRef = useRef<string>(makeIdempotencyKey());

  const [guestName, setGuestName] = useState("");
  const [tableLabel, setTableLabel] = useState(initialDraft.tableLabel ?? "");
  const [guestCount, setGuestCount] = useState(initialDraft.guestCount ?? "2");
  const [contactName, setContactName] = useState(initialDraft.contactName || user?.full_name || "");
  const [contactPhone, setContactPhone] = useState(initialDraft.contactPhone || user?.phone || "");
  const [pickupTime, setPickupTime] = useState(initialDraft.pickupTime ?? "");
  const [addressLine, setAddressLine] = useState(initialDraft.addressLine ?? "");
  const [city, setCity] = useState(initialDraft.city ?? "");
  const [stateRegion, setStateRegion] = useState(initialDraft.stateRegion ?? "");
  const [postalCode, setPostalCode] = useState(initialDraft.postalCode ?? "");
  const [deliveryInstructions, setDeliveryInstructions] = useState(
    initialDraft.deliveryInstructions ?? "",
  );
  const [customerNotes, setCustomerNotes] = useState(initialDraft.customerNotes ?? "");

  // Persist draft across login redirects
  useEffect(() => {
    try {
      const draft: CheckoutDraft = {
        orderType,
        paymentMethod,
        tableLabel,
        guestCount,
        contactName,
        contactPhone,
        pickupTime,
        addressLine,
        city,
        stateRegion,
        postalCode,
        deliveryInstructions,
        customerNotes,
      };
      window.sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    } catch {
      // ignore storage errors
    }
  }, [
    orderType,
    paymentMethod,
    tableLabel,
    guestCount,
    contactName,
    contactPhone,
    pickupTime,
    addressLine,
    city,
    stateRegion,
    postalCode,
    deliveryInstructions,
    customerNotes,
  ]);

  useEffect(() => {
    if (user) {
      setContactName((prev) => prev || user.full_name);
      setContactPhone((prev) => prev || user.phone || "");
    }
  }, [user]);

  useEffect(() => {
    if (!cart.branch) return;
    void fetchPublicBrand(cart.branch.brandSlug)
      .then((detail) => {
        const found = detail.branches.find((b) => b.id === cart.branch?.branchId) ?? null;
        setBranchInfo(found);
        if (activeQr) {
          setOrderType("dine_in");
          return;
        }
        if (found) {
          const supported: OrderType[] = [];
          if (found.supports_takeaway) supported.push("takeaway");
          if (found.supports_dine_in) supported.push("dine_in");
          if (found.supports_delivery) supported.push("delivery");
          if (supported.length > 0 && !supported.includes(orderType)) {
            setOrderType(supported[0]);
          }
        }
      })
      .catch(() => setBranchInfo(null));
  }, [cart.branch, orderType, activeQr]);

  useEffect(() => {
    if (activeQr) {
      if (!isAuthenticated && paymentMethod === "pending_online") {
        setPaymentMethod("pay_at_counter");
      } else if (paymentMethod === "cash_on_delivery") {
        setPaymentMethod("pay_at_counter");
      }
      return;
    }
    if (orderType === "delivery" && paymentMethod === "pay_at_counter") {
      setPaymentMethod("cash_on_delivery");
    } else if (orderType !== "delivery" && paymentMethod === "cash_on_delivery") {
      setPaymentMethod("pay_at_counter");
    }
  }, [orderType, paymentMethod, activeQr, isAuthenticated]);

  const supportedTypes = useMemo<OrderType[]>(() => {
    if (!branchInfo) return ["takeaway", "dine_in", "delivery"];
    const list: OrderType[] = [];
    if (branchInfo.supports_dine_in) list.push("dine_in");
    if (branchInfo.supports_takeaway) list.push("takeaway");
    if (branchInfo.supports_delivery) list.push("delivery");
    return list;
  }, [branchInfo]);

  const runQuote = useCallback(async () => {
    if (!cart.branch || cart.items.length === 0) {
      setQuote(null);
      return;
    }
    setQuoting(true);
    try {
      const data = await quoteBranchCart(cart.branch.branchId, {
        order_type: activeQr ? "dine_in" : orderType,
        items: cart.items.map((i) => ({
          menu_item_id: i.menuItemId,
          quantity: i.quantity,
          selected_option_ids: i.selectedOptionIds,
          item_notes: i.itemNotes || null,
          expected_unit_price: i.unitPrice,
        })),
      });
      setQuote(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to verify cart totals.");
    } finally {
      setQuoting(false);
    }
  }, [cart.branch, cart.items, orderType, activeQr]);

  useEffect(() => {
    void runQuote();
  }, [runQuote]);

  if (!cart.branch || cart.items.length === 0) {
    return (
      <PageTransition>
        <EmptyState
          icon={<ShoppingBag className="h-6 w-6" />}
          title="Your cart is empty"
          description="Discover restaurants and customize your favorite dishes to start an order."
          action={
            <Link
              to="/"
              className="rounded-full bg-blue-900 px-5 py-2.5 text-xs font-semibold text-white hover:bg-blue-950"
            >
              Explore Restaurants
            </Link>
          }
        />
      </PageTransition>
    );
  }

  const priceIssues = (quote?.issues ?? []).filter((i) => i.code === "menu_price_changed");
  const unavailableIssues = (quote?.issues ?? []).filter(
    (i) => i.code !== "menu_price_changed" && i.menu_item_id !== null,
  );
  const branchIssues = (quote?.issues ?? []).filter(
    (i) => i.code !== "menu_price_changed" && i.menu_item_id === null,
  );

  const canPlaceOrder = Boolean(activeQr || isAuthenticated);

  const handlePlaceOrder = async (event: FormEvent) => {
    event.preventDefault();
    if (!cart.branch) return;

    if (!activeQr && !isAuthenticated) {
      navigate("/login?redirect=/checkout");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      if (activeQr && !isAuthenticated) {
        // Account-free Guest QR Order
        const created = await placeGuestQrOrder({
          branch_id: cart.branch.branchId,
          qr_session_token: activeQr.sessionToken,
          payment_method: "pay_at_counter",
          items: cart.items.map((i) => ({
            menu_item_id: i.menuItemId,
            quantity: i.quantity,
            selected_option_ids: i.selectedOptionIds,
            item_notes: i.itemNotes || null,
            expected_unit_price: i.unitPrice,
          })),
          guest_name: guestName.trim() || undefined,
          guest_count: Number(guestCount) || undefined,
          customer_notes: customerNotes.trim() || undefined,
          idempotency_key: idempotencyKeyRef.current,
        });
        window.sessionStorage.removeItem(DRAFT_KEY);
        clearCart();
        idempotencyKeyRef.current = makeIdempotencyKey();
        navigate(
          `/dine/${encodeURIComponent(activeQr.qrToken)}?ordered=${encodeURIComponent(created.order_number)}&orderId=${encodeURIComponent(created.id)}`,
        );
        return;
      }

      const created = await placeCustomerOrder({
        branch_id: cart.branch.branchId,
        order_type: activeQr ? "dine_in" : orderType,
        payment_method: paymentMethod,
        items: cart.items.map((i) => ({
          menu_item_id: i.menuItemId,
          quantity: i.quantity,
          selected_option_ids: i.selectedOptionIds,
          item_notes: i.itemNotes || null,
          expected_unit_price: i.unitPrice,
        })),
        qr_session_token: activeQr ? activeQr.sessionToken : undefined,
        dine_in_info: activeQr
          ? { table_label: activeQr.tableNumber, guest_count: Number(guestCount) || undefined }
          : orderType === "dine_in"
            ? { table_label: tableLabel, guest_count: Number(guestCount) || undefined }
            : undefined,
        pickup_info:
          orderType === "takeaway" && !activeQr
            ? {
                contact_name: contactName,
                contact_phone: contactPhone,
                requested_pickup_time: pickupTime.trim() || undefined,
              }
            : undefined,
        delivery_address:
          orderType === "delivery" && !activeQr
            ? {
                recipient_name: contactName,
                phone: contactPhone,
                address_line: addressLine,
                city,
                state_region: stateRegion.trim() || undefined,
                postal_code: postalCode.trim() || undefined,
                instructions: deliveryInstructions.trim() || undefined,
              }
            : undefined,
        customer_notes: customerNotes.trim() || undefined,
        idempotency_key: idempotencyKeyRef.current,
      });
      window.sessionStorage.removeItem(DRAFT_KEY);
      clearCart();
      idempotencyKeyRef.current = makeIdempotencyKey();
      navigate(`/orders/${created.id}?confirmed=1`);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "menu_price_changed") {
          setError("Menu prices have changed. Review the updated totals and try again.");
          void runQuote();
        } else if (
          err.code === "qr_session_closed" ||
          err.code === "qr_session_expired" ||
          err.code === "qr_code_revoked" ||
          err.code === "qr_session_invalid"
        ) {
          clearQrContext();
          setError(err.message);
        } else {
          setError(err.message);
        }
      } else {
        setError("Failed to place order. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const currency = quote?.currency_code || cart.branch.currencyCode || "USD";
  const paymentChoices: PaymentMethod[] = activeQr
    ? isAuthenticated
      ? ["pay_at_counter", "pending_online"]
      : ["pay_at_counter"]
    : orderType === "delivery"
      ? ["cash_on_delivery", "pending_online"]
      : ["pay_at_counter", "pending_online"];

  return (
    <PageTransition className="space-y-6 pb-12">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to={
              activeQr
                ? `/dine/${encodeURIComponent(activeQr.qrToken)}`
                : `/restaurants/${cart.branch.brandSlug}`
            }
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-blue-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {activeQr ? `Back to Table ${activeQr.tableNumber} menu` : "Back to menu"}
          </Link>
          <h1 className="font-display mt-1.5 text-2xl font-extrabold text-slate-900 sm:text-3xl">
            Checkout
          </h1>
          <p className="text-xs text-slate-500">
            Ordering from <strong className="text-slate-800">{cart.branch.brandName}</strong> —{" "}
            {cart.branch.branchName}
          </p>
        </div>

        {activeQr ? (
          <StatusBadge
            label={`QR Table ${activeQr.tableNumber}${!isAuthenticated ? " · Guest" : ""}`}
            tone="green"
            dot
          />
        ) : null}
      </div>

      {/* Stale Menu Alerts */}
      {priceIssues.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <p className="font-semibold">Some menu prices updated since you added them.</p>
              <p className="text-amber-800/80">
                {priceIssues.map((i) => i.message).join(" ")}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              const updates = priceIssues
                .filter((i) => i.line_index !== null && i.current_unit_price !== null)
                .map((i) => ({
                  lineIndex: i.line_index as number,
                  unitPrice: i.current_unit_price as string,
                }));
              syncLinePrices(updates);
              idempotencyKeyRef.current = makeIdempotencyKey();
            }}
            className="rounded-xl bg-amber-600 px-3.5 py-2 font-semibold text-white hover:bg-amber-700"
          >
            Accept updated prices
          </button>
        </div>
      ) : null}

      {unavailableIssues.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900">
          <div>
            <p className="font-semibold">Some items in your cart are unavailable:</p>
            <ul className="mt-1 list-disc pl-4 text-rose-700">
              {unavailableIssues.map((i, idx) => (
                <li key={idx}>{i.message}</li>
              ))}
            </ul>
          </div>
          <button
            type="button"
            onClick={() => {
              const ids = unavailableIssues
                .map((i) => i.menu_item_id)
                .filter((id): id is string => Boolean(id));
              removeByMenuItemIds(ids);
            }}
            className="rounded-xl bg-rose-600 px-3.5 py-2 font-semibold text-white hover:bg-rose-700"
          >
            Remove unavailable
          </button>
        </div>
      ) : null}

      {branchIssues.length > 0 ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Unable to place order yet</p>
            <ul className="mt-1 list-disc pl-4 text-amber-800">
              {branchIssues.map((i, idx) => (
                <li key={`${i.code}-${idx}`}>{i.message}</li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}

      {error ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700"
        >
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Cart & Fulfillment Details */}
        <form onSubmit={(e) => void handlePlaceOrder(e)} className="space-y-5 lg:col-span-7">
          {/* Active QR Notice */}
          {activeQr ? (
            <section className="rp-card rounded-2xl border-emerald-200 bg-emerald-50/70 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5">
                  <QrCode className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" />
                  <div>
                    <p className="text-sm font-bold text-emerald-950">
                      Dine-In QR Order · Table {activeQr.tableNumber}
                    </p>
                    <p className="text-xs text-emerald-800">
                      {isAuthenticated
                        ? `Linked to your account (${user?.full_name}).`
                        : "Guest table ordering — no account, email, or phone number required."}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => clearQrContext()}
                  className="text-[11px] font-semibold text-emerald-800 underline hover:text-emerald-950"
                >
                  Exit QR
                </button>
              </div>
              {!isAuthenticated ? (
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-emerald-900">
                      Your name <span className="font-normal text-emerald-700">(optional)</span>
                    </label>
                    <input
                      type="text"
                      value={guestName}
                      onChange={(e) => setGuestName(e.target.value)}
                      placeholder="e.g., Alex"
                      maxLength={120}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-emerald-900">
                      Guests <span className="font-normal text-emerald-700">(optional)</span>
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={guestCount}
                      onChange={(e) => setGuestCount(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              ) : null}
            </section>
          ) : (
            <section className="rp-card space-y-4 rounded-2xl p-5">
              <h2 className="font-display text-base font-bold text-slate-900">Order Type</h2>
              <div className="grid grid-cols-3 gap-2">
                {supportedTypes.map((ot) => (
                  <button
                    key={ot}
                    type="button"
                    onClick={() => setOrderType(ot)}
                    className={`rounded-xl border px-3 py-2.5 text-xs font-semibold transition ${
                      orderType === ot
                        ? "border-blue-900 bg-blue-50 text-blue-800"
                        : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-200"
                    }`}
                  >
                    {ORDER_TYPE_LABELS[ot]}
                  </button>
                ))}
              </div>

              {orderType === "dine_in" ? (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Table label *
                    </label>
                    <input
                      required
                      value={tableLabel}
                      onChange={(e) => setTableLabel(e.target.value)}
                      placeholder="e.g., T4"
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Guest count
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={guestCount}
                      onChange={(e) => setGuestCount(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              ) : null}

              {orderType === "takeaway" ? (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Pickup name *
                    </label>
                    <input
                      required
                      value={contactName}
                      onChange={(e) => setContactName(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Phone number *
                    </label>
                    <input
                      required
                      value={contactPhone}
                      onChange={(e) => setContactPhone(e.target.value)}
                      placeholder="+1 555-0100"
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Preferred pickup time <span className="font-normal text-slate-400">(optional)</span>
                    </label>
                    <input
                      value={pickupTime}
                      onChange={(e) => setPickupTime(e.target.value)}
                      placeholder="ASAP or 6:30 PM"
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              ) : null}

              {orderType === "delivery" ? (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Recipient name *
                    </label>
                    <input
                      required
                      value={contactName}
                      onChange={(e) => setContactName(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Phone number *
                    </label>
                    <input
                      required
                      value={contactPhone}
                      onChange={(e) => setContactPhone(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Street address *
                    </label>
                    <input
                      required
                      value={addressLine}
                      onChange={(e) => setAddressLine(e.target.value)}
                      placeholder="123 Oak Street, Apt 4B"
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">City *</label>
                    <input
                      required
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      State / Postal
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        value={stateRegion}
                        onChange={(e) => setStateRegion(e.target.value)}
                        placeholder="State"
                        className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                      />
                      <input
                        value={postalCode}
                        onChange={(e) => setPostalCode(e.target.value)}
                        placeholder="ZIP"
                        className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                      />
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Delivery instructions
                    </label>
                    <input
                      value={deliveryInstructions}
                      onChange={(e) => setDeliveryInstructions(e.target.value)}
                      placeholder="Gate code, drop at door..."
                      className="rp-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              ) : null}
            </section>
          )}

          {/* Payment Method & Notes */}
          <section className="rp-card space-y-4 rounded-2xl p-5">
            <h2 className="font-display flex items-center gap-2 text-base font-bold text-slate-900">
              <CreditCard className="h-4 w-4 text-blue-800" />
              Payment &amp; Notes
            </h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {paymentChoices.map((pm) => (
                <button
                  key={pm}
                  type="button"
                  onClick={() => setPaymentMethod(pm)}
                  className={`rounded-xl border px-3.5 py-2.5 text-left text-xs font-semibold transition ${
                    paymentMethod === pm
                      ? "border-blue-900 bg-blue-50 text-blue-800"
                      : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-200"
                  }`}
                >
                  {PAYMENT_METHOD_LABELS[pm]}
                </button>
              ))}
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Order notes <span className="font-normal text-slate-400">(optional)</span>
              </label>
              <textarea
                rows={2}
                value={customerNotes}
                onChange={(e) => setCustomerNotes(e.target.value)}
                placeholder="Allergies, cutlery, or kitchen requests..."
                className="rp-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
          </section>

          {/* Guest Normal Checkout Auth Gate */}
          {!canPlaceOrder ? (
            <div className="rp-card flex flex-col gap-3 rounded-2xl border-blue-200 bg-[#EFF6FF] p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-100 text-blue-800">
                  <Lock className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">Sign in to confirm your order</p>
                  <p className="text-xs text-slate-600">
                    Your cart and order details stay saved when you sign in or register.
                  </p>
                </div>
              </div>
              <div className="flex shrink-0 gap-2">
                <Link
                  to="/login?redirect=/checkout"
                  className="rounded-full bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950"
                >
                  Sign in
                </Link>
                <Link
                  to="/register?redirect=/checkout"
                  className="rounded-full border border-[#CBD5E1] bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:border-blue-300"
                >
                  Register
                </Link>
              </div>
            </div>
          ) : (
            <button
              type="submit"
              disabled={submitting || quoting || (quote !== null && !quote.is_valid)}
              className="w-full rounded-full bg-blue-900 py-3.5 text-sm font-semibold text-white shadow-md shadow-blue-900/20 transition hover:bg-blue-950 active:scale-[0.99] disabled:bg-slate-300 disabled:text-slate-500"
            >
              {submitting
                ? "Placing Order..."
                : activeQr && !isAuthenticated
                  ? `Place Table ${activeQr.tableNumber} Order · ${currency} ${quote?.total_amount ?? "..."}`
                  : `Confirm Order · ${currency} ${quote?.total_amount ?? "..."}`}
            </button>
          )}
        </form>

        {/* Right: Order Summary */}
        <aside className="lg:col-span-5">
          <div className="rp-card sticky top-24 space-y-4 rounded-2xl p-5">
            <h2 className="font-display text-base font-bold text-slate-900">Your Order</h2>
            <ul className="divide-y divide-slate-100">
              {cart.items.map((item) => (
                <li key={item.lineKey} className="space-y-2 py-3 first:pt-0">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-slate-900">{item.itemName}</p>
                      {item.selectedOptionLabels.length > 0 ? (
                        <p className="text-[11px] text-slate-500">
                          {item.selectedOptionLabels.join(" · ")}
                        </p>
                      ) : null}
                      {item.itemNotes ? (
                        <p className="text-[11px] italic text-slate-500">“{item.itemNotes}”</p>
                      ) : null}
                    </div>
                    <span className="shrink-0 font-mono text-sm font-bold text-slate-900">
                      {currency} {(Number(item.unitPrice) * item.quantity).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <div className="inline-flex items-center rounded-full border border-[#E2E8F0] bg-[#F8FAFC] p-0.5">
                      <button
                        type="button"
                        onClick={() => updateQuantity(item.lineKey, item.quantity - 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full text-slate-700 hover:bg-white"
                        aria-label={`Decrease quantity for ${item.itemName}`}
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="w-7 text-center font-mono text-xs font-bold text-slate-900">
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        onClick={() => updateQuantity(item.lineKey, item.quantity + 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full text-slate-700 hover:bg-white"
                        aria-label={`Increase quantity for ${item.itemName}`}
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeItem(item.lineKey)}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-600 hover:underline"
                    >
                      <Trash2 className="h-3 w-3" />
                      Remove
                    </button>
                  </div>
                </li>
              ))}
            </ul>

            <div className="space-y-1.5 border-t border-slate-100 pt-3 text-xs text-slate-600">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span className="font-mono font-medium text-slate-900">
                  {currency} {quote?.subtotal ?? "—"}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Tax {quote ? `(${quote.tax_rate_percent}%)` : ""}</span>
                <span className="font-mono font-medium text-slate-900">
                  {currency} {quote?.tax_amount ?? "—"}
                </span>
              </div>
              {quote && Number(quote.delivery_fee) > 0 ? (
                <div className="flex justify-between">
                  <span>Delivery fee</span>
                  <span className="font-mono font-medium text-slate-900">
                    {currency} {quote.delivery_fee}
                  </span>
                </div>
              ) : null}
              <div className="flex justify-between border-t border-slate-200 pt-2.5 text-sm font-bold text-slate-900">
                <span>Total</span>
                <span className="font-mono text-blue-800">
                  {currency} {quote?.total_amount ?? "—"}
                </span>
              </div>
            </div>
            {quoting ? (
              <p className="text-[11px] text-slate-400">Verifying live prices &amp; availability...</p>
            ) : null}
          </div>
        </aside>
      </div>
    </PageTransition>
  );
}
