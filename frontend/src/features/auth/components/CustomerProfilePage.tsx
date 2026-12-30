import { CalendarDays, Mail, Phone, ShieldCheck, ShoppingBag, User } from "lucide-react";
import { useEffect, useState } from "react";
import { PageTransition } from "@/components/ui/PageTransition";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useAuth } from "@/features/auth/context/AuthContext";
import { ROLE_LABELS } from "@/features/auth/types/auth";
import { fetchMyOrders } from "@/features/marketplace/api/marketplaceApi";
import { fetchMyReservations } from "@/features/reservations/api/reservationApi";
import { Link } from "@/lib/router";

export function CustomerProfilePage() {
  const { user, logout } = useAuth();
  const [orderCount, setOrderCount] = useState<number | null>(null);
  const [reservationCount, setReservationCount] = useState<number | null>(null);

  useEffect(() => {
    void fetchMyOrders()
      .then((list) => setOrderCount(list.length))
      .catch(() => setOrderCount(0));
    void fetchMyReservations()
      .then((list) => setReservationCount(list.length))
      .catch(() => setReservationCount(0));
  }, []);

  if (!user) return null;

  return (
    <PageTransition className="mx-auto max-w-3xl space-y-6 pb-10">
      <section className="rp-card rounded-3xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-900 to-blue-700 font-display text-2xl font-extrabold text-white shadow-md shadow-blue-900/15">
              {user.full_name.slice(0, 1).toUpperCase()}
            </div>
            <div>
              <h1 className="font-display text-2xl font-extrabold text-slate-900">
                {user.full_name}
              </h1>
              <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1">
                  <Mail className="h-3.5 w-3.5" />
                  {user.email}
                </span>
                {user.phone ? (
                  <span className="inline-flex items-center gap-1">
                    <Phone className="h-3.5 w-3.5" />
                    {user.phone}
                  </span>
                ) : null}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {user.is_platform_admin ? (
                  <StatusBadge label="Platform Admin" tone="indigo" />
                ) : null}
                {user.memberships.length > 0 ? (
                  user.memberships.map((m) => (
                    <StatusBadge
                      key={m.membership_id}
                      label={`${ROLE_LABELS[m.role]} · ${m.tenant_name}`}
                      tone="orange"
                    />
                  ))
                ) : (
                  <StatusBadge label="Global Customer" tone="green" />
                )}
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void logout()}
            className="rounded-full border border-rose-200 bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
          >
            Sign out
          </button>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Link
          to="/orders"
          className="rp-card rp-card-hover flex items-center gap-4 rounded-2xl p-5"
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-blue-800">
            <ShoppingBag className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Total Orders</p>
            <p className="font-display text-2xl font-bold text-slate-900">
              {orderCount ?? "—"}
            </p>
          </div>
        </Link>

        <Link
          to="/reservations"
          className="rp-card rp-card-hover flex items-center gap-4 rounded-2xl p-5"
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700">
            <CalendarDays className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Reservations</p>
            <p className="font-display text-2xl font-bold text-slate-900">
              {reservationCount ?? "—"}
            </p>
          </div>
        </Link>
      </div>

      <section className="rp-card rounded-2xl p-5 text-xs text-slate-600">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          <div>
            <p className="font-semibold text-slate-900">Account Security</p>
            <p className="mt-0.5 leading-relaxed">
              Your global RestroPilot account works across all restaurants on the marketplace.
              Password changes and saved delivery addresses are managed automatically per checkout.
            </p>
          </div>
        </div>
        <div className="mt-3 flex items-center gap-2 text-[11px] text-slate-500">
          <User className="h-3.5 w-3.5" />
          Member ID: <code className="font-mono text-slate-700">{user.id}</code>
        </div>
      </section>
    </PageTransition>
  );
}
