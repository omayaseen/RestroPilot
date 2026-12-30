import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  createMenuCategory,
  createMenuItem,
  createMenuOption,
  createOptionGroup,
  fetchBrandMenu,
  reorderMenuCategories,
  reorderMenuItems,
  updateMenuCategory,
  updateMenuItem,
  updateMenuOption,
  updateOptionGroup,
} from "@/features/menus/api/menuApi";
import {
  DIETARY_LABELS,
  type BrandMenuResponse,
  type DietaryLabel,
  type MenuItem,
  type OptionGroupType,
} from "@/features/menus/types/menu";
import { fetchBrandProfiles } from "@/features/restaurants/api/restaurantApi";
import type { BrandProfile } from "@/features/restaurants/types/restaurant";
import { ApiError } from "@/lib/apiClient";

interface MenuManagementPanelProps {
  tenantId: string;
  canEditBrandMenu: boolean;
}

export function MenuManagementPanel({ tenantId, canEditBrandMenu }: MenuManagementPanelProps) {
  const [brands, setBrands] = useState<BrandProfile[]>([]);
  const [brandId, setBrandId] = useState<string>("");
  const [menu, setMenu] = useState<BrandMenuResponse | null>(null);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Category form
  const [newCatName, setNewCatName] = useState("");
  const [newCatDesc, setNewCatDesc] = useState("");

  // Item form (create or edit)
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [itemName, setItemName] = useState("");
  const [itemDesc, setItemDesc] = useState("");
  const [itemPrice, setItemPrice] = useState("9.99");
  const [itemPrep, setItemPrep] = useState("15");
  const [itemImageUrl, setItemImageUrl] = useState("");
  const [itemDietary, setItemDietary] = useState<DietaryLabel[]>([]);
  const [itemAvailable, setItemAvailable] = useState(true);

  // Option group form
  const [groupName, setGroupName] = useState("");
  const [groupType, setGroupType] = useState<OptionGroupType>("variant");
  const [groupRequired, setGroupRequired] = useState(false);
  const [groupMin, setGroupMin] = useState("0");
  const [groupMax, setGroupMax] = useState("1");

  // Option inline inputs keyed by groupId
  const [optionDrafts, setOptionDrafts] = useState<Record<string, { name: string; price: string }>>(
    {},
  );

  useEffect(() => {
    void fetchBrandProfiles(tenantId)
      .then((list) => {
        setBrands(list);
        if (list.length > 0) {
          setBrandId((prev) => prev || list[0].id);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load brands.");
        setLoading(false);
      });
  }, [tenantId]);

  const loadMenu = useCallback(async () => {
    if (!brandId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBrandMenu(tenantId, brandId, includeArchived);
      setMenu(data);
      setSelectedCategoryId((prev) =>
        prev && data.categories.some((c) => c.id === prev)
          ? prev
          : (data.categories[0]?.id ?? null),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load brand menu.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, brandId, includeArchived]);

  useEffect(() => {
    void loadMenu();
  }, [loadMenu]);

  const categories = menu?.categories ?? [];
  const selectedCategory = categories.find((c) => c.id === selectedCategoryId) ?? null;
  const allItems = categories.flatMap((c) => c.items);
  const selectedItem = allItems.find((i) => i.id === selectedItemId) ?? null;

  const resetItemForm = () => {
    setEditingItemId(null);
    setItemName("");
    setItemDesc("");
    setItemPrice("9.99");
    setItemPrep("15");
    setItemImageUrl("");
    setItemDietary([]);
    setItemAvailable(true);
  };

  const startEditItem = (item: MenuItem) => {
    setEditingItemId(item.id);
    setSelectedCategoryId(item.category_id);
    setItemName(item.name);
    setItemDesc(item.description ?? "");
    setItemPrice(item.base_price);
    setItemPrep(String(item.prep_time_minutes));
    setItemImageUrl(item.image_urls[0] ?? "");
    setItemDietary(item.dietary_labels as DietaryLabel[]);
    setItemAvailable(item.is_available);
  };

  const handleCreateCategory = async (event: FormEvent) => {
    event.preventDefault();
    if (!brandId || !canEditBrandMenu) return;
    setError(null);
    setNotice(null);
    try {
      const created = await createMenuCategory(tenantId, brandId, {
        name: newCatName,
        description: newCatDesc.trim() || null,
        sort_order: categories.length,
      });
      setNewCatName("");
      setNewCatDesc("");
      setSelectedCategoryId(created.id);
      setNotice(`Added category "${created.name}".`);
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create category.");
    }
  };

  const handleMoveCategory = async (index: number, direction: -1 | 1) => {
    const activeCats = categories.filter((c) => !c.archived_at);
    const activeIds = activeCats.map((c) => c.id);
    const targetId = categories[index]?.id;
    const pos = activeIds.indexOf(targetId);
    const swapPos = pos + direction;
    if (pos < 0 || swapPos < 0 || swapPos >= activeIds.length) return;
    const nextIds = [...activeIds];
    [nextIds[pos], nextIds[swapPos]] = [nextIds[swapPos], nextIds[pos]];
    try {
      await reorderMenuCategories(tenantId, brandId, nextIds);
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reorder categories.");
    }
  };

  const handleSaveItem = async (event: FormEvent) => {
    event.preventDefault();
    if (!brandId || !selectedCategoryId || !canEditBrandMenu) return;
    setError(null);
    setNotice(null);
    try {
      const payload = {
        category_id: selectedCategoryId,
        name: itemName,
        description: itemDesc.trim() || null,
        image_urls: itemImageUrl.trim() ? [itemImageUrl.trim()] : [],
        base_price: itemPrice,
        prep_time_minutes: Number(itemPrep) || 0,
        dietary_labels: itemDietary,
        is_available: itemAvailable,
      };
      if (editingItemId) {
        const updated = await updateMenuItem(tenantId, brandId, editingItemId, payload);
        setNotice(`Updated "${updated.name}" (branch overrides preserved).`);
        setSelectedItemId(updated.id);
      } else {
        const created = await createMenuItem(tenantId, brandId, {
          ...payload,
          sort_order: selectedCategory?.items.length ?? 0,
        });
        setNotice(`Created "${created.name}".`);
        setSelectedItemId(created.id);
      }
      resetItemForm();
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save menu item.");
    }
  };

  const handleMoveItem = async (itemId: string, direction: -1 | 1) => {
    if (!selectedCategory) return;
    const activeIds = selectedCategory.items.filter((i) => !i.archived_at).map((i) => i.id);
    const pos = activeIds.indexOf(itemId);
    const swapPos = pos + direction;
    if (pos < 0 || swapPos < 0 || swapPos >= activeIds.length) return;
    const nextIds = [...activeIds];
    [nextIds[pos], nextIds[swapPos]] = [nextIds[swapPos], nextIds[pos]];
    try {
      await reorderMenuItems(tenantId, brandId, selectedCategory.id, nextIds);
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reorder items.");
    }
  };

  const handleCreateGroup = async (event: FormEvent) => {
    event.preventDefault();
    if (!brandId || !selectedItem || !canEditBrandMenu) return;
    setError(null);
    setNotice(null);
    try {
      await createOptionGroup(tenantId, brandId, selectedItem.id, {
        name: groupName,
        group_type: groupType,
        is_required: groupRequired,
        min_selections: Number(groupMin) || 0,
        max_selections: Number(groupMax) || 1,
      });
      setGroupName("");
      setGroupRequired(false);
      setGroupMin("0");
      setGroupMax("1");
      setNotice("Option group added.");
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add option group.");
    }
  };

  const handleAddOption = async (groupId: string) => {
    const draft = optionDrafts[groupId];
    if (!draft?.name?.trim()) return;
    setError(null);
    try {
      await createMenuOption(tenantId, brandId, groupId, {
        name: draft.name.trim(),
        price_adjustment: draft.price?.trim() || "0.00",
      });
      setOptionDrafts((prev) => ({ ...prev, [groupId]: { name: "", price: "0.00" } }));
      await loadMenu();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add option.");
    }
  };

  const toggleDietary = (label: DietaryLabel) => {
    setItemDietary((prev) =>
      prev.includes(label) ? prev.filter((item) => item !== label) : [...prev, label],
    );
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label className="block text-[11px] text-slate-500">Brand Template</label>
            <select
              value={brandId}
              onChange={(e) => {
                setBrandId(e.target.value);
                setSelectedCategoryId(null);
                setSelectedItemId(null);
              }}
              className="mt-1 rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
            >
              {brands.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
          <label className="mt-4 flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />
            Show archived
          </label>
        </div>

        {!canEditBrandMenu ? (
          <span className="rounded-full border border-[#CBD5E1] bg-slate-100 px-3 py-1 text-xs text-slate-700">
            Read-only template — use Branch Menu tab for overrides
          </span>
        ) : (
          <span className="text-xs text-slate-500">
            Shared edits never overwrite branch-level price or availability overrides.
          </span>
        )}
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

      {loading ? (
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
          Loading brand menu...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Categories */}
          <div className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-4 lg:col-span-3">
            <h2 className="text-sm font-semibold text-slate-900">Categories</h2>
            {categories.length === 0 ? (
              <p className="text-xs text-slate-500">No categories yet.</p>
            ) : (
              <ul className="space-y-2">
                {categories.map((cat, idx) => (
                  <li
                    key={cat.id}
                    className={`rounded-xl border p-2.5 text-xs ${
                      selectedCategoryId === cat.id
                        ? "border-amber-500/60 bg-blue-50"
                        : "border-[#E2E8F0] bg-[#F8FAFC]"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedCategoryId(cat.id)}
                      className="w-full text-left"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`font-medium ${cat.archived_at ? "text-slate-500 line-through" : "text-slate-900"}`}
                        >
                          {cat.name}
                        </span>
                        <span className="text-[10px] text-slate-500">{cat.items.length}</span>
                      </div>
                      {!cat.is_visible && !cat.archived_at ? (
                        <span className="text-[10px] text-blue-800">Hidden</span>
                      ) : null}
                    </button>
                    {canEditBrandMenu ? (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {!cat.archived_at ? (
                          <>
                            <button
                              type="button"
                              onClick={() => void handleMoveCategory(idx, -1)}
                              className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700 hover:bg-slate-100"
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleMoveCategory(idx, 1)}
                              className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700 hover:bg-slate-100"
                            >
                              ↓
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                void updateMenuCategory(tenantId, brandId, cat.id, {
                                  is_visible: !cat.is_visible,
                                }).then(loadMenu)
                              }
                              className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700 hover:bg-slate-100"
                            >
                              {cat.is_visible ? "Hide" : "Show"}
                            </button>
                          </>
                        ) : null}
                        <button
                          type="button"
                          onClick={() =>
                            void updateMenuCategory(tenantId, brandId, cat.id, {
                              archived: !cat.archived_at,
                            }).then(loadMenu)
                          }
                          className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700 hover:bg-slate-100"
                        >
                          {cat.archived_at ? "Restore" : "Archive"}
                        </button>
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}

            {canEditBrandMenu ? (
              <form
                onSubmit={(e) => void handleCreateCategory(e)}
                className="space-y-2 border-t border-[#E2E8F0] pt-3"
              >
                <input
                  required
                  placeholder="New category name"
                  value={newCatName}
                  onChange={(e) => setNewCatName(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
                />
                <input
                  placeholder="Short description (optional)"
                  value={newCatDesc}
                  onChange={(e) => setNewCatDesc(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
                />
                <button
                  type="submit"
                  className="w-full rounded-lg bg-blue-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
                >
                  Add Category
                </button>
              </form>
            ) : null}
          </div>

          {/* Items + Editor */}
          <div className="space-y-5 lg:col-span-5">
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900">
                {selectedCategory ? `${selectedCategory.name} Items` : "Menu Items"}
              </h2>
              {!selectedCategory ? (
                <p className="mt-3 text-xs text-slate-500">Select or create a category first.</p>
              ) : selectedCategory.items.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">No items in this category yet.</p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {selectedCategory.items.map((item) => (
                    <li
                      key={item.id}
                      className={`rounded-xl border p-3 text-xs ${
                        selectedItemId === item.id
                          ? "border-amber-500/60 bg-blue-50"
                          : "border-[#E2E8F0] bg-[#F8FAFC]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedItemId(item.id)}
                          className="text-left"
                        >
                          <p
                            className={`text-sm font-medium ${item.archived_at ? "text-slate-500 line-through" : "text-slate-900"}`}
                          >
                            {item.name}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            ₹{item.base_price} · {item.prep_time_minutes} min · v{item.version}
                            {!item.is_available && !item.archived_at ? " · Unavailable" : ""}
                          </p>
                        </button>
                        {canEditBrandMenu ? (
                          <div className="flex flex-wrap gap-1">
                            {!item.archived_at ? (
                              <>
                                <button
                                  type="button"
                                  onClick={() => void handleMoveItem(item.id, -1)}
                                  className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700"
                                >
                                  ↑
                                </button>
                                <button
                                  type="button"
                                  onClick={() => void handleMoveItem(item.id, 1)}
                                  className="rounded border border-[#CBD5E1] px-1.5 py-0.5 text-[10px] text-slate-700"
                                >
                                  ↓
                                </button>
                                <button
                                  type="button"
                                  onClick={() => startEditItem(item)}
                                  className="rounded border border-[#CBD5E1] px-2 py-0.5 text-[10px] text-slate-800 hover:bg-slate-100"
                                >
                                  Edit
                                </button>
                              </>
                            ) : null}
                            <button
                              type="button"
                              onClick={() =>
                                void updateMenuItem(tenantId, brandId, item.id, {
                                  archived: !item.archived_at,
                                }).then(loadMenu)
                              }
                              className="rounded border border-[#CBD5E1] px-2 py-0.5 text-[10px] text-slate-700 hover:bg-slate-100"
                            >
                              {item.archived_at ? "Restore" : "Archive"}
                            </button>
                          </div>
                        ) : null}
                      </div>
                      {item.dietary_labels.length > 0 ? (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {item.dietary_labels.map((label) => (
                            <span
                              key={label}
                              className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] capitalize text-slate-700"
                            >
                              {label.replace("_", " ")}
                            </span>
                          ))}
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {canEditBrandMenu && selectedCategory && !selectedCategory.archived_at ? (
              <form
                onSubmit={(e) => void handleSaveItem(e)}
                className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                    {editingItemId ? "Edit Menu Item" : "Add Menu Item"}
                  </h3>
                  {editingItemId ? (
                    <button
                      type="button"
                      onClick={resetItemForm}
                      className="text-[11px] text-slate-500 hover:text-slate-900"
                    >
                      Cancel Edit
                    </button>
                  ) : null}
                </div>
                <input
                  required
                  placeholder="Item name"
                  value={itemName}
                  onChange={(e) => setItemName(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
                <textarea
                  rows={2}
                  placeholder="Description"
                  value={itemDesc}
                  onChange={(e) => setItemDesc(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[10px] text-slate-500">Base Price</label>
                    <input
                      required
                      type="number"
                      min="0"
                      step="0.01"
                      value={itemPrice}
                      onChange={(e) => setItemPrice(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-slate-500">Prep Time (min)</label>
                    <input
                      required
                      type="number"
                      min="0"
                      max="480"
                      value={itemPrep}
                      onChange={(e) => setItemPrep(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
                    />
                  </div>
                </div>
                <input
                  placeholder="Image URL (optional)"
                  value={itemImageUrl}
                  onChange={(e) => setItemImageUrl(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
                <div className="flex flex-wrap gap-1.5">
                  {DIETARY_LABELS.map((dl) => (
                    <button
                      key={dl.value}
                      type="button"
                      onClick={() => toggleDietary(dl.value)}
                      className={`rounded-full border px-2 py-0.5 text-[10px] transition ${
                        itemDietary.includes(dl.value)
                          ? "border-emerald-400 bg-emerald-100 text-emerald-800"
                          : "border-[#CBD5E1] bg-[#F8FAFC] text-slate-500"
                      }`}
                    >
                      {dl.label}
                    </button>
                  ))}
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={itemAvailable}
                    onChange={(e) => setItemAvailable(e.target.checked)}
                  />
                  Available by default
                </label>
                <button
                  type="submit"
                  className="rounded-lg bg-blue-900 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
                >
                  {editingItemId ? "Save Changes" : "Create Item"}
                </button>
              </form>
            ) : null}
          </div>

          {/* Variants & Add-ons */}
          <div className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-4 lg:col-span-4">
            <h2 className="text-sm font-semibold text-slate-900">Variants & Add-ons</h2>
            {!selectedItem ? (
              <p className="text-xs text-slate-500">
                Select a menu item to configure its variant and add-on groups.
              </p>
            ) : (
              <div className="space-y-4">
                <p className="text-xs text-slate-700">
                  Configuring: <strong className="text-slate-900">{selectedItem.name}</strong>
                </p>
                {selectedItem.option_groups.length === 0 ? (
                  <p className="text-xs text-slate-500">No variant or add-on groups yet.</p>
                ) : (
                  selectedItem.option_groups.map((group) => {
                    const draft = optionDrafts[group.id] ?? { name: "", price: "0.00" };
                    return (
                      <div
                        key={group.id}
                        className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <p className="font-semibold text-slate-900">{group.name}</p>
                            <p className="text-[10px] text-slate-500">
                              <span className="capitalize">{group.group_type}</span> ·{" "}
                              {group.is_required ? "Required" : "Optional"} · min{" "}
                              {group.min_selections} / max {group.max_selections}
                            </p>
                          </div>
                          {canEditBrandMenu ? (
                            <button
                              type="button"
                              onClick={() =>
                                void updateOptionGroup(tenantId, brandId, group.id, {
                                  archived: !group.archived_at,
                                }).then(loadMenu)
                              }
                              className="text-[10px] text-slate-500 hover:text-rose-700"
                            >
                              {group.archived_at ? "Restore" : "Archive"}
                            </button>
                          ) : null}
                        </div>
                        <ul className="mt-2 space-y-1">
                          {group.options.map((opt) => (
                            <li
                              key={opt.id}
                              className="flex items-center justify-between gap-2 rounded border border-[#E2E8F0] bg-white px-2 py-1"
                            >
                              <span
                                className={
                                  opt.archived_at ? "text-slate-500 line-through" : "text-slate-800"
                                }
                              >
                                {opt.name}
                                {!opt.is_available && !opt.archived_at ? " (off)" : ""}
                              </span>
                              <div className="flex items-center gap-2">
                                <span className="font-mono text-[11px] text-blue-800">
                                  {Number(opt.price_adjustment) >= 0 ? "+" : ""}$
                                  {opt.price_adjustment}
                                </span>
                                {canEditBrandMenu && !opt.archived_at ? (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      void updateMenuOption(tenantId, brandId, opt.id, {
                                        is_available: !opt.is_available,
                                      }).then(loadMenu)
                                    }
                                    className="text-[10px] text-slate-500 hover:text-slate-900"
                                  >
                                    Toggle
                                  </button>
                                ) : null}
                              </div>
                            </li>
                          ))}
                        </ul>
                        {canEditBrandMenu && !group.archived_at ? (
                          <div className="mt-2 flex gap-1.5">
                            <input
                              placeholder="Option name"
                              value={draft.name}
                              onChange={(e) =>
                                setOptionDrafts((prev) => ({
                                  ...prev,
                                  [group.id]: { ...draft, name: e.target.value },
                                }))
                              }
                              className="min-w-0 flex-1 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-[11px] text-slate-900"
                            />
                            <input
                              type="number"
                              step="0.01"
                              placeholder="±0.00"
                              value={draft.price}
                              onChange={(e) =>
                                setOptionDrafts((prev) => ({
                                  ...prev,
                                  [group.id]: { ...draft, price: e.target.value },
                                }))
                              }
                              className="w-20 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 font-mono text-[11px] text-slate-900"
                            />
                            <button
                              type="button"
                              onClick={() => void handleAddOption(group.id)}
                              className="rounded bg-slate-100 px-2 py-1 text-[11px] text-slate-900 hover:bg-slate-200"
                            >
                              Add
                            </button>
                          </div>
                        ) : null}
                      </div>
                    );
                  })
                )}

                {canEditBrandMenu && !selectedItem.archived_at ? (
                  <form
                    onSubmit={(e) => void handleCreateGroup(e)}
                    className="space-y-2 border-t border-[#E2E8F0] pt-3"
                  >
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-blue-800">
                      Add Group
                    </h3>
                    <input
                      required
                      placeholder="e.g. Size, Crust, Toppings"
                      value={groupName}
                      onChange={(e) => setGroupName(e.target.value)}
                      className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-xs text-slate-900"
                    />
                    <div className="grid grid-cols-3 gap-2">
                      <select
                        value={groupType}
                        onChange={(e) => setGroupType(e.target.value as OptionGroupType)}
                        className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-xs text-slate-900"
                      >
                        <option value="variant">Variant</option>
                        <option value="addon">Add-on</option>
                      </select>
                      <input
                        type="number"
                        min="0"
                        value={groupMin}
                        onChange={(e) => setGroupMin(e.target.value)}
                        title="Min selections"
                        className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-xs text-slate-900"
                        placeholder="Min"
                      />
                      <input
                        type="number"
                        min="1"
                        value={groupMax}
                        onChange={(e) => setGroupMax(e.target.value)}
                        title="Max selections"
                        className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-xs text-slate-900"
                        placeholder="Max"
                      />
                    </div>
                    <label className="flex items-center gap-2 text-xs text-slate-700">
                      <input
                        type="checkbox"
                        checked={groupRequired}
                        onChange={(e) => {
                          setGroupRequired(e.target.checked);
                          if (e.target.checked && Number(groupMin) < 1) {
                            setGroupMin("1");
                          }
                        }}
                      />
                      Required selection
                    </label>
                    <button
                      type="submit"
                      className="w-full rounded-lg bg-blue-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
                    >
                      Create Option Group
                    </button>
                  </form>
                ) : null}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
