import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { RestaurantRole } from "@/features/auth/types/auth";
import {
  adjustBranchInventory,
  fetchBranchInventory,
  fetchInventoryAdjustments,
  upsertBranchInventory,
} from "@/features/inventory/api/inventoryApi";
import type {
  InventoryAdjustmentRecord,
  InventoryItemRecord,
  InventoryListResponse,
} from "@/features/inventory/types/inventory";
import { ApiError } from "@/lib/apiClient";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

const STOCK_BADGE: Record<InventoryItemRecord["stock_status"], string> = {
  untracked: "border-[#CBD5E1] bg-slate-100 text-slate-500",
  in_stock: "border-emerald-200 bg-emerald-50 text-emerald-700",
  low_stock: "border-amber-200 bg-blue-50 text-blue-900",
  out_of_stock: "border-rose-200 bg-rose-50 text-rose-700",
};

export function InventoryManagementPanel({
  tenantId,
  branchId,
  roles,
}: {
  tenantId: string;
  branchId: string;
  roles: Set<RestaurantRole>;
}) {
  const canEdit = roles.has("owner") || roles.has("manager");
  const [data, setData] = useState<InventoryListResponse | null>(null);
  const [adjustments, setAdjustments] = useState<InventoryAdjustmentRecord[]>([]);
  const [editing, setEditing] = useState<InventoryItemRecord | null>(null);
  const [adjusting, setAdjusting] = useState<InventoryItemRecord | null>(null);

  // Configure form state
  const [isTracked, setIsTracked] = useState(true);
  const [qty, setQty] = useState("20");
  const [threshold, setThreshold] = useState("5");
  const [unit, setUnit] = useState("portions");
  const [autoDisable, setAutoDisable] = useState(true);
  const [restoreAvail, setRestoreAvail] = useState(true);

  // Adjust form state
  const [adjReason, setAdjReason] = useState<
    "manual_restock" | "manual_deduction" | "manual_set" | "spoilage"
  >("manual_restock");
  const [adjAmount, setAdjAmount] = useState("5");
  const [adjNote, setAdjNote] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [inv, hist] = await Promise.all([
        fetchBranchInventory(tenantId, branchId),
        fetchInventoryAdjustments(tenantId, branchId),
      ]);
      setData(inv);
      setAdjustments(hist.items);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(`/ws/tenants/${tenantId}/branches/${branchId}/orders`, {
    onEvent: (msg) => {
      if (msg.event.startsWith("inventory.") || msg.event.startsWith("order.")) {
        void load();
      }
    },
    onReconnect: () => void load(),
  });

  const openConfigure = (item: InventoryItemRecord) => {
    setAdjusting(null);
    setEditing(item);
    setIsTracked(item.is_tracked || true);
    setQty(String(item.quantity_on_hand ?? 20));
    setThreshold(String(item.low_stock_threshold ?? 5));
    setUnit(item.unit || "portions");
    setAutoDisable(item.auto_disable_on_zero);
    setRestoreAvail(true);
  };

  const openAdjust = (item: InventoryItemRecord) => {
    setEditing(null);
    setAdjusting(item);
    setAdjReason("manual_restock");
    setAdjAmount("5");
    setAdjNote("");
    setRestoreAvail(true);
  };

  const handleSaveConfig = async (e: FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setError(null);
    setNotice(null);
    try {
      await upsertBranchInventory(tenantId, branchId, editing.menu_item_id, {
        is_tracked: isTracked,
        quantity_on_hand: Math.max(0, Number(qty) || 0),
        low_stock_threshold: Math.max(0, Number(threshold) || 0),
        unit: unit.trim() || "portions",
        auto_disable_on_zero: autoDisable,
        restore_availability: restoreAvail,
      });
      setNotice(`Saved inventory settings for "${editing.item_name}".`);
      setEditing(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save inventory.");
    }
  };

  const handleSaveAdjust = async (e: FormEvent) => {
    e.preventDefault();
    if (!adjusting) return;
    setError(null);
    setNotice(null);
    const val = Math.max(0, Number(adjAmount) || 0);
    try {
      await adjustBranchInventory(tenantId, branchId, adjusting.menu_item_id, {
        reason: adjReason,
        delta: adjReason === "manual_set" ? undefined : val,
        new_quantity: adjReason === "manual_set" ? val : undefined,
        restore_availability: restoreAvail,
        note: adjNote.trim() || undefined,
      });
      setNotice(`Updated stock for "${adjusting.item_name}".`);
      setAdjusting(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to adjust stock.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Branch Inventory Management</h2>
          <p className="text-xs text-slate-500">
            Track menu item stock, low-stock alerts, auto-disable at zero, and immutable audit logs.
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
            wsState === "connected"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-amber-200 bg-blue-50 text-blue-800"
          }`}
        >
          {wsState === "connected" ? "Live" : "REST"}
        </span>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <p className="text-xs text-slate-500">Tracked Items</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{data?.tracked_count ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-amber-200 bg-blue-50 p-4">
          <p className="text-xs text-blue-900">Low Stock Alerts</p>
          <p className="mt-1 text-2xl font-bold text-blue-800">{data?.low_stock_count ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4">
          <p className="text-xs text-rose-700">Out of Stock</p>
          <p className="mt-1 text-2xl font-bold text-rose-700">{data?.out_of_stock_count ?? 0}</p>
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

      {editing ? (
        <form
          onSubmit={(e) => void handleSaveConfig(e)}
          className="space-y-3 rounded-2xl border border-amber-200 bg-white p-4 text-xs"
        >
          <h3 className="text-sm font-semibold text-slate-900">Configure: {editing.item_name}</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <label className="block space-y-1">
              <span className="text-slate-500">Quantity</span>
              <input
                type="number"
                min={0}
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-slate-900"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-slate-500">Low-Stock Threshold</span>
              <input
                type="number"
                min={0}
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-slate-900"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-slate-500">Unit</span>
              <input
                type="text"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-slate-900"
              />
            </label>
            <div className="flex flex-col justify-center gap-1.5 pt-2">
              <label className="flex items-center gap-1.5 text-slate-700">
                <input
                  type="checkbox"
                  checked={isTracked}
                  onChange={(e) => setIsTracked(e.target.checked)}
                  className="accent-amber-500"
                />
                Track stock
              </label>
              <label className="flex items-center gap-1.5 text-slate-700">
                <input
                  type="checkbox"
                  checked={autoDisable}
                  onChange={(e) => setAutoDisable(e.target.checked)}
                  className="accent-amber-500"
                />
                Auto-disable at 0
              </label>
            </div>
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              className="rounded-lg bg-blue-900 px-3.5 py-1.5 font-semibold text-white"
            >
              Save Settings
            </button>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="rounded-lg border border-[#CBD5E1] px-3 py-1.5 text-slate-700"
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {adjusting ? (
        <form
          onSubmit={(e) => void handleSaveAdjust(e)}
          className="space-y-3 rounded-2xl border border-emerald-200 bg-white p-4 text-xs"
        >
          <h3 className="text-sm font-semibold text-slate-900">
            Adjust Stock: {adjusting.item_name} (current: {adjusting.quantity_on_hand}{" "}
            {adjusting.unit})
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <select
              value={adjReason}
              onChange={(e) =>
                setAdjReason(
                  e.target.value as
                    | "manual_restock"
                    | "manual_deduction"
                    | "manual_set"
                    | "spoilage",
                )
              }
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            >
              <option value="manual_restock">Restock (+)</option>
              <option value="manual_deduction">Manual Deduction (-)</option>
              <option value="spoilage">Spoilage (-)</option>
              <option value="manual_set">Set Exact Count</option>
            </select>
            <input
              type="number"
              min={0}
              value={adjAmount}
              onChange={(e) => setAdjAmount(e.target.value)}
              placeholder="Quantity"
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
            <input
              type="text"
              value={adjNote}
              onChange={(e) => setAdjNote(e.target.value)}
              placeholder="Reason / note"
              className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-slate-900"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-slate-700">
              <input
                type="checkbox"
                checked={restoreAvail}
                onChange={(e) => setRestoreAvail(e.target.checked)}
                className="accent-emerald-500"
              />
              Restore item availability if replenished above 0
            </label>
            <button
              type="submit"
              className="rounded-lg bg-emerald-500 px-3.5 py-1.5 font-semibold text-white"
            >
              Apply Adjustment
            </button>
            <button
              type="button"
              onClick={() => setAdjusting(null)}
              className="rounded-lg border border-[#CBD5E1] px-3 py-1.5 text-slate-700"
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {/* Inventory Table */}
      <div className="overflow-x-auto rounded-2xl border border-[#E2E8F0] bg-white">
        {loading ? (
          <p className="p-6 text-xs text-slate-500">Loading inventory...</p>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E2E8F0] text-[11px] uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Item</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Stock</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Menu Avail.</th>
                {canEdit ? <th className="px-4 py-3 text-right">Actions</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100/70">
              {(data?.items ?? []).map((item) => (
                <tr key={item.menu_item_id} className="hover:bg-slate-100/40">
                  <td className="px-4 py-3 font-medium text-slate-900">{item.item_name}</td>
                  <td className="px-4 py-3 text-slate-500">{item.category_name}</td>
                  <td className="px-4 py-3 font-mono text-slate-800">
                    {item.is_tracked
                      ? `${item.quantity_on_hand} ${item.unit} (min ${item.low_stock_threshold})`
                      : "—"}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] capitalize ${STOCK_BADGE[item.stock_status]}`}
                    >
                      {item.stock_status.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={
                        item.effective_is_available ? "text-emerald-700" : "text-rose-700"
                      }
                    >
                      {item.effective_is_available ? "Available" : "Unavailable"}
                    </span>
                  </td>
                  {canEdit ? (
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-1.5">
                        {item.inventory_id ? (
                          <button
                            type="button"
                            onClick={() => openAdjust(item)}
                            className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-[10px] font-medium text-emerald-800"
                          >
                            Adjust
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => openConfigure(item)}
                          className="rounded border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[10px] text-slate-800"
                        >
                          {item.inventory_id ? "Settings" : "Track Stock"}
                        </button>
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Adjustment History */}
      <section className="space-y-2">
        <h3 className="text-sm font-semibold text-slate-900">Recent Adjustment History</h3>
        <div className="space-y-1.5">
          {adjustments.length === 0 ? (
            <p className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-slate-500">
              No stock adjustments recorded yet.
            </p>
          ) : (
            adjustments.map((adj) => (
              <div
                key={adj.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-white px-4 py-2.5 text-xs"
              >
                <div>
                  <span className="font-semibold text-slate-900">{adj.item_name}</span>
                  <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] capitalize text-slate-700">
                    {adj.reason.replace(/_/g, " ")}
                  </span>
                  {adj.note ? <span className="ml-2 text-slate-500">— {adj.note}</span> : null}
                </div>
                <div className="font-mono text-slate-700">
                  <span
                    className={
                      adj.quantity_delta >= 0 ? "text-emerald-700" : "text-rose-700"
                    }
                  >
                    {adj.quantity_delta >= 0 ? `+${adj.quantity_delta}` : adj.quantity_delta}
                  </span>{" "}
                  ({adj.quantity_before} → {adj.quantity_after}) ·{" "}
                  <span className="text-slate-500">
                    {new Date(adj.created_at).toLocaleString()}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
