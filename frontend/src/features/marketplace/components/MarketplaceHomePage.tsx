import { motion } from "framer-motion";
import {
  ArrowRight,
  Clock,
  Flame,
  MapPin,
  Search,
  Sparkles,
  Store,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { FoodImage } from "@/components/ui/FoodImage";
import { TactileToggle } from "@/components/ui/MotionPrimitives";
import { PageTransition } from "@/components/ui/PageTransition";
import { CardGridSkeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { fetchPublicBrands } from "@/features/marketplace/api/marketplaceApi";
import {
  ORDER_TYPE_LABELS,
  type OrderType,
  type PublicBrandSummary,
} from "@/features/marketplace/types/marketplace";
import { ApiError } from "@/lib/apiClient";
import { SPRING_CONTROLS } from "@/lib/motion";
import { Link } from "@/lib/router";

const FALLBACK_COVERS: Record<string, string> = {
  "ember-and-oak": "/images/cedar-salmon.jpg",
  "nori-and-ramen": "/images/nori-ramen-cover.jpg",
};

export function MarketplaceHomePage() {
  const [allBrands, setAllBrands] = useState<PublicBrandSummary[]>([]);
  const [brands, setBrands] = useState<PublicBrandSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [city, setCity] = useState("");
  const [orderType, setOrderType] = useState<OrderType | "">("");
  const [availableOnly, setAvailableOnly] = useState(false);

  const loadBrands = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchPublicBrands({
        q: query,
        cuisine,
        city,
        order_type: orderType,
        available_only: availableOnly,
      });
      setBrands(data);
      if (!query && !cuisine && !city && !orderType && !availableOnly) {
        setAllBrands(data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load restaurants.");
    } finally {
      setLoading(false);
    }
  }, [query, cuisine, city, orderType, availableOnly]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadBrands();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadBrands]);

  const cuisineOptions = useMemo(() => {
    const set = new Set<string>();
    for (const b of allBrands.length > 0 ? allBrands : brands) {
      for (const c of b.cuisine_types) set.add(c);
    }
    return Array.from(set).sort();
  }, [allBrands, brands]);

  const cityOptions = useMemo(() => {
    const set = new Set<string>();
    for (const b of allBrands.length > 0 ? allBrands : brands) {
      for (const c of b.cities) set.add(c);
    }
    return Array.from(set).sort();
  }, [allBrands, brands]);

  const hasFilters = Boolean(query || cuisine || city || orderType || availableOnly);
  const resetFilters = () => {
    setQuery("");
    setCuisine("");
    setCity("");
    setOrderType("");
    setAvailableOnly(false);
  };

  return (
    <PageTransition className="space-y-8 pb-8">
      {/* Editorial Warm Hero */}
      <section className="relative overflow-hidden rounded-[28px] border border-[#E2E8F0] bg-gradient-to-br from-[#EFF6FF] via-[#FFFFFF] to-[#F1F5F9] px-6 py-8 shadow-sm sm:px-10 sm:py-12">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-20 -right-16 h-64 w-64 rounded-full bg-blue-200/40 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 left-12 h-56 w-56 rounded-full bg-sky-200/35 blur-3xl"
        />

        <div className="relative grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-white/90 px-3 py-1 text-[11px] font-semibold text-blue-800 shadow-xs">
              <Sparkles className="h-3 w-3" />
              Curated local kitchens &amp; table-side QR ordering
            </span>
            <h1 className="font-display mt-4 text-3xl font-extrabold tracking-tight text-slate-900 sm:text-5xl sm:leading-[1.1]">
              Freshly prepared dishes,{" "}
              <span className="text-blue-800">delivered or waiting</span> at your table.
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-600 sm:text-base">
              Browse artisan restaurants, customize every dish with variants and add-ons, reserve a
              table, or order straight from your seat with zero sign-in required.
            </p>

            {/* Primary Search Bar */}
            <div className="mt-6 flex flex-col gap-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-2 shadow-md shadow-slate-900/5 sm:flex-row sm:items-center">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search restaurants, burgers, ramen..."
                  aria-label="Search restaurants and cuisines"
                  className="w-full rounded-xl bg-transparent py-2.5 pr-4 pl-10 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
                />
              </div>
              <div className="flex items-center gap-2">
                {cityOptions.length > 0 ? (
                  <div className="relative flex-1 sm:flex-none">
                    <MapPin className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      aria-label="Filter by city"
                      className="w-full appearance-none rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] py-2.5 pr-7 pl-8 text-xs font-medium text-slate-700 focus:border-blue-800 focus:outline-none"
                    >
                      <option value="">All cities</option>
                      {cityOptions.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
                <button
                  type="button"
                  onClick={() => void loadBrands()}
                  className="rp-btn-tactile shrink-0 rounded-xl bg-blue-900 px-5 py-2.5 text-xs font-semibold text-white shadow-sm shadow-blue-900/15 hover:bg-blue-950"
                >
                  Find Food
                </button>
              </div>
            </div>
          </div>

          {/* Hero Visual Collage */}
          <div className="hidden lg:col-span-5 lg:block">
            <div className="grid grid-cols-2 gap-3.5">
              <div className="space-y-3.5">
                <motion.div
                  initial={{ opacity: 0, y: 14, filter: "blur(4px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  whileHover={{ y: -4 }}
                  transition={{ ...SPRING_CONTROLS, delay: 0.08 }}
                  className="overflow-hidden rounded-2xl border-2 border-white shadow-lg"
                >
                  <FoodImage
                    src="/images/wagyu-burger.jpg"
                    alt="Oak-Smoked Wagyu Burger"
                    className="h-44 w-full transition duration-500 hover:scale-105"
                    eager
                  />
                </motion.div>
                <motion.div
                  initial={{ opacity: 0, y: 12, filter: "blur(4px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  whileHover={{ y: -3 }}
                  transition={{ ...SPRING_CONTROLS, delay: 0.16 }}
                  className="flex items-center gap-2.5 rounded-2xl border border-[#E2E8F0] bg-white/95 p-3 shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-100 text-blue-800">
                    <Flame className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-slate-900">Wood-Fired Fresh</p>
                    <p className="truncate text-[11px] text-slate-500">Live kitchen status</p>
                  </div>
                </motion.div>
              </div>
              <div className="space-y-3.5 pt-6">
                <motion.div
                  initial={{ opacity: 0, y: 12, filter: "blur(4px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  whileHover={{ y: -3 }}
                  transition={{ ...SPRING_CONTROLS, delay: 0.12 }}
                  className="flex items-center gap-2.5 rounded-2xl border border-[#E2E8F0] bg-white/95 p-3 shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                    <Clock className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-slate-900">Real-Time Tracking</p>
                    <p className="truncate text-[11px] text-slate-500">Kitchen to table</p>
                  </div>
                </motion.div>
                <motion.div
                  initial={{ opacity: 0, y: 14, filter: "blur(4px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  whileHover={{ y: -4 }}
                  transition={{ ...SPRING_CONTROLS, delay: 0.2 }}
                  className="overflow-hidden rounded-2xl border-2 border-white shadow-lg"
                >
                  <FoodImage
                    src="/images/nori-ramen-cover.jpg"
                    alt="Artisan Ramen Bowls"
                    className="h-44 w-full transition duration-500 hover:scale-105"
                    eager
                  />
                </motion.div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Filter Pills Bar */}
      <section className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <button
            type="button"
            onClick={() => setCuisine("")}
            className={`relative shrink-0 rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
              cuisine === ""
                ? "border-transparent text-white"
                : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300 hover:text-blue-900"
            }`}
          >
            {cuisine === "" ? (
              <motion.span
                layoutId="rp-cuisine-pill"
                transition={SPRING_CONTROLS}
                className="absolute inset-0 rounded-full bg-blue-900 shadow-sm shadow-blue-900/20"
              />
            ) : null}
            <span className="relative z-10">All cuisines</span>
          </button>
          {cuisineOptions.map((c) => {
            const active = cuisine === c;
            return (
              <button
                key={c}
                type="button"
                onClick={() => setCuisine(active ? "" : c)}
                className={`relative shrink-0 rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? "border-transparent text-white"
                    : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300 hover:text-blue-900"
                }`}
              >
                {active ? (
                  <motion.span
                    layoutId="rp-cuisine-pill"
                    transition={SPRING_CONTROLS}
                    className="absolute inset-0 rounded-full bg-blue-900 shadow-sm shadow-blue-900/20"
                  />
                ) : null}
                <span className="relative z-10">{c}</span>
              </button>
            );
          })}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-nowrap">
          <select
            value={orderType}
            onChange={(e) => setOrderType(e.target.value as OrderType | "")}
            aria-label="Filter by order type"
            className="shrink-0 whitespace-nowrap rounded-full border border-[#E2E8F0] bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 shadow-2xs transition hover:border-blue-300 focus:border-blue-800 focus:outline-none"
          >
            <option value="">All order types</option>
            <option value="dine_in">Dine-in</option>
            <option value="takeaway">Takeaway</option>
            <option value="delivery">Delivery</option>
          </select>

          <TactileToggle
            checked={availableOnly}
            onChange={setAvailableOnly}
            label="Open now"
            ariaLabel="Filter open restaurants only"
          />

          {hasFilters ? (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-200"
            >
              <X className="h-3 w-3" />
              Clear
            </button>
          ) : null}
        </div>
      </section>

      {error ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
        >
          {error}
        </div>
      ) : null}

      {/* Section Header */}
      <div className="flex items-end justify-between">
        <div>
          <h2 className="font-display text-xl font-bold text-slate-900 sm:text-2xl">
            {hasFilters ? "Filtered Restaurants" : "Featured Restaurants"}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {loading
              ? "Loading kitchens..."
              : `${brands.length} restaurant${brands.length === 1 ? "" : "s"} ready to serve`}
          </p>
        </div>
      </div>

      {/* Restaurant Cards */}
      {loading ? (
        <CardGridSkeleton count={3} />
      ) : brands.length === 0 ? (
        <EmptyState
          icon={<UtensilsCrossed className="h-6 w-6" />}
          title="No matching restaurants found"
          description="Try clearing your search term, selecting a different cuisine, or turning off the Open now filter."
          action={
            hasFilters ? (
              <button
                type="button"
                onClick={resetFilters}
                className="rounded-xl bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950"
              >
                Reset filters
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {brands.map((brand, idx) => {
            const cover = brand.logo_url || FALLBACK_COVERS[brand.slug] || null;
            return (
              <motion.article
                key={brand.id}
                initial={{ opacity: 0, y: 14, filter: "blur(3px)" }}
                animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                transition={{ ...SPRING_CONTROLS, delay: Math.min(idx * 0.045, 0.28) }}
                className="rp-card rp-card-hover group flex flex-col overflow-hidden rounded-[22px]"
              >
                <Link to={`/restaurants/${brand.slug}`} className="relative block overflow-hidden">
                  <FoodImage
                    src={cover}
                    alt={brand.name}
                    fallbackText={brand.name}
                    className="h-48 w-full transition duration-500 group-hover:scale-105"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-slate-950/55 via-slate-950/10 to-transparent" />
                  <div className="absolute top-3 left-3">
                    <StatusBadge
                      label={brand.ordering_branch_count > 0 ? "Open for Orders" : "Paused"}
                      tone={brand.ordering_branch_count > 0 ? "green" : "neutral"}
                      dot
                      className="shadow-sm backdrop-blur-xs"
                    />
                  </div>
                  <div className="absolute right-3 bottom-3 left-3 flex items-end justify-between">
                    <div>
                      <h3 className="font-display text-lg font-bold text-white drop-shadow-xs">
                        {brand.name}
                      </h3>
                      <p className="inline-flex items-center gap-1 text-[11px] font-medium text-white/90">
                        <MapPin className="h-3 w-3" />
                        {brand.cities.length > 0 ? brand.cities.join(", ") : "Multiple locations"}
                      </p>
                    </div>
                  </div>
                </Link>

                <div className="flex flex-1 flex-col justify-between p-4">
                  <div>
                    {brand.description ? (
                      <p className="line-clamp-2 text-xs leading-relaxed text-slate-600">
                        {brand.description}
                      </p>
                    ) : null}

                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {brand.cuisine_types.slice(0, 3).map((c) => (
                        <span
                          key={c}
                          className="rounded-full bg-[#F1F5F9] px-2.5 py-0.5 text-[11px] font-medium text-slate-700"
                        >
                          {c}
                        </span>
                      ))}
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                      {brand.supported_order_types.map((ot) => (
                        <span
                          key={ot}
                          className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-medium"
                        >
                          {ORDER_TYPE_LABELS[ot]}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                    <span className="text-[11px] font-medium text-slate-500">
                      {brand.active_branch_count} branch
                      {brand.active_branch_count === 1 ? "" : "es"}
                    </span>
                    <div className="flex items-center gap-2">
                      <Link
                        to={`/restaurants/${brand.slug}/reserve`}
                        className="rounded-full border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-blue-300 hover:text-blue-900"
                      >
                        Reserve
                      </Link>
                      <Link
                        to={`/restaurants/${brand.slug}`}
                        className="rp-btn-tactile inline-flex items-center gap-1 rounded-full bg-blue-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
                      >
                        View Menu
                        <ArrowRight className="rp-arrow-hover h-3 w-3" />
                      </Link>
                    </div>
                  </div>
                </div>
              </motion.article>
            );
          })}
        </div>
      )}

      {/* Partner CTA Strip */}
      <section className="flex flex-col items-start justify-between gap-4 rounded-3xl border border-[#E2E8F0] bg-white p-6 shadow-xs sm:flex-row sm:items-center sm:p-8">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-blue-50 text-blue-800">
            <Store className="h-6 w-6" />
          </div>
          <div>
            <h2 className="font-display text-lg font-bold text-slate-900">
              Own a restaurant or multi-branch group?
            </h2>
            <p className="mt-1 max-w-xl text-sm text-slate-500">
              Run your POS, live KDS, floor plans, reservations, QR table ordering, inventory, and
              analytics from one unified workspace.
            </p>
          </div>
        </div>
        <Link
          to="/register-owner"
          className="rp-btn-tactile inline-flex shrink-0 items-center gap-1.5 rounded-full bg-slate-900 px-5 py-2.5 text-xs font-semibold text-white hover:bg-blue-900"
        >
          List Your Restaurant
          <ArrowRight className="rp-arrow-hover h-3.5 w-3.5" />
        </Link>
      </section>
    </PageTransition>
  );
}
