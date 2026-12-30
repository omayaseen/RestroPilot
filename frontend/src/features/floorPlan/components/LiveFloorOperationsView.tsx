import { useCallback, useEffect, useMemo, useState } from "react";
import type { RestaurantRole } from "@/features/auth/types/auth";
import { fetchLiveFloorPlan, updateLiveTableStatus } from "@/features/floorPlan/api/floorPlanApi";
import { FloorPlanCanvas } from "@/features/floorPlan/components/FloorPlanCanvas";
import { FloorSelectorBar } from "@/features/floorPlan/components/FloorSelectorBar";
import {
  LIVE_STATUS_META,
  type LiveFloorPlanResponse,
  type LiveTableOrderSummary,
  type LiveTableStatus,
  type TableStatusAction,
} from "@/features/floorPlan/types/floorPlan";
import { ORDER_STATUS_LABELS } from "@/features/marketplace/types/marketplace";
import {
  confirmBranchOrderPayment,
  markBranchOrderServed,
  transitionBranchOrder,
} from "@/features/operations/api/operationsApi";
import {
  closeStaffTableSession,
  openStaffTableSession,
} from "@/features/qrOrdering/api/qrApi";
import {
  completeBranchReservation,
  seatBranchReservation,
} from "@/features/reservations/api/reservationApi";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

const STATUS_ACTIONS: Array<{ action: TableStatusAction; label: string }> = [
  { action: "available", label: "Available" },
  { action: "occupied", label: "Occupied" },
  { action: "cleaning", label: "Cleaning" },
  { action: "unavailable", label: "Unavailable" },
];

const ALL_STATUS_KEYS: LiveTableStatus[] = [
  "available",
  "reserved",
  "occupied",
  "awaiting_service",
  "awaiting_payment",
  "cleaning",
  "unavailable",
];

