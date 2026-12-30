import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  activateBranch,
  createBranchProfile,
  deactivateBranch,
  fetchBranchProfiles,
  fetchBrandProfiles,
  updateBranchProfile,
} from "@/features/restaurants/api/restaurantApi";
import {
  WEEKDAYS,
  type BranchProfile,
  type BrandProfile,
  type DayOperatingHours,
} from "@/features/restaurants/types/restaurant";
import { ApiError } from "@/lib/apiClient";

interface BranchManagementPanelProps {
  tenantId: string;
  canCreateOrDeactivate: boolean;
  onChanged?: () => void;
}

function defaultHours(): Record<string, DayOperatingHours> {
  const map: Record<string, DayOperatingHours> = {};
  for (const day of WEEKDAYS) {
    map[day] = { is_open: true, open_time: "09:00", close_time: "22:00" };
  }
  return map;
}

export function BranchManagementPanel({
  tenantId,
  canCreateOrDeactivate,
  onChanged,
}: BranchManagementPanelProps) {
  const [brands, setBrands] = useState<BrandProfile[]>([]);
  const [branches, setBranches] = useState<BranchProfile[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create form
  const [newBrandId, setNewBrandId] = useState("");
  const [newName, setNewName] = useState("");
  const [newCode, setNewCode] = useState("");
  const [newTimezone, setNewTimezone] = useState("UTC");

  // Edit form
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [addressLine, setAddressLine] = useState("");
  const [city, setCity] = useState("");
  const [stateRegion, setStateRegion] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [countryCode, setCountryCode] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [isOrderingEnabled, setIsOrderingEnabled] = useState(true);
  const [supportsDineIn, setSupportsDineIn] = useState(true);
  const [supportsTakeaway, setSupportsTakeaway] = useState(true);
  const [supportsDelivery, setSupportsDelivery] = useState(false);
  const [hours, setHours] = useState<Record<string, DayOperatingHours>>(defaultHours);
  const [currencyCode, setCurrencyCode] = useState("USD");
  const [taxRatePercent, setTaxRatePercent] = useState("0");
  const [defaultPrepMinutes, setDefaultPrepMinutes] = useState("15");

  const populate = useCallback((b: BranchProfile) => {
    setName(b.name);
    setCode(b.code);
    setTimezone(b.timezone);
    setAddressLine(b.address_line ?? "");
    setCity(b.city ?? "");
    setStateRegion(b.state_region ?? "");
    setPostalCode(b.postal_code ?? "");
    setCountryCode(b.country_code ?? "");
    setContactEmail(b.contact_email ?? "");
    setContactPhone(b.contact_phone ?? "");
    setIsOrderingEnabled(b.is_ordering_enabled);
    setSupportsDineIn(b.supports_dine_in);
    setSupportsTakeaway(b.supports_takeaway);
    setSupportsDelivery(b.supports_delivery);
    const merged = defaultHours();
    for (const day of WEEKDAYS) {
      if (b.operating_hours?.[day]) {
        merged[day] = b.operating_hours[day];
      }
    }
    setHours(merged);
    const cfg = b.branch_config ?? {};
    setCurrencyCode(typeof cfg.currency_code === "string" ? cfg.currency_code : "USD");
    setTaxRatePercent(
      cfg.tax_rate_percent !== undefined ? String(cfg.tax_rate_percent) : "0",
    );
    setDefaultPrepMinutes(
      cfg.default_prep_time_minutes !== undefined
        ? String(cfg.default_prep_time_minutes)
        : "15",
    );
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [brandList, branchList] = await Promise.all([
        fetchBrandProfiles(tenantId),
        fetchBranchProfiles(tenantId),
      ]);
      setBrands(brandList);
      setBranches(branchList);
      if (brandList.length > 0 && !newBrandId) {
        setNewBrandId(brandList[0].id);
      }
      const chosen = branchList.find((b) => b.id === selectedId) ?? branchList[0] ?? null;
      setSelectedId(chosen?.id ?? null);
      if (chosen) {
        populate(chosen);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load branches.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, selectedId, newBrandId, populate]);

  useEffect(() => {
    void load();
  }, [load]);

  const selected = branches.find((b) => b.id === selectedId) ?? null;

  const handleSelect = (branch: BranchProfile) => {
    setSelectedId(branch.id);
    populate(branch);
    setError(null);
    setNotice(null);
  };

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!newBrandId) return;
    setError(null);
    setNotice(null);
    try {
      const created = await createBranchProfile(tenantId, {
        brand_id: newBrandId,
        name: newName,
        code: newCode,
        timezone: newTimezone,
        operating_hours: defaultHours(),
      });
      setNewName("");
      setNewCode("");
      setBranches((prev) => [...prev, created]);
      setSelectedId(created.id);
      populate(created);
      setNotice(`Created branch "${created.name}".`);
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create branch.");
    }
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateBranchProfile(tenantId, selected.id, {
        name,
        code,
        timezone,
        address_line: addressLine.trim() || null,
        city: city.trim() || null,
        state_region: stateRegion.trim() || null,
        postal_code: postalCode.trim() || null,
        country_code: countryCode.trim().toUpperCase() || null,
        contact_email: contactEmail.trim() || null,
        contact_phone: contactPhone.trim() || null,
        is_ordering_enabled: isOrderingEnabled,
        supports_dine_in: supportsDineIn,
        supports_takeaway: supportsTakeaway,
        supports_delivery: supportsDelivery,
        operating_hours: hours,
        branch_config: {
          currency_code: currencyCode.trim().toUpperCase() || "USD",
          tax_rate_percent: Number(taxRatePercent) || 0,
          default_prep_time_minutes: Number(defaultPrepMinutes) || 15,
        },
      });
      setBranches((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
      populate(updated);
      setNotice(`Saved settings for "${updated.name}".`);
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update branch.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async () => {
    if (!selected || !canCreateOrDeactivate) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = selected.is_active
        ? await deactivateBranch(tenantId, selected.id)
        : await activateBranch(tenantId, selected.id);
      setBranches((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
      populate(updated);
      setNotice(
        updated.is_active
          ? `Reactivated branch "${updated.name}".`
          : `Deactivated branch "${updated.name}". Ordering is disabled.`,
      );
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update branch status.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
        Loading branches...
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="space-y-4">
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <h2 className="text-sm font-semibold text-slate-900">Branches</h2>
          {branches.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">No accessible branches.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {branches.map((b) => (
                <li key={b.id}>
                  <button
                    type="button"
                    onClick={() => handleSelect(b)}
                    className={`w-full rounded-xl border px-3.5 py-2.5 text-left transition ${
                      selectedId === b.id
                        ? "border-amber-500/60 bg-blue-50"
                        : "border-[#E2E8F0] bg-[#F8FAFC] hover:border-[#CBD5E1]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-900">{b.name}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          !b.is_active
                            ? "bg-rose-50 text-rose-700"
                            : b.is_ordering_enabled
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-blue-50 text-blue-800"
                        }`}
                      >
                        {!b.is_active
                          ? "Inactive"
                          : b.is_ordering_enabled
                            ? "Ordering On"
                            : "Ordering Paused"}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {b.brand_name} · <span className="font-mono">{b.code}</span>
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {canCreateOrDeactivate && brands.length > 0 ? (
            <form
              onSubmit={(e) => void handleCreate(e)}
              className="mt-4 space-y-2 border-t border-[#E2E8F0] pt-4"
            >
              <h3 className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                Add Branch
              </h3>
              <select
                value={newBrandId}
                onChange={(e) => setNewBrandId(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
              >
                {brands.map((br) => (
                  <option key={br.id} value={br.id}>
                    {br.name}
                  </option>
                ))}
              </select>
              <input
                required
                placeholder="Branch name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  required
                  placeholder="DOWNTOWN-02"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value.toUpperCase())}
                  className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 font-mono text-xs text-slate-900"
                />
                <input
                  required
                  placeholder="UTC"
                  value={newTimezone}
                  onChange={(e) => setNewTimezone(e.target.value)}
                  className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-lg bg-blue-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
              >
                Create Branch
              </button>
            </form>
          ) : null}
        </div>
      </div>

      <div className="lg:col-span-2">
        {error ? (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        ) : null}
        {notice ? (
          <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        ) : null}

        {selected ? (
          <form
            onSubmit={(e) => void handleSave(e)}
            className="space-y-5 rounded-2xl border border-[#E2E8F0] bg-white p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">{selected.name}</h2>
                <p className="text-xs text-slate-500">Brand: {selected.brand_name}</p>
              </div>
              {canCreateOrDeactivate ? (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void handleToggleActive()}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    selected.is_active
                      ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                      : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                  }`}
                >
                  {selected.is_active ? "Deactivate Branch" : "Activate Branch"}
                </button>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Branch Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Branch Code</label>
                <input
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value.toUpperCase())}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 font-mono text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Timezone</label>
                <input
                  required
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-700">Address</label>
                <input
                  value={addressLine}
                  onChange={(e) => setAddressLine(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">City</label>
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">State / Region</label>
                <input
                  value={stateRegion}
                  onChange={(e) => setStateRegion(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Postal Code</label>
                <input
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Country Code</label>
                <input
                  maxLength={2}
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 font-mono text-xs text-slate-900"
                  placeholder="US"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Contact Email</label>
                <input
                  type="email"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Contact Phone</label>
                <input
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                />
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                Ordering Availability & Configuration
              </h3>
              <div className="mt-3 flex flex-wrap gap-5 text-xs text-slate-800">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={isOrderingEnabled}
                    onChange={(e) => setIsOrderingEnabled(e.target.checked)}
                  />
                  Accepting Orders
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={supportsDineIn}
                    onChange={(e) => setSupportsDineIn(e.target.checked)}
                  />
                  Dine-in
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={supportsTakeaway}
                    onChange={(e) => setSupportsTakeaway(e.target.checked)}
                  />
                  Takeaway
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={supportsDelivery}
                    onChange={(e) => setSupportsDelivery(e.target.checked)}
                  />
                  Delivery
                </label>
              </div>
              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-[11px] text-slate-500">Currency Code</label>
                  <input
                    maxLength={3}
                    value={currencyCode}
                    onChange={(e) => setCurrencyCode(e.target.value.toUpperCase())}
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500">Tax Rate (%)</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={taxRatePercent}
                    onChange={(e) => setTaxRatePercent(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500">Default Prep (min)</label>
                  <input
                    type="number"
                    min="0"
                    max="240"
                    value={defaultPrepMinutes}
                    onChange={(e) => setDefaultPrepMinutes(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                  />
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                Operating Hours
              </h3>
              <div className="mt-3 space-y-2">
                {WEEKDAYS.map((day) => {
                  const d = hours[day] ?? { is_open: false, open_time: "09:00", close_time: "22:00" };
                  return (
                    <div
                      key={day}
                      className="grid grid-cols-12 items-center gap-2 text-xs text-slate-700"
                    >
                      <span className="col-span-4 capitalize sm:col-span-3">{day}</span>
                      <label className="col-span-3 flex items-center gap-1.5 sm:col-span-2">
                        <input
                          type="checkbox"
                          checked={d.is_open}
                          onChange={(e) =>
                            setHours((prev) => ({
                              ...prev,
                              [day]: { ...d, is_open: e.target.checked },
                            }))
                          }
                        />
                        {d.is_open ? "Open" : "Closed"}
                      </label>
                      <input
                        type="time"
                        disabled={!d.is_open}
                        value={d.open_time ?? "09:00"}
                        onChange={(e) =>
                          setHours((prev) => ({
                            ...prev,
                            [day]: { ...d, open_time: e.target.value },
                          }))
                        }
                        className="col-span-5 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-xs text-slate-900 disabled:opacity-40 sm:col-span-3"
                      />
                      <input
                        type="time"
                        disabled={!d.is_open}
                        value={d.close_time ?? "22:00"}
                        onChange={(e) =>
                          setHours((prev) => ({
                            ...prev,
                            [day]: { ...d, close_time: e.target.value },
                          }))
                        }
                        className="col-span-5 col-start-8 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-xs text-slate-900 disabled:opacity-40 sm:col-span-3 sm:col-start-auto"
                      />
                    </div>
                  );
                })}
              </div>
            </div>

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950 disabled:opacity-60"
            >
              {saving ? "Saving..." : "Save Branch Settings"}
            </button>
          </form>
        ) : (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
            Select a branch to manage its details, hours, and configuration.
          </div>
        )}
      </div>
    </div>
  );
}
