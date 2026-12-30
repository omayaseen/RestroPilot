import { CalendarDays } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useAuth } from "@/features/auth/context/AuthContext";
import {
  cancelMyReservation,
  fetchMyReservations,
} from "@/features/reservations/api/reservationApi";
import {
  RESERVATION_STATUS_META,
  type ReservationRecord,
} from "@/features/reservations/types/reservation";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";

export function CustomerReservationsPage() {
  const { isAuthenticated } = useAuth();
  const [items, setItems] = useState<ReservationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    try {
      setItems(await fetchMyReservations());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reservations.");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCancel = async (id: string) => {
    setBusyId(id);
    setError(null);
    try {
      await cancelMyReservation(id, "Cancelled by guest");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to cancel reservation.");
    } finally {
      setBusyId(null);
    }
  };

  if (!isAuthenticated) {
    return (
      <EmptyState
        icon={<CalendarDays className="h-6 w-6" />}
        title="Sign in to view reservations"
        description="Access upcoming table bookings and manage changes."
        action={
          <Link
            to="/login?redirect=/reservations"
            className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white"
          >
            Sign in
          </Link>
        }
      />
    );
  }

  return (
    <PageTransition className="mx-auto max-w-4xl space-y-6 pb-10">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-slate-900 sm:text-3xl">
            My Reservations
          </h1>
          <p className="text-sm text-slate-500">View and manage your upcoming table bookings.</p>
        </div>
        <Link
          to="/"
          className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
        >
          Book a Table
        </Link>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<CalendarDays className="h-6 w-6" />}
          title="No reservations yet"
          description="Pick your favorite restaurant from the marketplace to reserve a table."
          action={
            <Link
              to="/"
              className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white"
            >
              Browse Restaurants
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {items.map((r) => {
            const meta = RESERVATION_STATUS_META[r.status];
            const canCancel = r.status === "pending" || r.status === "confirmed";
            const tone =
              r.status === "confirmed" || r.status === "seated" || r.status === "completed"
                ? "green"
                : r.status === "pending"
                  ? "amber"
                  : "red";
            return (
              <article key={r.id} className="rp-card space-y-3 rounded-2xl p-5 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-mono text-sm font-bold text-slate-900">
                      {r.reference_code}
                    </p>
                    <p className="mt-0.5 font-medium text-slate-600">
                      {r.brand_name_snapshot} — {r.branch_name_snapshot}
                    </p>
                  </div>
                  <StatusBadge label={meta.label} tone={tone} dot />
                </div>

                <dl className="grid grid-cols-2 gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <div>
                    <dt className="text-slate-500">Date</dt>
                    <dd className="font-semibold text-slate-900">{r.reservation_date}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Time</dt>
                    <dd className="font-semibold text-slate-900">
                      {r.start_time.slice(0, 5)}–{r.end_time.slice(0, 5)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Guests</dt>
                    <dd className="font-semibold text-slate-900">{r.party_size}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Table(s)</dt>
                    <dd className="font-semibold text-slate-900">
                      {r.tables.length > 0
                        ? r.tables.map((t) => t.table_number_snapshot).join(", ")
                        : "TBA"}
                    </dd>
                  </div>
                </dl>

                {r.special_requests ? (
                  <p className="text-slate-600">
                    <span className="font-semibold text-slate-700">Request:</span>{" "}
                    {r.special_requests}
                  </p>
                ) : null}

                {canCancel ? (
                  <button
                    type="button"
                    disabled={busyId === r.id}
                    onClick={() => void handleCancel(r.id)}
                    className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-1.5 text-[11px] font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                  >
                    {busyId === r.id ? "Cancelling..." : "Cancel Reservation"}
                  </button>
                ) : null}
              </article>
            );
          })}
        </div>
      )}
    </PageTransition>
  );
}