export function LiveFloorOperationsView({
  tenantId,
  branchId,
  roles,
}: {
  tenantId: string;
  branchId: string;
  roles: Set<RestaurantRole>;
}) {
  const [data, setData] = useState<LiveFloorPlanResponse | null>(null);
  const [activeFloorId, setActiveFloorId] = useState<string | null>(null);
  const [selectedTableId, setSelectedTableId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canManageTableStatus =
    roles.has("owner") || roles.has("manager") || roles.has("waiter");
  const canServeOrder = roles.has("owner") || roles.has("manager") || roles.has("waiter");
  const canCollectPayment =
    roles.has("owner") || roles.has("manager") || roles.has("cashier");

  const load = useCallback(async () => {
    try {
      const res = await fetchLiveFloorPlan(tenantId, branchId);
      setData(res);
      setActiveFloorId((prev) =>
        prev && res.layout.floors.some((f) => f.id === prev)
          ? prev
          : (res.layout.floors[0]?.id ?? null),
      );
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load live floor plan.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(`/ws/tenants/${tenantId}/branches/${branchId}/orders`, {
    onEvent: (msg) => {
      if (
        msg.event.startsWith("order.") ||
        msg.event.startsWith("floor_plan.") ||
        msg.event.startsWith("reservation.") ||
        msg.event.startsWith("table.") ||
        msg.event.startsWith("qr_")
      ) {
        void load();
      }
    },
    onReconnect: () => void load(),
  });

  // REST polling fallback when WebSocket is unavailable
  useEffect(() => {
    if (wsState === "connected") return;
    const id = window.setInterval(() => {
      void load();
    }, 10_000);
    return () => window.clearInterval(id);
  }, [wsState, load]);

  const liveTablesById = useMemo(() => {
    const map = new Map<string, LiveFloorPlanResponse["tables"][number]>();
    for (const t of data?.tables ?? []) {
      map.set(t.table_id, t);
    }
    return map;
  }, [data?.tables]);

  const activeFloor = useMemo(
    () =>
      data?.layout.floors.find((f) => f.id === activeFloorId) ?? data?.layout.floors[0] ?? null,
    [data?.layout.floors, activeFloorId],
  );

  const selectedTable = selectedTableId ? (liveTablesById.get(selectedTableId) ?? null) : null;

  const handleSetStatus = async (tableId: string, action: TableStatusAction) => {
    setBusy(true);
    setError(null);
    try {
      await updateLiveTableStatus(tenantId, branchId, tableId, action);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update table status.");
    } finally {
      setBusy(false);
    }
  };

  const handleOrderAction = async (
    order: LiveTableOrderSummary,
    action: "serve" | "pay" | "complete",
  ) => {
    setBusy(true);
    setError(null);
    try {
      if (action === "serve") {
        await markBranchOrderServed(tenantId, branchId, order.id, {
          expected_version: order.version,
        });
      } else if (action === "pay") {
        await confirmBranchOrderPayment(tenantId, branchId, order.id, {
          expected_version: order.version,
        });
      } else {
        await transitionBranchOrder(tenantId, branchId, order.id, {
          target_status: "completed",
          expected_version: order.version,
        });
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Order action failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
        Loading live floor plan...
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Live Floor Operations</h2>
          <p className="text-xs text-slate-500">
            {data?.published_version
              ? `Active published layout v${data.published_version.version_number} · Read-only operational view`
              : "No published floor plan yet. Ask the restaurant owner to publish one in Floor Designer."}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.1).toFixed(2))))}
              className="rounded border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[11px] text-slate-800"
            >
              -
            </button>
            <span className="w-10 text-center text-[11px] text-slate-700">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.1).toFixed(2))))}
              className="rounded border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[11px] text-slate-800"
            >
              +
            </button>
          </div>
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800 hover:bg-slate-200"
          >
            Refresh
          </button>
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
              wsState === "connected"
                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border-amber-200 bg-blue-50 text-blue-800"
            }`}
          >
            {wsState === "connected" ? "Live" : "REST Poll"}
          </span>
        </div>
      </div>

      {/* Status Legend & Counts */}
      <div className="flex flex-wrap gap-2">
        {ALL_STATUS_KEYS.map((key) => {
          const meta = LIVE_STATUS_META[key];
          const count = data?.status_counts[key] ?? 0;
          return (
            <div
              key={key}
              className={`flex items-center gap-2 rounded-full border px-3 py-1 text-xs ${meta.badgeClass}`}
            >
              <span>{meta.label}</span>
              <span className="font-mono font-bold">{count}</span>
            </div>
          );
        })}
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {!activeFloor ? (
        <div className="rounded-2xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-10 text-center text-sm text-slate-500">
          This branch does not have a published floor plan yet.
        </div>
      ) : (
        <>
          <FloorSelectorBar
            floors={data?.layout.floors ?? []}
            activeFloorId={activeFloor.id}
            onSelectFloor={(fid) => {
              setActiveFloorId(fid);
              setSelectedTableId(null);
            }}
          />

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-4">
            <div className="xl:col-span-3">
              <FloorPlanCanvas
                floor={activeFloor}
                sections={(data?.layout.sections ?? []).filter(
                  (s) => s.floor_id === activeFloor.id,
                )}
                tables={(data?.layout.tables ?? []).filter((t) => t.floor_id === activeFloor.id)}
                elements={(data?.layout.elements ?? []).filter(
                  (e) => e.floor_id === activeFloor.id,
                )}
                mode="live"
                zoom={zoom}
                showGrid={false}
                liveTablesById={liveTablesById}
                selectedLiveTableId={selectedTableId}
                onSelectLiveTable={setSelectedTableId}
              />
            </div>

            {/* Table Details & Quick Actions Drawer */}
            <aside className="rounded-2xl border border-[#E2E8F0] bg-white/75 p-4 text-xs">
              {selectedTable ? (
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-base font-bold text-slate-900">
                        Table {selectedTable.table_number}
                      </h3>
                      <p className="text-slate-500">
                        {selectedTable.capacity} seats ·{" "}
                        <span className="capitalize">{selectedTable.shape}</span>
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${LIVE_STATUS_META[selectedTable.live_status].badgeClass}`}
                    >
                      {LIVE_STATUS_META[selectedTable.live_status].label}
                    </span>
                  </div>

                  {canManageTableStatus ? (
                    <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Update Table State
                      </p>
                      <div className="grid grid-cols-2 gap-1.5">
                        {STATUS_ACTIONS.map((item) => (
                          <button
                            key={item.action}
                            type="button"
                            disabled={busy}
                            onClick={() => void handleSetStatus(selectedTable.table_id, item.action)}
                            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2 py-1.5 text-[11px] font-medium text-slate-800 hover:border-blue-700 hover:text-blue-950 disabled:opacity-50"
                          >
                            {item.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Reservations
                    </p>
                    {selectedTable.active_reservation ? (
                      <div className="space-y-1.5 rounded-xl border border-emerald-200 bg-emerald-50 p-2.5">
                        <p className="font-semibold text-emerald-800">
                          Seated: {selectedTable.active_reservation.customer_name} (
                          {selectedTable.active_reservation.party_size})
                        </p>
                        <p className="font-mono text-[10px] text-emerald-700/80">
                          {selectedTable.active_reservation.reference_code}
                        </p>
                        {(roles.has("owner") || roles.has("manager")) ? (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => {
                              setBusy(true);
                              void completeBranchReservation(
                                tenantId,
                                branchId,
                                selectedTable.active_reservation!.id,
                              )
                                .then(() => load())
                                .catch((err) =>
                                  setError(
                                    err instanceof ApiError ? err.message : "Failed to complete.",
                                  ),
                                )
                                .finally(() => setBusy(false));
                            }}
                            className="rounded bg-blue-900 px-2 py-1 text-[10px] font-semibold text-white"
                          >
                            Complete Reservation
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                    {selectedTable.upcoming_reservations.length > 0 ? (
                      selectedTable.upcoming_reservations.map((res) => (
                        <div
                          key={res.id}
                          className="space-y-1 rounded-xl border border-indigo-200 bg-indigo-50 p-2.5"
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold text-indigo-800">
                              {res.customer_name} ({res.party_size})
                            </span>
                            <span className="text-[10px] uppercase text-indigo-700">
                              {res.status}
                            </span>
                          </div>
                          <p className="text-[10px] text-slate-700">
                            {new Date(res.starts_at).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                            })}{" "}
                            · {res.reference_code}
                          </p>
                          {canManageTableStatus ? (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setBusy(true);
                                void seatBranchReservation(tenantId, branchId, res.id)
                                  .then(() => load())
                                  .catch((err) =>
                                    setError(
                                      err instanceof ApiError ? err.message : "Failed to seat.",
                                    ),
                                  )
                                  .finally(() => setBusy(false));
                              }}
                              className="rounded bg-emerald-500 px-2 py-0.5 text-[10px] font-semibold text-white"
                            >
                              Seat Guests
                            </button>
                          ) : null}
                        </div>
                      ))
                    ) : !selectedTable.active_reservation ? (
                      <p className="text-slate-500">No upcoming reservations.</p>
                    ) : null}
                  </div>

                  <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      QR Table Session
                    </p>
                    {selectedTable.active_session ? (
                      <div className="space-y-1.5 rounded-xl border border-emerald-200 bg-[#F8FAFC] p-2.5">
                        <p className="text-emerald-700">
                          Open · {selectedTable.active_session.order_count} QR order(s)
                        </p>
                        {(canManageTableStatus || roles.has("cashier")) ? (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => {
                              setBusy(true);
                              void closeStaffTableSession(
                                tenantId,
                                branchId,
                                selectedTable.active_session!.id,
                              )
                                .then(() => load())
                                .catch((err) =>
                                  setError(
                                    err instanceof ApiError
                                      ? err.message
                                      : "Failed to close session.",
                                  ),
                                )
                                .finally(() => setBusy(false));
                            }}
                            className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[10px] font-medium text-rose-700"
                          >
                            Close Session
                          </button>
                        ) : null}
                      </div>
                    ) : canManageTableStatus ? (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setBusy(true);
                          void openStaffTableSession(tenantId, branchId, selectedTable.table_id)
                            .then(() => load())
                            .catch((err) =>
                              setError(
                                err instanceof ApiError
                                  ? err.message
                                  : "Failed to open session.",
                              ),
                            )
                            .finally(() => setBusy(false));
                        }}
                        className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] text-emerald-800"
                      >
                        Open QR Session
                      </button>
                    ) : (
                      <p className="text-slate-500">No active session.</p>
                    )}
                  </div>

                  <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Active Dine-in Orders ({selectedTable.active_orders.length})
                    </p>
                    {selectedTable.active_orders.length === 0 ? (
                      <p className="text-slate-500">No active orders linked to this table.</p>
                    ) : (
                      selectedTable.active_orders.map((order) => (
                        <div
                          key={order.id}
                          className="space-y-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-bold text-slate-900">
                              {order.order_number}
                            </span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-800">
                              {ORDER_STATUS_LABELS[order.status]}
                            </span>
                          </div>
                          <div className="flex justify-between text-slate-500">
                            <span>{order.item_count} item(s)</span>
                            <span className="font-semibold text-slate-900">
                              {order.currency_code} {Number(order.total_amount).toFixed(2)}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500">
                            Payment:{" "}
                            <span className="capitalize text-slate-800">
                              {order.payment_status.replaceAll("_", " ")}
                            </span>
                          </div>
                          {order.customer_notes ? (
                            <p className="rounded bg-white p-1.5 text-[11px] text-blue-900">
                              Note: {order.customer_notes}
                            </p>
                          ) : null}

                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {canServeOrder &&
                            order.status === "ready" &&
                            !order.served_at ? (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleOrderAction(order, "serve")}
                                className="rounded bg-blue-900 px-2 py-1 text-[10px] font-semibold text-white hover:bg-blue-950 disabled:opacity-50"
                              >
                                Mark Served
                              </button>
                            ) : null}
                            {canCollectPayment && order.payment_status !== "paid" ? (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleOrderAction(order, "pay")}
                                className="rounded bg-emerald-500 px-2 py-1 text-[10px] font-semibold text-white hover:bg-emerald-400 disabled:opacity-50"
                              >
                                Confirm Paid
                              </button>
                            ) : null}
                            {canCollectPayment && order.status === "ready" ? (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleOrderAction(order, "complete")}
                                className="rounded border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[10px] font-medium text-slate-800 hover:bg-slate-200 disabled:opacity-50"
                              >
                                Complete Order
                              </button>
                            ) : null}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ) : (
                <div className="space-y-2 text-slate-500">
                  <h3 className="text-sm font-semibold text-slate-900">Table Inspector</h3>
                  <p>Select any table on the live map to view active dine-in orders and status.</p>
                </div>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
