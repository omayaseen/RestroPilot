import { useCallback, useEffect, useState } from "react";
import {
  fetchBranchEffectiveMenu,
  resetBranchItemOverride,
  resetBranchOptionOverride,
  upsertBranchItemOverride,
  upsertBranchOptionOverride,
  validateBranchItemSelection,
} from "@/features/menus/api/menuApi";
import type {
  BranchEffectiveMenuResponse,
  EffectiveMenuItem,
  EffectiveMenuOption,
  ValidateSelectionResponse,
} from "@/features/menus/types/menu";
import { ApiError } from "@/lib/apiClient";

interface BranchMenuPanelProps {
  tenantId: string;
  branchId: string;
  canManageOverrides: boolean;
}

export function BranchMenuPanel({
  tenantId,
  branchId,
  canManageOverrides,
}: BranchMenuPanelProps) {
  const [menu, setMenu] = useState<BranchEffectiveMenuResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [priceDrafts, setPriceDrafts] = useState<Record<string, string>>({});
  const [availDrafts, setAvailDrafts] = useState<Record<string, "inherit" | "true" | "false">>({});
  const [prepDrafts, setPrepDrafts] = useState<Record<string, string>>({});

  const [testingItemId, setTestingItemId] = useState<string | null>(null);
  const [selectedOptions, setSelectedOptions] = useState<string[]>([]);
  const [testQuantity, setTestQuantity] = useState(1);
  const [validationResult, setValidationResult] = useState<ValidateSelectionResponse | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBranchEffectiveMenu(tenantId, branchId);
      setMenu(data);
      const nextPrices: Record<string, string> = {};
      const nextAvails: Record<string, "inherit" | "true" | "false"> = {};
      const nextPreps: Record<string, string> = {};
      for (const cat of data.categories) {
        for (const item of cat.items) {
          nextPrices[item.id] = item.price_override ?? "";
          nextAvails[item.id] =
            item.is_available_override === null
              ? "inherit"
              : item.is_available_override
                ? "true"
                : "false";
          nextPreps[item.id] =
            item.prep_time_override_minutes !== null
              ? String(item.prep_time_override_minutes)
              : "";
        }
      }
      setPriceDrafts(nextPrices);
      setAvailDrafts(nextAvails);
      setPrepDrafts(nextPreps);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load branch menu.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSaveItemOverride = async (item: EffectiveMenuItem) => {
    setError(null);
    setNotice(null);
    const priceVal = (priceDrafts[item.id] ?? "").trim();
    const prepVal = (prepDrafts[item.id] ?? "").trim();
    const availVal = availDrafts[item.id] ?? "inherit";
    try {
      await upsertBranchItemOverride(tenantId, branchId, item.id, {
        price_override: priceVal === "" ? null : priceVal,
        is_available_override: availVal === "inherit" ? null : availVal === "true",
        prep_time_override_minutes: prepVal === "" ? null : Number(prepVal),
      });
      setNotice(`Saved branch override for "${item.name}".`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save item override.");
    }
  };

  const handleResetItemOverride = async (item: EffectiveMenuItem) => {
    setError(null);
    setNotice(null);
    try {
      await resetBranchItemOverride(tenantId, branchId, item.id);
      setNotice(`Reset "${item.name}" to inherit brand defaults.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset item override.");
    }
  };

  const handleOptionAvailability = async (
    opt: EffectiveMenuOption,
    mode: "inherit" | "true" | "false",
  ) => {
    setError(null);
    setNotice(null);
    try {
      if (mode === "inherit" && opt.price_adjustment_override === null) {
        await resetBranchOptionOverride(tenantId, branchId, opt.id);
      } else {
        await upsertBranchOptionOverride(tenantId, branchId, opt.id, {
          is_available_override: mode === "inherit" ? null : mode === "true",
        });
      }
      setNotice(`Updated branch availability for option "${opt.name}".`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update option override.");
    }
  };

  const handleRunPriceCheck = async (itemId: string) => {
    setValidationError(null);
    setValidationResult(null);
    try {
      const result = await validateBranchItemSelection(tenantId, branchId, itemId, {
        quantity: testQuantity,
        selected_option_ids: selectedOptions,
      });
      setValidationResult(result);
    } catch (err) {
      setValidationError(err instanceof ApiError ? err.message : "Selection invalid.");
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
        Loading branch effective menu...
      </div>
    );
  }

  if (!menu) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
        {error || "Unable to load branch menu."}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            {menu.branch_name} — Effective Menu
          </h2>
          <p className="text-xs text-slate-500">
            Inherited from <strong className="text-slate-800">{menu.brand_name}</strong> template.
            Overrides apply only to this branch.
          </p>
        </div>
        <span
          className={`rounded-full border px-3 py-1 text-xs font-medium ${
            menu.is_ordering_enabled
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-amber-200 bg-blue-50 text-blue-800"
          }`}
        >
          {menu.is_ordering_enabled ? "Branch Ordering Enabled" : "Branch Ordering Paused"}
        </span>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      {menu.categories.length === 0 ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
          No brand menu categories have been created yet. Add them in the Brand Menu tab.
        </div>
      ) : (
        <div className="space-y-6">
          {menu.categories.map((cat) => (
            <section
              key={cat.id}
              className="rounded-2xl border border-[#E2E8F0] bg-white p-5"
            >
              <h3 className="text-sm font-semibold text-slate-900">{cat.name}</h3>
              {cat.items.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No items in this category.</p>
              ) : (
                <div className="mt-4 space-y-4">
                  {cat.items.map((item) => {
                    const isTesting = testingItemId === item.id;
                    return (
                      <article
                        key={item.id}
                        className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h4 className="text-sm font-semibold text-slate-900">{item.name}</h4>
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                                  item.has_override
                                    ? "border-amber-200 bg-blue-50 text-blue-800"
                                    : "border-[#CBD5E1] bg-slate-100 text-slate-700"
                                }`}
                              >
                                {item.has_override ? "Overridden" : "Inherited"}
                              </span>
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                                  item.effective_is_available
                                    ? "bg-emerald-50 text-emerald-700"
                                    : "bg-rose-50 text-rose-700"
                                }`}
                              >
                                {item.effective_is_available ? "Available" : "Unavailable"}
                              </span>
                            </div>
                            <p className="mt-1 text-slate-500">
                              Effective Price:{" "}
                              <strong className="text-slate-900">₹{item.effective_price}</strong>{" "}
                              <span className="text-slate-500">(Brand: ₹{item.base_price})</span> ·
                              Prep: {item.effective_prep_time_minutes} min
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              setTestingItemId(isTesting ? null : item.id);
                              setSelectedOptions([]);
                              setTestQuantity(1);
                              setValidationResult(null);
                              setValidationError(null);
                            }}
                            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-800 hover:bg-slate-200"
                          >
                            {isTesting ? "Close Price Test" : "Test Selection & Pricing"}
                          </button>
                        </div>

                        {canManageOverrides ? (
                          <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-[#E2E8F0] pt-3">
                            <div>
                              <label className="block text-[10px] text-slate-500">
                                Price Override
                              </label>
                              <input
                                type="number"
                                min="0"
                                step="0.01"
                                placeholder={item.base_price}
                                value={priceDrafts[item.id] ?? ""}
                                onChange={(e) =>
                                  setPriceDrafts((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.value,
                                  }))
                                }
                                className="mt-0.5 w-28 rounded border border-[#CBD5E1] bg-white px-2 py-1 text-xs text-slate-900"
                              />
                            </div>
                            <div>
                              <label className="block text-[10px] text-slate-500">
                                Availability
                              </label>
                              <select
                                value={availDrafts[item.id] ?? "inherit"}
                                onChange={(e) =>
                                  setAvailDrafts((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.value as "inherit" | "true" | "false",
                                  }))
                                }
                                className="mt-0.5 rounded border border-[#CBD5E1] bg-white px-2 py-1 text-xs text-slate-900"
                              >
                                <option value="inherit">
                                  Inherit ({item.base_is_available ? "On" : "Off"})
                                </option>
                                <option value="true">Available</option>
                                <option value="false">Unavailable</option>
                              </select>
                            </div>
                            <div>
                              <label className="block text-[10px] text-slate-500">
                                Prep Override (m)
                              </label>
                              <input
                                type="number"
                                min="0"
                                max="480"
                                placeholder={String(item.base_prep_time_minutes)}
                                value={prepDrafts[item.id] ?? ""}
                                onChange={(e) =>
                                  setPrepDrafts((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.value,
                                  }))
                                }
                                className="mt-0.5 w-24 rounded border border-[#CBD5E1] bg-white px-2 py-1 text-xs text-slate-900"
                              />
                            </div>
                            <button
                              type="button"
                              onClick={() => void handleSaveItemOverride(item)}
                              className="rounded bg-blue-900 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-950"
                            >
                              Save Override
                            </button>
                            {item.has_override ? (
                              <button
                                type="button"
                                onClick={() => void handleResetItemOverride(item)}
                                className="rounded border border-[#CBD5E1] bg-slate-100 px-2.5 py-1.5 text-[11px] text-slate-700 hover:bg-slate-200"
                              >
                                Reset to Brand
                              </button>
                            ) : null}
                          </div>
                        ) : null}

                        {item.option_groups.length > 0 ? (
                          <div className="mt-3 space-y-2 border-t border-[#E2E8F0] pt-3">
                            {item.option_groups.map((group) => (
                              <div key={group.id}>
                                <p className="text-[11px] font-medium text-slate-700">
                                  {group.name}{" "}
                                  <span className="text-slate-500">
                                    ({group.group_type}, {group.is_required ? "required" : "opt"},
                                    min {group.min_selections}–{group.max_selections})
                                  </span>
                                </p>
                                <div className="mt-1 flex flex-wrap gap-2">
                                  {group.options.map((opt) => {
                                    const mode =
                                      opt.is_available_override === null
                                        ? "inherit"
                                        : opt.is_available_override
                                          ? "true"
                                          : "false";
                                    return (
                                      <div
                                        key={opt.id}
                                        className="flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1"
                                      >
                                        <span
                                          className={
                                            opt.effective_is_available
                                              ? "text-slate-800"
                                              : "text-rose-700 line-through"
                                          }
                                        >
                                          {opt.name} ({Number(opt.effective_price_adjustment) >= 0 ? "+" : ""}₹
                                          {opt.effective_price_adjustment})
                                        </span>
                                        {canManageOverrides ? (
                                          <select
                                            value={mode}
                                            onChange={(e) =>
                                              void handleOptionAvailability(
                                                opt,
                                                e.target.value as "inherit" | "true" | "false",
                                              )
                                            }
                                            className="rounded border border-[#CBD5E1] bg-[#F8FAFC] px-1 py-0.5 text-[10px] text-slate-800"
                                          >
                                            <option value="inherit">Inherit</option>
                                            <option value="true">On</option>
                                            <option value="false">Off</option>
                                          </select>
                                        ) : null}
                                      </div>
                                    );
                                  })}
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : null}

                        {isTesting ? (
                          <div className="mt-4 rounded-xl border border-indigo-200 bg-indigo-50 p-3 space-y-3">
                            <p className="text-[11px] font-semibold text-indigo-800">
                              Backend Selection & Pricing Validator
                            </p>
                            {item.option_groups.map((group) => (
                              <div key={group.id}>
                                <p className="text-[11px] text-indigo-100">{group.name}</p>
                                <div className="mt-1 flex flex-wrap gap-2">
                                  {group.options.map((opt) => (
                                    <label
                                      key={opt.id}
                                      className="flex items-center gap-1.5 text-[11px] text-slate-800"
                                    >
                                      <input
                                        type="checkbox"
                                        checked={selectedOptions.includes(opt.id)}
                                        onChange={(e) =>
                                          setSelectedOptions((prev) =>
                                            e.target.checked
                                              ? [...prev, opt.id]
                                              : prev.filter((id) => id !== opt.id),
                                          )
                                        }
                                      />
                                      {opt.name} (+₹{opt.effective_price_adjustment})
                                    </label>
                                  ))}
                                </div>
                              </div>
                            ))}
                            <div className="flex flex-wrap items-center gap-3">
                              <input
                                type="number"
                                min="1"
                                max="100"
                                value={testQuantity}
                                onChange={(e) => setTestQuantity(Number(e.target.value) || 1)}
                                className="w-20 rounded border border-indigo-400/40 bg-[#F8FAFC] px-2 py-1 text-xs text-slate-900"
                              />
                              <button
                                type="button"
                                onClick={() => void handleRunPriceCheck(item.id)}
                                className="rounded bg-indigo-500 px-3 py-1 text-xs font-semibold text-white hover:bg-indigo-400"
                              >
                                Validate & Compute Price
                              </button>
                            </div>
                            {validationError ? (
                              <p className="text-xs text-rose-700">{validationError}</p>
                            ) : null}
                            {validationResult ? (
                              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-xs text-emerald-800">
                                Base: ₹{validationResult.base_unit_price} + Options: ₹
                                {validationResult.options_total} = Unit: ₹
                                {validationResult.unit_price} × {validationResult.quantity} ={" "}
                                <strong>₹{validationResult.line_total}</strong>
                              </div>
                            ) : null}
                          </div>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
