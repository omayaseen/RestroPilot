import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { RestaurantRole } from "@/features/auth/types/auth";
import { fetchLiveFloorPlan } from "@/features/floorPlan/api/floorPlanApi";
import type { LiveTableStateResponse } from "@/features/floorPlan/types/floorPlan";
import {
  assignReservationTables,
  cancelBranchReservation,
  completeBranchReservation,
  confirmBranchReservation,
  createStaffReservation,
  fetchBranchReservations,
  markBranchReservationNoShow,
  seatBranchReservation,
} from "@/features/reservations/api/reservationApi";
import {
  RESERVATION_STATUS_META,
  type ReservationRecord,
  type ReservationSource,
  type ReservationStatus,
} from "@/features/reservations/types/reservation";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

function todayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export function StaffReservationsPanel({
  tenantId,
  branchId,
  roles,
}: {
  tenantId: string;
  branchId: string;
  roles: Set<RestaurantRole>;
}) {
  const isOwnerOrManager = roles.has("owner") || roles.has("manager");

  const [view, setView] = useState<"day" | "week" | "all">("day");
  const [dateFilter, setDateFilter] = useState(todayIso());
  const [statusFilter, setStatusFilter] = useState<ReservationStatus | "">("");
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<ReservationRecord[]>([]);
  const [tables, setTables] = useState<LiveTableStateResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Manual booking form
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newDate, setNewDate] = useState(todayIso());
  const [newTime, setNewTime] = useState("19:00");
  const [newParty, setNewParty] = useState(2);
  const [newSource, setNewSource] = useState<ReservationSource>("staff");
  const [seatNow, setSeatNow] = useState(false);
  const [newTableIds, setNewTableIds] = useState<string[]>([]);

  // Table reassign state
  const [reassigning, setReassigning] = useState<ReservationRecord | null>(null);
  const [reassignTableIds, setReassignTableIds] = useState<string[]>([]);

  const load = useCallback(async () => {
    try {
      const [resList, liveFloor] = await Promise.all([
        fetchBranchReservations(tenantId, branchId, {
          view,
          date: dateFilter,
          status: statusFilter,
          search,
        }),
        fetchLiveFloorPlan(tenantId, branchId),
      ]);
      setItems(resList);
      setTables(liveFloor.tables);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reservations.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, view, dateFilter, statusFilter, search]);

  useEffect(() => {
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(`/ws/tenants/${tenantId}/branches/${branchId}/orders`, {
    onEvent: (msg) => {
      if (msg.event.startsWith("reservation.") || msg.event.startsWith("table.")) {
        void load();
      }
    },
    onReconnect: () => void load(),
  });

  const runAction = async (id: string, fn: () => Promise<ReservationRecord>, okMsg: string) => {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(okMsg);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Action failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await createStaffReservation(tenantId, branchId, {
        reservation_date: newDate,
        start_time: newTime,
        party_size: newParty,
        customer_name: newName,
        customer_phone: newPhone,
        customer_email: newEmail || undefined,
        source: newSource,
        seat_immediately: seatNow,
        table_ids: newTableIds.length > 0 ? newTableIds : undefined,
      });
      setNotice(`Created reservation ${created.reference_code}.`);
      setShowCreate(false);
      setNewName("");
      setNewPhone("");
      setNewEmail("");
      setNewTableIds([]);
      setSeatNow(false);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create reservation.");
    }
  };

  const handleReassignSave = async () => {
    if (!reassigning || reassignTableIds.length === 0) return;
    await runAction(
      reassigning.id,
      () => assignReservationTables(tenantId, branchId, reassigning.id, reassignTableIds),
      `Updated assigned tables for ${reassigning.reference_code}.`,
    );
    setReassigning(null);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Reservations</h2>
          <p className="text-xs text-slate-500">
            Manage bookings, walk-ins, table assignments, and guest seating.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
              wsState === "connected"
                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border-amber-200 bg-blue-50 text-blue-800"
            }`}
          >
            {wsState === "connected" ? "Live" : "REST"}
          </span>
          {isOwnerOrManager ? (
            <button
              type="button"
              onClick={() => setShowCreate((v) => !v)}
              className="rounded-lg bg-blue-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
            >
              {showCreate ? "Close Form" : "+ New Reservation / Walk-In"}
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}

      {showCreate && isOwnerOrManager ? (
        <form
          onSubmit={(e) => void handleCreate(e)}
          className="space-y-3 rounded-2xl border border-amber-200 bg-white p-4 text-xs"
        >
          <h3 className="text-sm font-semibold text-slate-900">Create Reservation / Walk-In</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              placeholder="Guest Name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="tel"
              required
              placeholder="Phone"
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="email"
              placeholder="Email (optional)"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="date"
              required
              value={newDate}
              onChange={(e) => setNewDate(e.target.value)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="time"
              required
              value={newTime}
              onChange={(e) => setNewTime(e.target.value)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="number"
              min={1}
              max={100}
              required
              value={newParty}
              onChange={(e) => setNewParty(Math.max(1, Number(e.target.value) || 1))}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <select
              value={newSource}
              onChange={(e) => setNewSource(e.target.value as ReservationSource)}
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-slate-900"
            >
              <option value="staff">Phone / Staff</option>
              <option value="walk_in">Walk-In</option>
            </select>
            <label className="flex items-center gap-1.5 text-slate-700">
              <input
                type="checkbox"
                checked={seatNow}
                onChange={(e) => setSeatNow(e.target.checked)}
                className="accent-amber-500"
              />
              Seat immediately
            </label>
          </div>

          {tables.length > 0 ? (
            <div className="space-y-1">
              <p className="text-slate-500">Optional: select specific table(s)</p>
              <div className="flex flex-wrap gap-1.5">
                {tables.map((t) => {
                  const active = newTableIds.includes(t.table_id);
                  return (
                    <button
                      key={t.table_id}
                      type="button"
                      onClick={() =>
                        setNewTableIds((prev) =>
                          active ? prev.filter((id) => id !== t.table_id) : [...prev, t.table_id],
                        )
                      }
                      className={`rounded-lg border px-2 py-1 text-[11px] ${
                        active
                          ? "border-blue-700 bg-blue-100 text-blue-900"
                          : "border-[#CBD5E1] bg-[#F8FAFC] text-slate-700"
                      }`}
                    >
                      {t.table_number} ({t.capacity})
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}

          <button
            type="submit"
            className="rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-white hover:bg-emerald-400"
          >
            Save Reservation
          </button>
        </form>
      ) : null}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white p-3 text-xs">
        {(["day", "week", "all"] as const).map((v) => (
          <button
            key={v}
            type="button"
            onClick={() => setView(v)}
            className={`rounded-lg px-2.5 py-1 capitalize ${
              view === v
                ? "bg-blue-900 font-semibold text-white"
                : "border border-[#CBD5E1] bg-slate-100 text-slate-800"
            }`}
          >
            {v}
          </button>
        ))}
        {view !== "all" ? (
          <input
            type="date"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1 text-slate-900"
          />
        ) : null}
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as ReservationStatus | "")}
          className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1 text-slate-900"
        >
          <option value="">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="confirmed">Confirmed</option>
          <option value="seated">Seated</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
          <option value="no_show">No-Show</option>
        </select>
        <input
          type="text"
          placeholder="Search name, phone, ref..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="min-w-44 flex-1 rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1 text-slate-900"
        />
      </div>

      {/* Table Reassignment Dialog */}
      {reassigning ? (
        <div className="space-y-3 rounded-xl border border-sky-200 bg-white p-4 text-xs">
          <p className="font-semibold text-slate-900">
            Reassign Tables for {reassigning.reference_code} (party of {reassigning.party_size})
          </p>
          <div className="flex flex-wrap gap-1.5">
            {tables.map((t) => {
              const active = reassignTableIds.includes(t.table_id);
              return (
                <button
                  key={t.table_id}
                  type="button"
                  onClick={() =>
                    setReassignTableIds((prev) =>
                      active ? prev.filter((id) => id !== t.table_id) : [...prev, t.table_id],
                    )
                  }
                  className={`rounded-lg border px-2.5 py-1 ${
                    active
                      ? "border-sky-400 bg-sky-100 text-sky-100"
                      : "border-[#CBD5E1] bg-[#F8FAFC] text-slate-700"
                  }`}
                >
                  {t.table_number} ({t.capacity} seats)
                </button>
              );
            })}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void handleReassignSave()}
              className="rounded-lg bg-sky-500 px-3 py-1.5 font-semibold text-slate-900"
            >
              Save Assignment
            </button>
            <button
              type="button"
              onClick={() => setReassigning(null)}
              className="rounded-lg border border-[#CBD5E1] px-3 py-1.5 text-slate-700"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {loading ? (
        <p className="text-xs text-slate-500">Loading reservations...</p>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-slate-500">
          No reservations match the selected filters.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((r) => {
            const meta = RESERVATION_STATUS_META[r.status];
            return (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-slate-900">
                      {r.reference_code}
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${meta.badgeClass}`}>
                      {meta.label}
                    </span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] uppercase text-slate-700">
                      {r.source.replace("_", " ")}
                    </span>
                  </div>
                  <p className="text-slate-800">
                    <strong>{r.customer_name}</strong> · {r.customer_phone} ·{" "}
                    <span className="text-blue-800">{r.party_size} guests</span>
                  </p>
                  <p className="text-slate-500">
                    {r.reservation_date} · {r.start_time.slice(0, 5)}–{r.end_time.slice(0, 5)} ·
                    Table(s):{" "}
                    <span className="text-slate-900">
                      {r.tables.map((t) => t.table_number_snapshot).join(", ") || "Unassigned"}
                    </span>
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {isOwnerOrManager && r.status === "pending" ? (
                    <button
                      type="button"
                      disabled={busyId === r.id}
                      onClick={() =>
                        void runAction(
                          r.id,
                          () => confirmBranchReservation(tenantId, branchId, r.id),
                          `Confirmed ${r.reference_code}.`,
                        )
                      }
                      className="rounded-lg bg-indigo-500 px-2.5 py-1 font-semibold text-white hover:bg-indigo-400 disabled:opacity-50"
                    >
                      Confirm
                    </button>
                  ) : null}

                  {(r.status === "pending" || r.status === "confirmed") ? (
                    <button
                      type="button"
                      disabled={busyId === r.id}
                      onClick={() =>
                        void runAction(
                          r.id,
                          () => seatBranchReservation(tenantId, branchId, r.id),
                          `Seated ${r.customer_name}.`,
                        )
                      }
                      className="rounded-lg bg-emerald-500 px-2.5 py-1 font-semibold text-white hover:bg-emerald-400 disabled:opacity-50"
                    >
                      Seat
                    </button>
                  ) : null}

                  {isOwnerOrManager && r.status === "seated" ? (
                    <button
                      type="button"
                      disabled={busyId === r.id}
                      onClick={() =>
                        void runAction(
                          r.id,
                          () => completeBranchReservation(tenantId, branchId, r.id),
                          `Completed ${r.reference_code}.`,
                        )
                      }
                      className="rounded-lg bg-blue-900 px-2.5 py-1 font-semibold text-white hover:bg-blue-950 disabled:opacity-50"
                    >
                      Complete
                    </button>
                  ) : null}

                  {isOwnerOrManager &&
                  (r.status === "pending" || r.status === "confirmed" || r.status === "seated") ? (
                    <button
                      type="button"
                      disabled={busyId === r.id}
                      onClick={() => {
                        setReassigning(r);
                        setReassignTableIds(r.tables.map((t) => t.table_id));
                      }}
                      className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-slate-800 hover:bg-slate-200"
                    >
                      Tables
                    </button>
                  ) : null}

                  {isOwnerOrManager && (r.status === "pending" || r.status === "confirmed") ? (
                    <>
                      <button
                        type="button"
                        disabled={busyId === r.id}
                        onClick={() =>
                          void runAction(
                            r.id,
                            () => markBranchReservationNoShow(tenantId, branchId, r.id),
                            `Marked ${r.reference_code} as no-show.`,
                          )
                        }
                        className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-blue-900"
                      >
                        No-Show
                      </button>
                      <button
                        type="button"
                        disabled={busyId === r.id}
                        onClick={() =>
                          void runAction(
                            r.id,
                            () => cancelBranchReservation(tenantId, branchId, r.id),
                            `Cancelled ${r.reference_code}.`,
                          )
                        }
                        className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-rose-700"
                      >
                        Cancel
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
