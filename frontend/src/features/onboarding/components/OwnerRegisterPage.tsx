import { useState, type FormEvent } from "react";
import { useAuth } from "@/features/auth/context/AuthContext";
import {
  registerOwnerAndApply,
  submitRestaurantApplication,
} from "@/features/onboarding/api/onboardingApi";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

function toSlug(input: string): string {
  return input
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 100);
}

export function OwnerRegisterPage() {
  const { isAuthenticated, user, applyAuthResponse } = useAuth();
  const { navigate } = useRouter();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");

  const [businessName, setBusinessName] = useState("");
  const [businessSlug, setBusinessSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [brandName, setBrandName] = useState("");
  const [branchName, setBranchName] = useState("Main Branch");
  const [branchCode, setBranchCode] = useState("MAIN-01");
  const [timezone, setTimezone] = useState("UTC");
  const [city, setCity] = useState("");
  const [countryCode, setCountryCode] = useState("");
  const [addressLine, setAddressLine] = useState("");
  const [notes, setNotes] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleBusinessNameChange = (value: string) => {
    setBusinessName(value);
    if (!slugTouched) {
      setBusinessSlug(toSlug(value));
    }
    if (!brandName || brandName === businessName) {
      setBrandName(value);
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    const appFields = {
      business_name: businessName,
      business_slug: businessSlug,
      brand_name: brandName,
      branch_name: branchName,
      branch_code: branchCode,
      timezone,
      address_line: addressLine.trim() || undefined,
      city: city.trim() || undefined,
      country_code: countryCode.trim() || undefined,
      contact_phone: phone.trim() || undefined,
      notes: notes.trim() || undefined,
    };

    try {
      if (isAuthenticated) {
        await submitRestaurantApplication(appFields);
      } else {
        const res = await registerOwnerAndApply({
          ...appFields,
          full_name: fullName,
          email,
          phone: phone.trim() || undefined,
          password,
        });
        applyAuthResponse(res.auth);
      }
      navigate("/applications");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit restaurant application.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl py-4">
      <div className="rp-card rounded-[28px] p-7">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h1 className="font-display text-2xl font-extrabold text-slate-900">
              {isAuthenticated ? "Apply to Onboard a Restaurant" : "Register as Restaurant Owner"}
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Applications start in <span className="font-semibold text-blue-800">pending</span>{" "}
              status until reviewed and approved by a Platform Admin.
            </p>
          </div>
          {isAuthenticated && user ? (
            <span className="rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1 text-xs font-medium text-slate-700">
              {user.email}
            </span>
          ) : null}
        </div>

        {error ? (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        ) : null}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-6">
          {!isAuthenticated ? (
            <fieldset className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <legend className="px-2 text-xs font-bold uppercase tracking-wider text-blue-800">
                Owner Account
              </legend>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="owner-name" className="block text-xs font-semibold text-slate-700">
                    Full name
                  </label>
                  <input
                    id="owner-name"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                    placeholder="Priya Nair"
                  />
                </div>
                <div>
                  <label htmlFor="owner-email" className="block text-xs font-semibold text-slate-700">
                    Work email
                  </label>
                  <input
                    id="owner-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                    placeholder="owner@embergrill.com"
                  />
                </div>
                <div>
                  <label htmlFor="owner-phone" className="block text-xs font-semibold text-slate-700">
                    Phone (optional)
                  </label>
                  <input
                    id="owner-phone"
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                    placeholder="+1 555 0199"
                  />
                </div>
                <div>
                  <label
                    htmlFor="owner-password"
                    className="block text-xs font-semibold text-slate-700"
                  >
                    Password (min 8 characters)
                  </label>
                  <input
                    id="owner-password"
                    type="password"
                    required
                    minLength={8}
                    maxLength={72}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                    placeholder="••••••••"
                  />
                </div>
              </div>
            </fieldset>
          ) : null}

          <fieldset className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <legend className="px-2 text-xs font-bold uppercase tracking-wider text-blue-800">
              Restaurant Details
            </legend>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="biz-name" className="block text-xs font-semibold text-slate-700">
                  Business name
                </label>
                <input
                  id="biz-name"
                  required
                  minLength={2}
                  value={businessName}
                  onChange={(e) => handleBusinessNameChange(e.target.value)}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                  placeholder="Ember Hospitality Group"
                />
              </div>
              <div>
                <label htmlFor="biz-slug" className="block text-xs font-semibold text-slate-700">
                  Business slug
                </label>
                <input
                  id="biz-slug"
                  required
                  minLength={2}
                  value={businessSlug}
                  onChange={(e) => {
                    setSlugTouched(true);
                    setBusinessSlug(e.target.value);
                  }}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 font-mono text-sm"
                  placeholder="ember-hospitality"
                />
              </div>
              <div>
                <label htmlFor="brand-name" className="block text-xs font-semibold text-slate-700">
                  Initial brand name
                </label>
                <input
                  id="brand-name"
                  required
                  minLength={2}
                  value={brandName}
                  onChange={(e) => setBrandName(e.target.value)}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                  placeholder="Ember Grill"
                />
              </div>
              <div>
                <label htmlFor="branch-name" className="block text-xs font-semibold text-slate-700">
                  First branch name
                </label>
                <input
                  id="branch-name"
                  required
                  minLength={2}
                  value={branchName}
                  onChange={(e) => setBranchName(e.target.value)}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="branch-code" className="block text-xs font-semibold text-slate-700">
                  Branch code
                </label>
                <input
                  id="branch-code"
                  required
                  minLength={2}
                  value={branchCode}
                  onChange={(e) => setBranchCode(e.target.value.toUpperCase())}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label htmlFor="timezone" className="block text-xs font-semibold text-slate-700">
                  Timezone
                </label>
                <input
                  id="timezone"
                  required
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                  placeholder="Asia/Kolkata or UTC"
                />
              </div>
              <div>
                <label htmlFor="city" className="block text-xs font-semibold text-slate-700">
                  City (optional)
                </label>
                <input
                  id="city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="country" className="block text-xs font-semibold text-slate-700">
                  Country code (2 letters, optional)
                </label>
                <input
                  id="country"
                  maxLength={2}
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
                  className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 font-mono text-sm"
                  placeholder="US"
                />
              </div>
            </div>
            <div>
              <label htmlFor="address" className="block text-xs font-semibold text-slate-700">
                Address (optional)
              </label>
              <input
                id="address"
                value={addressLine}
                onChange={(e) => setAddressLine(e.target.value)}
                className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="notes" className="block text-xs font-semibold text-slate-700">
                Notes for reviewer (optional)
              </label>
              <textarea
                id="notes"
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
                placeholder="Tell us about your restaurant concept or planned launch date."
              />
            </div>
          </fieldset>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-full bg-blue-900 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-950 disabled:opacity-60"
          >
            {submitting ? "Submitting application..." : "Submit restaurant application"}
          </button>
        </form>

        {!isAuthenticated ? (
          <div className="mt-5 border-t border-slate-100 pt-4 text-xs text-slate-500">
            Already have a RestroPilot account?{" "}
            <Link
              to="/login?redirect=/register-owner"
              className="font-semibold text-blue-800 hover:underline"
            >
              Sign in first
            </Link>
          </div>
        ) : null}
      </div>
    </div>
  );
}
