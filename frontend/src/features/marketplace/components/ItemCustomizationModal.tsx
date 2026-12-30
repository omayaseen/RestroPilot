import { motion } from "framer-motion";
import { X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { FoodImage } from "@/components/ui/FoodImage";
import { RollingNumber, TactileStepper } from "@/components/ui/MotionPrimitives";
import { validatePublicItemSelection } from "@/features/marketplace/api/marketplaceApi";
import type { CartBranchMeta, CartLineItem } from "@/features/marketplace/context/CartContext";
import type { EffectiveMenuItem, EffectiveOptionGroup } from "@/features/menus/types/menu";
import { ApiError } from "@/lib/apiClient";
import { SPRING_BOUNCY, SPRING_CONTROLS } from "@/lib/motion";

export function ItemCustomizationModal({
  branch,
  item,
  orderingEnabled,
  onClose,
  onAdd,
}: {
  branch: CartBranchMeta;
  item: EffectiveMenuItem;
  orderingEnabled: boolean;
  onClose: () => void;
  onAdd: (line: Omit<CartLineItem, "lineKey">) => void;
}) {
  const [selectedByGroup, setSelectedByGroup] = useState<Record<string, string[]>>(() => {
    const init: Record<string, string[]> = {};
    for (const g of item.option_groups) {
      if (g.is_required && g.max_selections === 1) {
        const first = g.options.find((o) => o.effective_is_available);
        if (first) init[g.id] = [first.id];
      }
    }
    return init;
  });
  const [quantity, setQuantity] = useState(1);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);

  const optionIds = useMemo(
    () => Object.values(selectedByGroup).flat(),
    [selectedByGroup],
  );

  const estimatedUnitPrice = useMemo(() => {
    let total = Number(item.effective_price);
    for (const g of item.option_groups) {
      const picked = selectedByGroup[g.id] ?? [];
      for (const opt of g.options) {
        if (picked.includes(opt.id)) {
          total += Number(opt.effective_price_adjustment);
        }
      }
    }
    return Math.max(0, total);
  }, [item, selectedByGroup]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const toggleOption = (group: EffectiveOptionGroup, optionId: string) => {
    setError(null);
    setSelectedByGroup((prev) => {
      const current = prev[group.id] ?? [];
      if (group.max_selections === 1) {
        if (current.includes(optionId)) {
          return group.is_required ? prev : { ...prev, [group.id]: [] };
        }
        return { ...prev, [group.id]: [optionId] };
      }
      if (current.includes(optionId)) {
        return { ...prev, [group.id]: current.filter((id) => id !== optionId) };
      }
      if (current.length >= group.max_selections) {
        return prev;
      }
      return { ...prev, [group.id]: [...current, optionId] };
    });
  };

  const handleConfirm = async () => {
    setError(null);
    for (const group of item.option_groups) {
      const count = (selectedByGroup[group.id] ?? []).length;
      const minRequired = group.is_required ? Math.max(group.min_selections, 1) : group.min_selections;
      if (count < minRequired) {
        setError(`Please select at least ${minRequired} option(s) for "${group.name}".`);
        return;
      }
    }

    setValidating(true);
    try {
      const validated = await validatePublicItemSelection(branch.branchId, item.id, {
        quantity,
        selected_option_ids: optionIds,
      });
      onAdd({
        menuItemId: item.id,
        itemName: validated.item_name,
        unitPrice: validated.unit_price,
        quantity: validated.quantity,
        selectedOptionIds: validated.selected_options.map((o) => o.option_id),
        selectedOptionLabels: validated.selected_options.map((o) => `${o.group_name}: ${o.name}`),
        itemNotes: notes.trim(),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not validate item selection.");
    } finally {
      setValidating(false);
    }
  };

  const modal = (
    <motion.div
      role="dialog"
      aria-modal="true"
      aria-labelledby="customize-modal-title"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.18 }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 backdrop-blur-xs sm:p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <motion.div
        initial={{ opacity: 0, scale: 0.94, y: 16, filter: "blur(4px)" }}
        animate={{ opacity: 1, scale: 1, y: 0, filter: "blur(0px)" }}
        exit={{ opacity: 0, scale: 0.95, y: 10, filter: "blur(3px)" }}
        transition={SPRING_CONTROLS}
        className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-[26px] border border-[#E2E8F0] bg-white shadow-2xl"
      >
        <div className="relative h-44 shrink-0 overflow-hidden bg-[#F1F5F9]">
          <FoodImage
            src={item.image_urls[0]}
            alt={item.name}
            fallbackText={item.name}
            className="h-full w-full"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close customization modal"
            className="absolute top-3 right-3 flex h-9 w-9 items-center justify-center rounded-full bg-white/95 text-slate-700 shadow-md transition hover:bg-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="border-b border-slate-100 px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <h2 id="customize-modal-title" className="font-display text-lg font-bold text-slate-900">
              {item.name}
            </h2>
            <span className="shrink-0 font-mono text-base font-bold text-blue-800">
              {branch.currencyCode} {item.effective_price}
            </span>
          </div>
          {item.description ? (
            <p className="mt-1 text-xs leading-relaxed text-slate-500">{item.description}</p>
          ) : null}
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {item.option_groups.map((group) => {
            const minReq = group.is_required ? Math.max(group.min_selections, 1) : group.min_selections;
            const picked = selectedByGroup[group.id] ?? [];
            return (
              <div key={group.id} className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-slate-900">{group.name}</h3>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                      group.is_required
                        ? "bg-blue-50 text-blue-800"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {group.is_required ? "Required" : "Optional"} ·{" "}
                    {group.max_selections === 1
                      ? "Choose 1"
                      : `${minReq > 0 ? `${minReq}–` : "Up to "}${group.max_selections}`}
                  </span>
                </div>

                <div className="space-y-2">
                  {group.options.map((opt) => {
                    const isSelected = picked.includes(opt.id);
                    const disabled = !opt.effective_is_available;
                    const priceAdj = Number(opt.effective_price_adjustment);
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        disabled={disabled}
                        onClick={() => toggleOption(group, opt.id)}
                        className={`rp-btn-tactile flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs ${
                          isSelected
                            ? "border-blue-700 bg-blue-50/70 text-slate-900 ring-1 ring-blue-900/20"
                            : "border-[#E2E8F0] bg-white text-slate-700 hover:border-blue-200"
                        } disabled:cursor-not-allowed disabled:opacity-45`}
                      >
                        <span className="flex items-center gap-2.5 font-medium">
                          <span
                            className={`flex h-4 w-4 items-center justify-center rounded-full border transition-colors ${
                              isSelected
                                ? "border-blue-900 bg-blue-900"
                                : "border-slate-300 bg-white"
                            }`}
                          >
                            {isSelected ? (
                              <motion.span
                                initial={{ scale: 0 }}
                                animate={{ scale: 1 }}
                                transition={SPRING_BOUNCY}
                                className="h-1.5 w-1.5 rounded-full bg-white"
                              />
                            ) : null}
                          </span>
                          {opt.name}
                          {disabled ? (
                            <span className="text-[10px] text-rose-500">(Unavailable)</span>
                          ) : null}
                        </span>
                        <span className="font-mono text-[11px] font-semibold text-slate-600">
                          {priceAdj > 0
                            ? `+${branch.currencyCode} ${opt.effective_price_adjustment}`
                            : "Included"}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">
              Special instructions <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., no onions, sauce on the side..."
              className="rp-input w-full rounded-xl px-3 py-2 text-xs"
            />
          </div>

          {error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              {error}
            </div>
          ) : null}
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-[#E2E8F0] bg-[#F8FAFC] px-5 py-4">
          <TactileStepper value={quantity} min={1} max={100} onChange={setQuantity} />

          <button
            type="button"
            disabled={!orderingEnabled || !item.effective_is_available || validating}
            onClick={() => void handleConfirm()}
            className="rp-btn-tactile flex-1 rounded-full bg-blue-900 px-5 py-3 text-xs font-semibold text-white shadow-sm shadow-blue-900/20 hover:bg-blue-950 disabled:bg-slate-300 disabled:text-slate-500"
          >
            {validating ? (
              "Adding..."
            ) : (
              <span className="inline-flex items-center justify-center gap-1.5">
                Add to Cart · {branch.currencyCode}{" "}
                <RollingNumber value={(estimatedUnitPrice * quantity).toFixed(2)} />
              </span>
            )}
          </button>
        </div>
      </motion.div>
    </motion.div>
  );

  return createPortal(modal, document.body);
}
