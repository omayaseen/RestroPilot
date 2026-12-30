import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/features/auth/context/AuthContext";
import { fetchMyApplications } from "@/features/onboarding/api/onboardingApi";
import type {
  RestaurantApplication,
  RestaurantApplicationStatus,
} from "@/features/onboarding/types/onboarding";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

const STATUS_BADGE: Record<RestaurantApplicationStatus, string> = {
  pending: "border-amber-200 bg-amber-50 text-amber-800",
  approved: "border-emerald-200 bg-emerald-50 text-emerald-700",
  rejected: "border-rose-200 bg-rose-50 text-rose-700",
  suspended: "border-blue-200 bg-blue-50 text-blue-800",
};

export function ApplicationStatusPage() {
  const { isAuthenticated, refreshProfile } = useAuth();
  const { navigate } = useRouter();
  const [applications, setApplications] = useState<RestaurantApplication[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMyApplications();
      setApplications(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load applications.");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleOpenWorkspace = async () => {
    await refreshProfile();
    navigate("/workspace");
  };

  if (!isAuthenticated) {
    return (
      <div className="rp-card mx-auto max-w-lg rounded-3xl p-8 text-center">
        <h1 className="font-display text-lg font-bold text-slate-900">Sign in to view applications</h1>
        <p className="mt-2 text-sm text-slate-500">
          Track pending, approved, rejected, or suspended restaurant onboarding requests.
        </p>
        <Link
          to="/login?redirect=/applications"
          className="mt-4 inline-block rounded-full bg-blue-900 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-950"
        >
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-slate-900">
            My Restaurant Applications
          </h1>
          <p className="text-sm text-slate-500">
            Track onboarding status and reviewer decisions for your restaurant submissions.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-full border border-[#E2E8F0] bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
          <Link
            to="/register-owner"
            className="rounded-full bg-blue-900 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-950"
          >
            New Application
          </Link>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="rp-card rounded-2xl p-8 text-center text-sm text-slate-500">
          Loading applications...
        </div>
      ) : applications.length === 0 ? (
        <div className="rp-card rounded-2xl p-8 text-center">
          <p className="text-sm text-slate-600">
            You have not submitted any restaurant applications yet.
          </p>
          <Link
            to="/register-owner"
            className="mt-4 inline-block rounded-full bg-blue-900 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-950"
          >
            Submit your first application
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {applications.map((app) => (
            <article key={app.id} className="rp-card rounded-2xl p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-display text-lg font-bold text-slate-900">
                      {app.business_name}
                    </h2>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${STATUS_BADGE[app.status]}`}
                    >
                      {app.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    Slug: <span className="font-mono text-slate-700">{app.business_slug}</span> ·
                    Brand: <span className="text-slate-700">{app.brand_name}</span> · Branch:{" "}
                    <span className="text-slate-700">
                      {app.branch_name} ({app.branch_code})
                    </span>
                  </p>
                </div>
                {app.status === "approved" ? (
                  <button
                    type="button"
                    onClick={() => void handleOpenWorkspace()}
                    className="rounded-full bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    Open Restaurant Workspace
                  </button>
                ) : null}
              </div>

              {app.review_notes ? (
                <div className="mt-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3 text-xs text-slate-700">
                  <span className="font-semibold text-slate-900">Reviewer notes: </span>
                  {app.review_notes}
                </div>
              ) : null}

              <p className="mt-3 text-xs text-slate-400">
                Submitted {new Date(app.created_at).toLocaleString()}
                {app.reviewed_at
                  ? ` · Reviewed ${new Date(app.reviewed_at).toLocaleString()}`
                  : ""}
              </p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
