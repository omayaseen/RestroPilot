import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  CalendarDays,
  Clock,
  MapPin,
  Phone,
  Plus,
  ShoppingBag,
  Sparkles,
  UtensilsCrossed,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { FoodImage } from "@/components/ui/FoodImage";
import { RollingNumber } from "@/components/ui/MotionPrimitives";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  fetchPublicBranchMenu,
  fetchPublicBrand,
} from "@/features/marketplace/api/marketplaceApi";
import { ItemCustomizationModal } from "@/features/marketplace/components/ItemCustomizationModal";
import { useCart, type CartBranchMeta } from "@/features/marketplace/context/CartContext";
import type {
  PublicBranchSummary,
  PublicBrandDetail,
} from "@/features/marketplace/types/marketplace";
import type {
  BranchEffectiveMenuResponse,
  EffectiveMenuItem,
} from "@/features/menus/types/menu";
import { ApiError } from "@/lib/apiClient";
import { SPRING_BOUNCY, SPRING_CONTROLS } from "@/lib/motion";
import { Link } from "@/lib/router";

const DAY_ORDER = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

const FALLBACK_COVERS: Record<string, string> = {
  "ember-and-oak": "/images/cedar-salmon.jpg",
  "nori-and-ramen": "/images/nori-ramen-cover.jpg",
};

