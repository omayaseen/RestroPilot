import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/features/auth/context/AuthContext";
import { ROLE_LABELS } from "@/features/auth/types/auth";
import { acceptInvitation, previewInvitation } from "@/features/staff/api/staffApi";
import type { InvitationPreview } from "@/features/staff/types/staff";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

export function InviteAcceptPage({ token }: { token: string }) {
  const { user, isAuthenticated, applyAuthResponse, logout } = useAuth();
  const { navigate } = useRouter();
  const [preview, setPreview] = useState<InvitationPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await previewInvitation(token);
      setPreview(data);
    } catch (err) {
      setPreview(null);
      setError(err instanceof ApiError ? err.message : "Invalid invitation link.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAccept = async (event?: FormEvent) => {
    event?.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await acceptInvitation(
        token,
        isAuthenticated
          ? {}
          : { full_name: fullName, password, phone: phone.trim() || undefined },
      );
      applyAuthResponse(res.auth);
      navigate("/workspace");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to accept invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="rp-card mx-auto max-w-md rounded-2xl p-6 text-center text-sm text-slate-500">
        Verifying invitation...
      </div>
    );
  }

  if (!preview) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center">
        <h1 className="font-display text-lg font-bold text-rose-800">Invalid Invitation</h1>
        <p className="mt-2 text-sm text-rose-700">
          {error || "This invitation link is invalid or could not be found."}
        </p>
        <Link
          to="/"
          className="mt-4 inline-block rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
        >
          Back to Home
        </Link>
      </div>
    );
  }

  const isActionable = preview.status === "pending";
  const emailMatches =
    isAuthenticated && user?.email.toLowerCase() === preview.email.toLowerCase();

  return (
    <div className="mx-auto max-w-md py-4">
      <div className="rp-card rounded-[28px] p-7">
        <span className="text-xs font-bold uppercase tracking-widest text-blue-800">
          Staff Invitation
        </span>
        <h1 className="font-display mt-1 text-xl font-extrabold text-slate-900">
          Join {preview.tenant_name}
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Invited email: <span className="font-semibold text-slate-900">{preview.email}</span>
        </p>
        <p className="mt-1 text-sm text-slate-600">
          Role:{" "}
          <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-800">
            {ROLE_LABELS[preview.role]}
          </span>
          {preview.branch_name ? (
            <span className="ml-2 text-slate-700">at {preview.branch_name}</span>
          ) : (
            <span className="ml-2 text-slate-700">(all branches)</span>
          )}
        </p>
        <p className="mt-1 text-xs text-slate-400">
          Expires {new Date(preview.expires_at).toLocaleString()}
        </p>

        {error ? (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        ) : null}

        {!isActionable ? (
          <div className="mt-5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm text-slate-700">
            This invitation is currently <strong className="capitalize">{preview.status}</strong>{" "}
            and cannot be accepted. Please ask your restaurant manager for a new invite.
          </div>
        ) : isAuthenticated && emailMatches ? (
          <button
            type="button"
            disabled={submitting}
            onClick={() => void handleAccept()}
            className="mt-6 w-full rounded-full bg-emerald-600 px-4 py-3 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            {submitting ? "Accepting..." : "Accept Invitation"}
          </button>
        ) : isAuthenticated && !emailMatches ? (
          <div className="mt-5 space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <p>
              You are signed in as <strong>{user?.email}</strong>, which does not match{" "}
              <strong>{preview.email}</strong>.
            </p>
            <button
              type="button"
              onClick={() => void logout()}
              className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Sign out to switch account
            </button>
          </div>
        ) : preview.is_existing_user ? (
          <div className="mt-5 space-y-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm text-slate-700">
            <p>
              An account for <strong>{preview.email}</strong> already exists. Sign in to accept this
              invitation.
            </p>
            <Link
              to={`/login?redirect=${encodeURIComponent(`/invitations/${token}`)}`}
              className="inline-block rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
            >
              Sign in to accept
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleAccept(e)} className="mt-5 space-y-4">
            <div>
              <label htmlFor="inv-name" className="block text-xs font-semibold text-slate-700">
                Full name
              </label>
              <input
                id="inv-name"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="inv-phone" className="block text-xs font-semibold text-slate-700">
                Phone (optional)
              </label>
              <input
                id="inv-phone"
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="inv-password" className="block text-xs font-semibold text-slate-700">
                Create password (min 8 characters)
              </label>
              <input
                id="inv-password"
                type="password"
                required
                minLength={8}
                maxLength={72}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rp-input mt-1.5 w-full rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-full bg-blue-900 px-4 py-3 text-sm font-semibold text-white hover:bg-blue-950 disabled:opacity-60"
            >
              {submitting ? "Creating account..." : "Create Account & Join Team"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
