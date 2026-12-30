import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  createBrandProfile,
  fetchBrandProfiles,
  fetchPublicBrandDetail,
  updateBrandProfile,
} from "@/features/restaurants/api/restaurantApi";
import type { BrandProfile, PublicBrandDetail } from "@/features/restaurants/types/restaurant";
import { ApiError } from "@/lib/apiClient";

interface BrandSettingsPanelProps {
  tenantId: string;
  canEdit: boolean;
  onChanged?: () => void;
}

export function BrandSettingsPanel({ tenantId, canEdit, onChanged }: BrandSettingsPanelProps) {
  const [brands, setBrands] = useState<BrandProfile[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [publicPreview, setPublicPreview] = useState<PublicBrandDetail | null>(null);

  // Create form
  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");

  // Edit form
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [logoUrl, setLogoUrl] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [cuisines, setCuisines] = useState<string[]>([]);
  const [cuisineInput, setCuisineInput] = useState("");
  const [isPublic, setIsPublic] = useState(true);
  const [isActive, setIsActive] = useState(true);

  const populateForm = useCallback((brand: BrandProfile) => {
    setName(brand.name);
    setSlug(brand.slug);
    setDescription(brand.description ?? "");
    setLogoUrl(brand.logo_url ?? "");
    setContactEmail(brand.contact_email ?? "");
    setContactPhone(brand.contact_phone ?? "");
    setWebsiteUrl(brand.website_url ?? "");
    setCuisines(brand.cuisine_types ?? []);
    setIsPublic(brand.is_public);
    setIsActive(brand.is_active);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await fetchBrandProfiles(tenantId);
      setBrands(list);
      const chosen = list.find((b) => b.id === selectedId) ?? list[0] ?? null;
      setSelectedId(chosen?.id ?? null);
      if (chosen) {
        populateForm(chosen);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load brands.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, selectedId, populateForm]);

  useEffect(() => {
    void load();
  }, [load]);

  const selectedBrand = brands.find((b) => b.id === selectedId) ?? null;

  useEffect(() => {
    if (!selectedBrand || !selectedBrand.is_public || !selectedBrand.is_active) {
      setPublicPreview(null);
      return;
    }
    void fetchPublicBrandDetail(selectedBrand.slug)
      .then(setPublicPreview)
      .catch(() => setPublicPreview(null));
  }, [selectedBrand]);

  const handleSelect = (brand: BrandProfile) => {
    setSelectedId(brand.id);
    populateForm(brand);
    setError(null);
    setNotice(null);
  };

  const handleAddCuisine = () => {
    const cleaned = cuisineInput.trim();
    if (!cleaned) return;
    if (!cuisines.some((c) => c.toLowerCase() === cleaned.toLowerCase())) {
      setCuisines([...cuisines, cleaned]);
    }
    setCuisineInput("");
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedBrand || !canEdit) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateBrandProfile(tenantId, selectedBrand.id, {
        name,
        slug,
        description: description.trim() || null,
        logo_url: logoUrl.trim() || null,
        contact_email: contactEmail.trim() || null,
        contact_phone: contactPhone.trim() || null,
        website_url: websiteUrl.trim() || null,
        cuisine_types: cuisines,
        is_public: isPublic,
        is_active: isActive,
      });
      setBrands((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
      populateForm(updated);
      setNotice(`Saved brand profile for "${updated.name}".`);
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save brand profile.");
    } finally {
      setSaving(false);
    }
  };

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!canEdit) return;
    setError(null);
    setNotice(null);
    try {
      const created = await createBrandProfile(tenantId, {
        name: newName,
        slug: newSlug,
      });
      setNewName("");
      setNewSlug("");
      setBrands((prev) => [...prev, created]);
      setSelectedId(created.id);
      populateForm(created);
      setNotice(`Created brand "${created.name}".`);
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create brand.");
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
        Loading brand profiles...
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="space-y-4">
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <h2 className="text-sm font-semibold text-slate-900">Restaurant Brands</h2>
          {brands.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">No brands configured yet.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {brands.map((brand) => (
                <li key={brand.id}>
                  <button
                    type="button"
                    onClick={() => handleSelect(brand)}
                    className={`w-full rounded-xl border px-3.5 py-2.5 text-left transition ${
                      selectedId === brand.id
                        ? "border-amber-500/60 bg-blue-50"
                        : "border-[#E2E8F0] bg-[#F8FAFC] hover:border-[#CBD5E1]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-900">{brand.name}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          brand.is_active
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {brand.is_active ? "Active" : "Inactive"}
                      </span>
                    </div>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-500">{brand.slug}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {canEdit ? (
            <form
              onSubmit={(e) => void handleCreate(e)}
              className="mt-4 space-y-2 border-t border-[#E2E8F0] pt-4"
            >
              <h3 className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                Add New Brand
              </h3>
              <input
                required
                minLength={2}
                placeholder="Brand name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
              />
              <input
                required
                minLength={2}
                placeholder="brand-slug"
                value={newSlug}
                onChange={(e) => setNewSlug(e.target.value)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 font-mono text-xs text-slate-900"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-blue-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-950"
              >
                Create Brand
              </button>
            </form>
          ) : null}
        </div>

        {publicPreview ? (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">
              Public Brand Preview
            </p>
            <div className="mt-3 flex items-center gap-3">
              {publicPreview.logo_url ? (
                <img
                  src={publicPreview.logo_url}
                  alt={publicPreview.name}
                  loading="lazy"
                  decoding="async"
                  className="h-10 w-10 rounded-lg object-cover"
                />
              ) : (
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-xs font-bold text-blue-800">
                  {publicPreview.name.slice(0, 2).toUpperCase()}
                </div>
              )}
              <div>
                <p className="text-sm font-semibold text-slate-900">{publicPreview.name}</p>
                <p className="text-xs text-slate-500">
                  {publicPreview.branches.length} active branch(es)
                </p>
              </div>
            </div>
            {publicPreview.description ? (
              <p className="mt-2 text-xs text-slate-700">{publicPreview.description}</p>
            ) : null}
            {publicPreview.cuisine_types.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {publicPreview.cuisine_types.map((c) => (
                  <span
                    key={c}
                    className="rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-0.5 text-[10px] text-slate-700"
                  >
                    {c}
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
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

        {selectedBrand ? (
          <form
            onSubmit={(e) => void handleSave(e)}
            className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">Brand Profile Settings</h2>
              {!canEdit ? (
                <span className="rounded-full border border-[#CBD5E1] bg-slate-100 px-2.5 py-0.5 text-[11px] text-slate-700">
                  Read-only (Owner edits)
                </span>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">Brand Name</label>
                <input
                  disabled={!canEdit}
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Slug</label>
                <input
                  disabled={!canEdit}
                  required
                  value={slug}
                  onChange={(e) => setSlug(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 font-mono text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-700">Description</label>
                <textarea
                  disabled={!canEdit}
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                  placeholder="Describe your brand story, signature dishes, and dining style."
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Logo URL</label>
                <input
                  disabled={!canEdit}
                  value={logoUrl}
                  onChange={(e) => setLogoUrl(e.target.value)}
                  placeholder="https://example.com/logo.png"
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Website URL</label>
                <input
                  disabled={!canEdit}
                  value={websiteUrl}
                  onChange={(e) => setWebsiteUrl(e.target.value)}
                  placeholder="https://brand.example.com"
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Contact Email</label>
                <input
                  disabled={!canEdit}
                  type="email"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Contact Phone</label>
                <input
                  disabled={!canEdit}
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-sm text-slate-900 disabled:opacity-60"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">Cuisine Types</label>
              <div className="mt-2 flex flex-wrap gap-2">
                {cuisines.map((c) => (
                  <span
                    key={c}
                    className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-blue-50 px-3 py-1 text-xs text-blue-900"
                  >
                    {c}
                    {canEdit ? (
                      <button
                        type="button"
                        onClick={() => setCuisines((prev) => prev.filter((item) => item !== c))}
                        className="text-blue-800 hover:text-slate-900"
                      >
                        ×
                      </button>
                    ) : null}
                  </span>
                ))}
              </div>
              {canEdit ? (
                <div className="mt-2 flex gap-2">
                  <input
                    value={cuisineInput}
                    onChange={(e) => setCuisineInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddCuisine();
                      }
                    }}
                    placeholder="e.g. Mediterranean, Grill, Vegan"
                    className="flex-1 rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-1.5 text-xs text-slate-900"
                  />
                  <button
                    type="button"
                    onClick={handleAddCuisine}
                    className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-200"
                  >
                    Add
                  </button>
                </div>
              ) : null}
            </div>

            <div className="flex flex-wrap gap-6 pt-1 text-xs text-slate-700">
              <label className="flex items-center gap-2">
                <input
                  disabled={!canEdit}
                  type="checkbox"
                  checked={isPublic}
                  onChange={(e) => setIsPublic(e.target.checked)}
                />
                Visible on public catalog
              </label>
              <label className="flex items-center gap-2">
                <input
                  disabled={!canEdit}
                  type="checkbox"
                  checked={isActive}
                  onChange={(e) => setIsActive(e.target.checked)}
                />
                Brand active
              </label>
            </div>

            {canEdit ? (
              <div className="border-t border-[#E2E8F0] pt-4">
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950 disabled:opacity-60"
                >
                  {saving ? "Saving..." : "Save Brand Settings"}
                </button>
              </div>
            ) : null}
          </form>
        ) : (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
            Select or create a brand to configure its profile.
          </div>
        )}
      </div>
    </div>
  );
}
