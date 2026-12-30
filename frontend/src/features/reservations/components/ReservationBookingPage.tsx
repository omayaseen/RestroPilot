import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/features/auth/context/AuthContext";
import { fetchPublicBrand } from "@/features/marketplace/api/marketplaceApi";
import type { PublicBrandDetail } from "@/features/marketplace/types/marketplace";
import {
  createCustomerReservation,
  fetchReservationAvailability,
} from "@/features/reservations/api/reservationApi";
import {
  RESERVATION_STATUS_META,
  type AvailabilitySlotResponse,
  type ReservationAvailabilityResponse,
  type ReservationRecord,
  type TableCombinationOption,
} from "@/features/reservations/types/reservation";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";

function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function ReservationBookingPage({ slug }: { slug: string }) {
  const { user, isAuthenticated } = useAuth();
  const [brand, setBrand] = useState<PublicBrandDetail | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState<string>("");
  const [reservationDate, setReservationDate] = useState(todayIso());
  const [partySize, setPartySize] = useState(2);

  const [availability, setAvailability] = useState<ReservationAvailabilityResponse | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<AvailabilitySlotResponse | null>(null);
  const [selectedCombo, setSelectedCombo] = useState<TableCombinationOption | null>(null);

  const [customerName, setCustomerName] = useState(user?.full_name ?? "");
  const [customerEmail, setCustomerEmail] = useState(user?.email ?? "");
  const [customerPhone, setCustomerPhone] = useState(user?.phone ?? "");
  const [specialRequests, setSpecialRequests] = useState("");

  const [confirmed, setConfirmed] = useState<ReservationRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [checkingSlots, setCheckingSlots] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setCustomerName((prev) => prev || user.full_name);
      setCustomerEmail((prev) => prev || user.email);
      setCustomerPhone((prev) => prev || user.phone || "");
    }
  }, [user]);

  useEffect(() => {
    setLoading(true);
    const branchParam = new URLSearchParams(window.location.search).get("branch");
    void fetchPublicBrand(slug)
      .then((detail) => {
        setBrand(detail);
        const dineInBranches = detail.branches.filter((b) => b.supports_dine_in);
        const preferred =
          dineInBranches.find((b) => b.id === branchParam) ??
          dineInBranches[0] ??
          detail.branches[0];
        setSelectedBranchId(preferred?.id ?? "");
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Restaurant not found."))
      .finally(() => setLoading(false));
  }, [slug]);

  const loadAvailability = useCallback(async () => {
    if (!selectedBranchId || !reservationDate || partySize < 1) return;
    setCheckingSlots(true);
    setSelectedSlot(null);
    setSelectedCombo(null);
    setError(null);
    try {
      const res = await fetchReservationAvailability(selectedBranchId, {
        date: reservationDate,
        party_size: partySize,
      });
      setAvailability(res);
    } catch (err) {
      setAvailability(null);
      setError(err instanceof ApiError ? err.message : "Failed to load availability.");
    } finally {
      setCheckingSlots(false);
    }
  }, [selectedBranchId, reservationDate, partySize]);

  useEffect(() => {
    void loadAvailability();
  }, [loadAvailability]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedBranchId || !selectedSlot) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await createCustomerReservation({
        branch_id: selectedBranchId,
        reservation_date: reservationDate,
        start_time: selectedSlot.start_time,
        party_size: partySize,
        duration_minutes: selectedSlot.duration_minutes,
        preferred_table_ids: selectedCombo?.table_ids,
        customer_name: customerName,
        customer_email: customerEmail || undefined,
        customer_phone: customerPhone,
        special_requests: specialRequests.trim() || undefined,
      });
      setConfirmed(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not complete reservation.");
      void loadAvailability();
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
        Loading reservation page...
      </div>
    );
  }

  if (confirmed) {
    const meta = RESERVATION_STATUS_META[confirmed.status];
    return (
      <div className="rp-card mx-auto max-w-xl space-y-5 rounded-3xl p-6">
        <div className="flex items-center justify-between gap-2">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-emerald-700">
              Reservation Submitted
            </p>
            <h1 className="font-display mt-1 text-2xl font-extrabold text-slate-900">
              {confirmed.reference_code}
            </h1>
          </div>
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            {meta.label}
          </span>
        </div>

        <dl className="grid grid-cols-2 gap-3 rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
          <div>
            <dt className="text-slate-500">Restaurant</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {confirmed.brand_name_snapshot} — {confirmed.branch_name_snapshot}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Date &amp; Time</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {confirmed.reservation_date} · {confirmed.start_time.slice(0, 5)}–
              {confirmed.end_time.slice(0, 5)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Party Size</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">{confirmed.party_size} guests</dd>
          </div>
          <div>
            <dt className="text-slate-500">Assigned Table(s)</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {confirmed.tables.length > 0
                ? confirmed.tables.map((t) => t.table_number_snapshot).join(", ")
                : "Assigned on arrival"}
            </dd>
          </div>
        </dl>

        <div className="flex flex-wrap gap-3">
          <Link
            to="/reservations"
            className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
          >
            View My Reservations
          </Link>
          <Link
            to={`/restaurants/${encodeURIComponent(slug)}`}
            className="rounded-full border border-[#E2E8F0] bg-white px-5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Back to Menu
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <Link
            to={`/restaurants/${encodeURIComponent(slug)}`}
            className="text-xs font-semibold text-slate-500 hover:text-blue-900"
          >
            ← Back to {brand?.name ?? "Restaurant"}
          </Link>
          <h1 className="font-display mt-1 text-2xl font-extrabold text-slate-900">
            Reserve a Table{brand ? ` at ${brand.name}` : ""}
          </h1>
        </div>
        <Link
          to="/reservations"
          className="rounded-full border border-[#E2E8F0] bg-white px-4 py-1.5 text-xs font-semibold text-slate-700 hover:border-blue-300"
        >
          My Reservations
        </Link>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      ) : null}

      {/* Branch / Date / Party Controls */}
      <div className="rp-card grid grid-cols-1 gap-3 rounded-2xl p-4 sm:grid-cols-3">
        <label className="block space-y-1 text-xs">
          <span className="font-semibold text-slate-600">Branch</span>
          <select
            value={selectedBranchId}
            onChange={(e) => setSelectedBranchId(e.target.value)}
            className="rp-input w-full rounded-xl px-3 py-2"
          >
            {(brand?.branches ?? []).map((b) => (
              <option key={b.id} value={b.id} disabled={!b.supports_dine_in}>
                {b.name} {!b.supports_dine_in ? "(No Dine-in)" : ""}
              </option>
            ))}
          </select>
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-semibold text-slate-600">Date</span>
          <input
            type="date"
            min={todayIso()}
            value={reservationDate}
            onChange={(e) => setReservationDate(e.target.value)}
            className="rp-input w-full rounded-xl px-3 py-2"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-semibold text-slate-600">Party Size</span>
          <input
            type="number"
            min={1}
            max={availability?.config.max_party_size ?? 20}
            value={partySize}
            onChange={(e) => setPartySize(Math.max(1, Number(e.target.value) || 1))}
            className="rp-input w-full rounded-xl px-3 py-2"
          />
        </label>
      </div>

      {/* Availability Slots */}
      <section className="rp-card space-y-3 rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-base font-bold text-slate-900">Available Time Slots</h2>
          {availability ? (
            <span className="text-xs text-slate-500">
              {availability.duration_minutes} min seating · {availability.timezone}
            </span>
          ) : null}
        </div>

        {checkingSlots ? (
          <p className="text-xs text-slate-500">Checking live table availability...</p>
        ) : availability?.is_closed ? (
          <p className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-slate-600">
            This branch is closed on the selected date. Please choose another date.
          </p>
        ) : !availability || availability.slots.length === 0 ? (
          <p className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-slate-600">
            No time slots remain for this date and party size.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {availability.slots.map((slot) => {
              const isSelected = selectedSlot?.start_time === slot.start_time;
              return (
                <button
                  key={slot.start_time}
                  type="button"
                  disabled={!slot.is_available}
                  onClick={() => {
                    setSelectedSlot(slot);
                    setSelectedCombo(slot.combinations[0] ?? null);
                  }}
                  className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                    !slot.is_available
                      ? "cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400 line-through"
                      : isSelected
                        ? "border-blue-900 bg-blue-900 text-white shadow-xs"
                        : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-300 hover:text-blue-900"
                  }`}
                >
                  {slot.start_time}
                </button>
              );
            })}
          </div>
        )}

        {selectedSlot && selectedSlot.combinations.length > 0 ? (
          <div className="space-y-2 border-t border-slate-100 pt-3">
            <p className="text-xs font-semibold text-slate-700">
              Select Table Option ({selectedSlot.start_time}–{selectedSlot.end_time})
            </p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {selectedSlot.combinations.map((combo, idx) => {
                const key = combo.table_ids.join(",");
                const active = selectedCombo?.table_ids.join(",") === key;
                const sectionNames = Array.from(
                  new Set(combo.tables.map((t) => t.section_name).filter(Boolean)),
                );
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setSelectedCombo(combo)}
                    className={`rounded-xl border p-3 text-left text-xs transition ${
                      active
                        ? "border-blue-700 bg-blue-50 text-blue-950"
                        : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-700 hover:border-blue-300"
                    }`}
                  >
                    <p className="font-bold text-slate-900">
                      Table {combo.table_numbers.join(" + ")}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      Seats {combo.total_capacity}
                      {sectionNames.length > 0 ? ` · ${sectionNames.join(", ")}` : ""}
                    </p>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
      </section>

      {/* Customer Details Form */}
      {selectedSlot ? (
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="rp-card space-y-4 rounded-2xl p-5 text-xs"
        >
          <h2 className="font-display text-base font-bold text-slate-900">Guest Details</h2>

          {!isAuthenticated ? (
            <div className="rounded-xl border border-blue-200 bg-[#EFF6FF] p-3 text-slate-700">
              Please{" "}
              <Link
                to={`/login?redirect=${encodeURIComponent(`/restaurants/${slug}/reserve`)}`}
                className="font-semibold text-blue-800 underline"
              >
                sign in
              </Link>{" "}
              or{" "}
              <Link
                to={`/register?redirect=${encodeURIComponent(`/restaurants/${slug}/reserve`)}`}
                className="font-semibold text-blue-800 underline"
              >
                create an account
              </Link>{" "}
              to confirm your reservation.
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block space-y-1">
              <span className="font-semibold text-slate-600">Full Name *</span>
              <input
                type="text"
                required
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                className="rp-input w-full rounded-xl px-3 py-2"
              />
            </label>
            <label className="block space-y-1">
              <span className="font-semibold text-slate-600">Phone *</span>
              <input
                type="tel"
                required
                value={customerPhone}
                onChange={(e) => setCustomerPhone(e.target.value)}
                className="rp-input w-full rounded-xl px-3 py-2"
              />
            </label>
            <label className="block space-y-1">
              <span className="font-semibold text-slate-600">Email</span>
              <input
                type="email"
                value={customerEmail}
                onChange={(e) => setCustomerEmail(e.target.value)}
                className="rp-input w-full rounded-xl px-3 py-2"
              />
            </label>
          </div>

          <label className="block space-y-1">
            <span className="font-semibold text-slate-600">Special Requests (optional)</span>
            <textarea
              rows={2}
              value={specialRequests}
              onChange={(e) => setSpecialRequests(e.target.value)}
              placeholder="Birthday table, high chair, window preference..."
              className="rp-input w-full rounded-xl px-3 py-2"
            />
          </label>

          <button
            type="submit"
            disabled={!isAuthenticated || submitting}
            className="rounded-full bg-blue-900 px-6 py-2.5 text-sm font-semibold text-white hover:bg-blue-950 disabled:opacity-50"
          >
            {submitting
              ? "Booking..."
              : `Confirm Reservation (${selectedSlot.start_time} · ${partySize} guests)`}
          </button>
        </form>
      ) : null}
    </div>
  );
}