export function RestaurantDetailPage({ slug }: { slug: string }) {
  const { cart, itemCount, estimatedSubtotal, addItem } = useCart();

  const [brand, setBrand] = useState<PublicBrandDetail | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState("");
  const [menu, setMenu] = useState<BranchEffectiveMenuResponse | null>(null);
  const [loadingBrand, setLoadingBrand] = useState(true);
  const [loadingMenu, setLoadingMenu] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeCategoryId, setActiveCategoryId] = useState<string>("all");
  const [showHours, setShowHours] = useState(false);

  const [customizingItem, setCustomizingItem] = useState<EffectiveMenuItem | null>(null);
  const [pendingConflict, setPendingConflict] = useState<{
    branch: CartBranchMeta;
    item: Parameters<typeof addItem>[1];
  } | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    setLoadingBrand(true);
    setError(null);
    void fetchPublicBrand(slug)
      .then((detail) => {
        setBrand(detail);
        const preferred =
          detail.branches.find((b) => b.id === cart.branch?.branchId) ??
          detail.branches.find((b) => b.is_ordering_enabled) ??
          detail.branches[0];
        setSelectedBranchId(preferred?.id ?? "");
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Restaurant not found.");
      })
      .finally(() => setLoadingBrand(false));
  }, [slug, cart.branch?.branchId]);

  const loadMenu = useCallback(async (branchId: string) => {
    if (!branchId) {
      setMenu(null);
      return;
    }
    setLoadingMenu(true);
    try {
      const data = await fetchPublicBranchMenu(branchId);
      setMenu(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load menu.");
    } finally {
      setLoadingMenu(false);
    }
  }, []);

  useEffect(() => {
    void loadMenu(selectedBranchId);
  }, [selectedBranchId, loadMenu]);

  const selectedBranch: PublicBranchSummary | null = useMemo(
    () => brand?.branches.find((b) => b.id === selectedBranchId) ?? null,
    [brand, selectedBranchId],
  );

  const cartBranchMeta: CartBranchMeta | null = useMemo(() => {
    if (!brand || !selectedBranch) return null;
    return {
      branchId: selectedBranch.id,
      branchName: selectedBranch.name,
      brandName: brand.name,
      brandSlug: brand.slug,
      currencyCode: selectedBranch.currency_code || "USD",
    };
  }, [brand, selectedBranch]);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2800);
  };

  const handleAddItem = (item: Parameters<typeof addItem>[1]) => {
    if (!cartBranchMeta) return;
    const result = addItem(cartBranchMeta, item);
    if (result === "branch_conflict") {
      setPendingConflict({ branch: cartBranchMeta, item });
      setCustomizingItem(null);
      return;
    }
    setCustomizingItem(null);
    showToast(`Added ${item.quantity} × ${item.itemName} to cart`);
  };

  if (loadingBrand) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-60 w-full rounded-[28px]" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
        </div>
      </div>
    );
  }

  if (error || !brand) {
    return (
      <EmptyState
        icon={<UtensilsCrossed className="h-6 w-6" />}
        title="Restaurant unavailable"
        description={error || "We couldn't find this restaurant right now."}
        action={
          <Link
            to="/"
            className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
          >
            Back to Marketplace
          </Link>
        }
      />
    );
  }

  const cover = brand.logo_url || FALLBACK_COVERS[brand.slug] || null;
  const categories = menu?.categories ?? [];
  const displayedCategories =
    activeCategoryId === "all"
      ? categories
      : categories.filter((c) => c.id === activeCategoryId);

  return (
    <PageTransition className="space-y-6 pb-20">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 transition hover:text-blue-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to restaurants
      </Link>

      {/* Full-Bleed Warm Cover Banner */}
      <section className="rp-card overflow-hidden rounded-[28px]">
        <div className="relative h-56 sm:h-64">
          <FoodImage
            src={cover}
            alt={brand.name}
            fallbackText={brand.name}
            className="h-full w-full"
            eager
          />
          <div className="absolute inset-0 bg-gradient-to-t from-slate-950/75 via-slate-950/25 to-transparent" />
          <div className="absolute right-5 bottom-5 left-5 flex flex-wrap items-end justify-between gap-4 sm:right-7 sm:bottom-6 sm:left-7">
            <div>
              <div className="flex flex-wrap gap-1.5">
                {brand.cuisine_types.map((c) => (
                  <span
                    key={c}
                    className="rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-semibold text-slate-800 backdrop-blur-xs"
                  >
                    {c}
                  </span>
                ))}
              </div>
              <h1 className="font-display mt-2 text-2xl font-extrabold text-white sm:text-4xl">
                {brand.name}
              </h1>
              {brand.description ? (
                <p className="mt-1 max-w-2xl text-xs text-white/90 sm:text-sm">
                  {brand.description}
                </p>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/restaurants/${brand.slug}/reserve`}
                className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-slate-900 shadow-sm transition hover:bg-blue-50 hover:text-blue-900"
              >
                <CalendarDays className="h-3.5 w-3.5 text-blue-800" />
                Book a Table
              </Link>
              <Link
                to="/checkout"
                className="inline-flex items-center gap-1.5 rounded-full bg-blue-900 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-950"
              >
                <ShoppingBag className="h-3.5 w-3.5" />
                Cart ({itemCount}) · {cart.branch?.currencyCode || selectedBranch?.currency_code || "USD"}{" "}
                {estimatedSubtotal}
              </Link>
            </div>
          </div>
        </div>

        {/* Branch Selector & Info Strip */}
        <div className="flex flex-col gap-4 border-t border-[#E2E8F0] bg-white p-5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Branch
            </span>
            {brand.branches.map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => setSelectedBranchId(b.id)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                  b.id === selectedBranchId
                    ? "border-blue-900 bg-blue-50 text-blue-800"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-700 hover:border-blue-300"
                }`}
              >
                {b.name}
                {!b.is_ordering_enabled ? " (Paused)" : ""}
              </button>
            ))}
          </div>

          {selectedBranch ? (
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
              <StatusBadge
                label={selectedBranch.is_ordering_enabled ? "Ordering Open" : "Paused"}
                tone={selectedBranch.is_ordering_enabled ? "green" : "neutral"}
                dot
              />
              {selectedBranch.address_line ? (
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-slate-400" />
                  {selectedBranch.address_line}
                  {selectedBranch.city ? `, ${selectedBranch.city}` : ""}
                </span>
              ) : null}
              {selectedBranch.contact_phone ? (
                <span className="inline-flex items-center gap-1">
                  <Phone className="h-3.5 w-3.5 text-slate-400" />
                  {selectedBranch.contact_phone}
                </span>
              ) : null}
              <button
                type="button"
                onClick={() => setShowHours((prev) => !prev)}
                className="inline-flex items-center gap-1 font-semibold text-blue-800 hover:underline"
              >
                <Clock className="h-3.5 w-3.5" />
                {showHours ? "Hide hours" : "Hours"}
              </button>
            </div>
          ) : null}
        </div>

        {showHours && selectedBranch ? (
          <div className="grid grid-cols-2 gap-2 border-t border-[#E2E8F0] bg-[#F8FAFC] p-5 text-xs sm:grid-cols-4 lg:grid-cols-7">
            {DAY_ORDER.map((day) => {
              const entry = selectedBranch.operating_hours?.[day];
              return (
                <div
                  key={day}
                  className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-2"
                >
                  <p className="font-semibold capitalize text-slate-900">{day.slice(0, 3)}</p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    {entry && entry.is_open ? `${entry.open_time} – ${entry.close_time}` : "Closed"}
                  </p>
                </div>
              );
            })}
          </div>
        ) : null}
      </section>

      {toast ? (
        <motion.div
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800"
        >
          {toast}
        </motion.div>
      ) : null}

      {/* Sticky Category Tabs */}
      {categories.length > 0 ? (
        <div className="rp-glass sticky top-[61px] z-20 -mx-4 flex items-center gap-2 overflow-x-auto border-y px-4 py-2.5 sm:mx-0 sm:rounded-2xl sm:border sm:px-3 md:top-[63px]">
          <button
            type="button"
            onClick={() => setActiveCategoryId("all")}
            className={`relative shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors ${
              activeCategoryId === "all"
                ? "text-white"
                : "bg-white text-slate-700 hover:bg-blue-50 hover:text-blue-900"
            }`}
          >
            {activeCategoryId === "all" ? (
              <motion.span
                layoutId="rp-menu-cat-pill"
                transition={SPRING_CONTROLS}
                className="absolute inset-0 rounded-full bg-blue-900 shadow-xs"
              />
            ) : null}
            <span className="relative z-10">All dishes</span>
          </button>
          {categories.map((cat) => {
            const active = activeCategoryId === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveCategoryId(cat.id)}
                className={`relative shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? "text-white"
                    : "bg-white text-slate-700 hover:bg-blue-50 hover:text-blue-900"
                }`}
              >
                {active ? (
                  <motion.span
                    layoutId="rp-menu-cat-pill"
                    transition={SPRING_CONTROLS}
                    className="absolute inset-0 rounded-full bg-blue-900 shadow-xs"
                  />
                ) : null}
                <span className="relative z-10">{cat.name}</span>
              </button>
            );
          })}
        </div>
      ) : null}

      {/* Menu Grid */}
      {loadingMenu ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
          <Skeleton className="h-32 w-full rounded-2xl" />
        </div>
      ) : displayedCategories.length === 0 ? (
        <EmptyState
          icon={<UtensilsCrossed className="h-6 w-6" />}
          title="No menu items available"
          description="This branch hasn't published dishes for this category yet."
        />
      ) : (
        <div className="space-y-8">
          {displayedCategories.map((cat) => (
            <section key={cat.id} className="space-y-3.5">
              <div className="flex items-baseline justify-between">
                <h2 className="font-display text-xl font-bold text-slate-900">{cat.name}</h2>
                <span className="text-xs font-medium text-slate-400">
                  {cat.items.length} item{cat.items.length === 1 ? "" : "s"}
                </span>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {cat.items.map((item) => {
                  const unavailable = !item.effective_is_available;
                  return (
                    <article
                      key={item.id}
                      className={`rp-card flex gap-4 rounded-2xl p-3.5 ${
                        unavailable
                          ? "opacity-65"
                          : "rp-card-hover group"
                      }`}
                    >
                      <div className="relative h-24 w-24 shrink-0 overflow-hidden rounded-xl sm:h-28 sm:w-28">
                        <FoodImage
                          src={item.image_urls[0]}
                          alt={item.name}
                          className="h-full w-full"
                        />
                        {unavailable ? (
                          <div className="absolute inset-0 flex items-center justify-center bg-slate-900/55 text-[10px] font-bold uppercase tracking-wider text-white">
                            Sold out
                          </div>
                        ) : null}
                      </div>

                      <div className="flex min-w-0 flex-1 flex-col justify-between">
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h3 className="font-display text-sm font-bold text-slate-900 sm:text-base">
                              {item.name}
                            </h3>
                            <span className="shrink-0 font-mono text-sm font-bold text-blue-800">
                              {selectedBranch?.currency_code || "USD"} {item.effective_price}
                            </span>
                          </div>
                          {item.description ? (
                            <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-500">
                              {item.description}
                            </p>
                          ) : null}
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {item.dietary_labels.map((label) => (
                              <span
                                key={label}
                                className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700"
                              >
                                {label}
                              </span>
                            ))}
                            {item.base_prep_time_minutes ? (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                                <Clock className="h-2.5 w-2.5" />
                                {item.base_prep_time_minutes}m
                              </span>
                            ) : null}
                            {item.option_groups.length > 0 ? (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-800">
                                <Sparkles className="h-2.5 w-2.5" />
                                Customizable
                              </span>
                            ) : null}
                          </div>
                        </div>

                        <div className="mt-2.5 flex justify-end">
                          <motion.button
                            type="button"
                            disabled={unavailable || !selectedBranch?.is_ordering_enabled}
                            whileTap={{ scale: 0.94 }}
                            onClick={() => setCustomizingItem(item)}
                            className="group/btn inline-flex items-center gap-1 rounded-full bg-blue-900 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-blue-950 disabled:bg-slate-200 disabled:text-slate-500"
                          >
                            <Plus className="h-3.5 w-3.5 transition-transform duration-200 group-hover/btn:rotate-90" />
                            {unavailable ? "Unavailable" : "Add"}
                          </motion.button>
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

      {/* Sticky Bottom Mobile/Compact Cart Dock */}
      <AnimatePresence>
        {itemCount > 0 ? (
          <motion.div
            key="mobile-cart-dock"
            initial={{ opacity: 0, y: 28, scale: 0.96, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: 24, scale: 0.96, filter: "blur(3px)" }}
            transition={SPRING_CONTROLS}
            className="rp-no-print fixed right-4 bottom-4 left-4 z-30 mx-auto max-w-lg sm:hidden"
          >
            <Link
              to="/checkout"
              className="rp-btn-tactile flex items-center justify-between rounded-full bg-blue-900/95 px-5 py-3.5 text-sm font-semibold text-white shadow-xl shadow-blue-950/25 backdrop-blur-md"
            >
              <span className="inline-flex items-center gap-2">
                <motion.span
                  key={itemCount}
                  initial={{ scale: 0.72 }}
                  animate={{ scale: 1 }}
                  transition={SPRING_BOUNCY}
                  className="flex h-6 min-w-6 items-center justify-center rounded-full bg-white text-xs font-bold text-blue-900"
                >
                  <RollingNumber value={itemCount} />
                </motion.span>
                View Cart
              </span>
              <span className="inline-flex items-center gap-1 font-mono">
                {cart.branch?.currencyCode || "USD"} <RollingNumber value={estimatedSubtotal} />
              </span>
            </Link>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <AnimatePresence>
        {customizingItem && cartBranchMeta ? (
          <ItemCustomizationModal
            key={customizingItem.id}
            branch={cartBranchMeta}
            item={customizingItem}
            orderingEnabled={Boolean(selectedBranch?.is_ordering_enabled)}
            onClose={() => setCustomizingItem(null)}
            onAdd={handleAddItem}
          />
        ) : null}
      </AnimatePresence>

      <AnimatePresence>
        {pendingConflict ? (
          <motion.div
            key="cart-conflict-dialog"
            role="dialog"
            aria-modal="true"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.16 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4 backdrop-blur-xs"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12, filter: "blur(4px)" }}
              animate={{ opacity: 1, scale: 1, y: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, scale: 0.95, y: 8, filter: "blur(2px)" }}
              transition={SPRING_CONTROLS}
              className="rp-card w-full max-w-sm rounded-3xl p-6"
            >
              <h3 className="font-display text-lg font-bold text-slate-900">Start a new cart?</h3>
              <p className="mt-2 text-sm text-slate-600">
                Your cart currently has items from <strong>{cart.branch?.branchName}</strong>. Switching
                to <strong>{pendingConflict.branch.branchName}</strong> will replace those items.
              </p>
              <div className="mt-5 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setPendingConflict(null)}
                  className="rp-btn-tactile rounded-xl border border-[#E2E8F0] px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Keep current cart
                </button>
                <button
                  type="button"
                  onClick={() => {
                    addItem(pendingConflict.branch, pendingConflict.item, { replaceBranch: true });
                    showToast(`Started new cart for ${pendingConflict.branch.branchName}`);
                    setPendingConflict(null);
                  }}
                  className="rp-btn-tactile rounded-xl bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950"
                >
                  Replace &amp; add
                </button>
              </div>
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </PageTransition>
  );
}
