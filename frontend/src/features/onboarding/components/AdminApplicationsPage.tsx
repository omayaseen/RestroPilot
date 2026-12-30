import {
  Activity,
  BarChart3,
  Building2,
  ClipboardCheck,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge, type BadgeTone } from "@/components/ui/StatusBadge";
import { WorkspaceShell, type WorkspaceNavItem } from "@/components/workspace/WorkspaceShell";
import { AdminAnalyticsSection } from "@/features/analytics/components/AdminAnalyticsSection";
import { useAuth } from "@/features/auth/context/AuthContext";
import {
  adminApproveApplication,
  adminFetchApplications,
  adminRejectApplication,
  adminSuspendApplication,
} from "@/features/onboarding/api/onboardingApi";
import type {
  RestaurantApplication,
  RestaurantApplicationStatus,
} from "@/features/onboarding/types/onboarding";
import { SystemStatusCard } from "@/features/system/components/SystemStatusCard";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";

const FILTERS: Array<RestaurantApplicationStatus | "all"> = [
  "all",
  "pending",
  "approved",
  "rejected",
  "suspended",
];

const STATUS_TONE: Record<RestaurantApplicationStatus, BadgeTone> = {
  pending: "amber",
  approved: "green",
  rejected: "red",
  suspended: "orange",
};

type AdminTab = "analytics" | "applications" | "restaurants" | "system";

export function AdminApplicationsPage() {
  const { user } = useAuth();
  const [adminTab, setAdminTab] = useState<AdminTab>("applications");
  const [filter, setFilter] = useState<RestaurantApplicationStatus | "all">("all");
  const [applications, setApplications] = useState<RestaurantApplication[]>([]);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!user?.is_platform_admin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await adminFetchApplications(adminTab === "restaurants" ? "approved" : filter);
      setApplications(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load applications.");
    } finally {
      setLoading(false);
    }
  }, [user?.is_platform_admin, filter, adminTab]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!user?.is_platform_admin) {
    return (
      <div className="mx-auto max-w-lg py-12">
        <div className="rp-card rounded-3xl border-rose-200 bg-rose-50/60 p-8 text-center">
          <ShieldAlert className="mx-auto mb-3 h-8 w-8 text-rose-600" />
          <h1 className="font-display text-lg font-bold text-rose-900">
            Platform Admin Access Required
          </h1>
          <p className="mt-2 text-sm text-rose-700">
            This administration console is strictly separate from restaurant staff roles.
          </p>
          <Link
            to="/"
            className="mt-4 inline-block rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white"
          >
            Return to Marketplace
          </Link>
        </div>
      </div>
    );
  }

  const runAction = async (
    app: RestaurantApplication,
    action: "approve" | "reject" | "suspend",
  ) => {
    const note = (notesById[app.id] ?? "").trim();
    if (action === "reject" && note.length < 3) {
      setError("Please enter a rejection reason (at least 3 characters) before rejecting.");
      return;
    }
    setBusyId(app.id);
    setError(null);
    setNotice(null);
    try {
      if (action === "approve") {
        await adminApproveApplication(app.id, note || undefined);
        setNotice(`Approved "${app.business_name}".`);
      } else if (action === "reject") {
        await adminRejectApplication(app.id, note);
        setNotice(`Rejected "${app.business_name}".`);
      } else {
        await adminSuspendApplication(app.id, note || undefined);
        setNotice(`Suspended "${app.business_name}".`);
      }
      setNotesById((prev) => ({ ...prev, [app.id]: "" }));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Action failed.");
    } finally {
      setBusyId(null);
    }
  };

  const navItems: WorkspaceNavItem[] = [
    { key: "analytics", label: "Platform Analytics", icon: <BarChart3 className="h-4 w-4" />, group: "Overview" },
    { key: "applications", label: "Applications", icon: <ClipboardCheck className="h-4 w-4" />, group: "Management" },
    { key: "restaurants", label: "Restaurants", icon: <Building2 className="h-4 w-4" />, group: "Management" },
    { key: "system", label: "System Health", icon: <Activity className="h-4 w-4" />, group: "System" },
  ];

  const titles: Record<AdminTab, { title: string; subtitle: string }> = {
    analytics: { title: "Platform Analytics", subtitle: "Cross-tenant restaurants, orders & payments" },
    applications: { title: "Restaurant Applications", subtitle: "Review, approve, reject & suspend onboarding" },
    restaurants: { title: "Active Restaurants", subtitle: "Approved businesses on the platform" },
    system: { title: "System Health", subtitle: "API & PostgreSQL readiness diagnostics" },
  };

  return (
    <WorkspaceShell
      brandLabel="Platform Admin"
      roleLabel="Platform Admin"
      title={titles[adminTab].title}
      subtitle={titles[adminTab].subtitle}
      navItems={navItems}
      activeKey={adminTab}
      onSelectKey={(k) => setAdminTab(k as AdminTab)}
      headerActions={
        adminTab === "applications" || adminTab === "restaurants" ? (
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:border-blue-300"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        ) : null
      }
    >
      <PageTransition key={adminTab}>
        {adminTab === "analytics" ? (
          <AdminAnalyticsSection />
        ) : adminTab === "system" ? (
          <SystemStatusCard />
        ) : (
          <div className="space-y-5">
            {adminTab === "applications" ? (
              <div className="flex flex-wrap gap-2">
                {FILTERS.map((item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() => setFilter(item)}
                    className={`rounded-full border px-4 py-1.5 text-xs font-semibold capitalize transition ${
                      filter === item
                        ? "border-blue-900 bg-blue-900 text-white"
                        : "border-[#E2E8F0] bg-white text-slate-600 hover:border-blue-300"
                    }`}
                  >
                    {item}
                  </button>
                ))}
              </div>
            ) : null}

            {error ? (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
                {error}
              </div>
            ) : null}
            {notice ? (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
                {notice}
              </div>
            ) : null}

            {loading ? (
              <div className="space-y-3">
                <Skeleton className="h-36 rounded-2xl" />
                <Skeleton className="h-36 rounded-2xl" />
              </div>
            ) : applications.length === 0 ? (
              <div className="rp-card rounded-2xl p-10 text-center text-sm text-slate-500">
                No restaurant records match this filter.
              </div>
            ) : (
              <div className="space-y-4">
                {applications.map((app) => (
                  <article key={app.id} className="rp-card space-y-4 rounded-2xl p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="font-display text-lg font-bold text-slate-900">
                            {app.business_name}
                          </h2>
                          <StatusBadge
                            label={app.status}
                            tone={STATUS_TONE[app.status]}
                            dot
                          />
                        </div>
                        <p className="mt-1 text-xs text-slate-500">
                          Applicant: <span className="font-medium text-slate-800">{app.applicant_full_name}</span> (
                          {app.applicant_email}) · Slug:{" "}
                          <code className="font-mono text-slate-700">{app.business_slug}</code>
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500">
                          Brand: <span className="text-slate-800">{app.brand_name}</span> · Branch:{" "}
                          <span className="text-slate-800">
                            {app.branch_name} ({app.branch_code})
                          </span>
                          {app.city ? ` · ${app.city}` : ""}
                        </p>
                      </div>
                      <span className="text-[11px] text-slate-400">
                        {new Date(app.created_at).toLocaleString()}
                      </span>
                    </div>

                    {app.notes ? (
                      <p className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs text-slate-700">
                        <span className="font-semibold text-slate-900">Applicant notes: </span>
                        {app.notes}
                      </p>
                    ) : null}

                    {app.review_notes ? (
                      <p className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-700">
                        <span className="font-semibold text-slate-900">Last review note: </span>
                        {app.review_notes}
                      </p>
                    ) : null}

                    <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                      <input
                        type="text"
                        placeholder="Optional approval note or required rejection reason..."
                        value={notesById[app.id] ?? ""}
                        onChange={(e) =>
                          setNotesById((prev) => ({ ...prev, [app.id]: e.target.value }))
                        }
                        className="rp-input min-w-[220px] flex-1 rounded-xl px-3 py-2 text-xs"
                      />
                      {app.status === "pending" || app.status === "suspended" ? (
                        <button
                          type="button"
                          disabled={busyId === app.id}
                          onClick={() => void runAction(app, "approve")}
                          className="rounded-full bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          {app.status === "suspended" ? "Reactivate" : "Approve"}
                        </button>
                      ) : null}
                      {app.status === "pending" ? (
                        <button
                          type="button"
                          disabled={busyId === app.id}
                          onClick={() => void runAction(app, "reject")}
                          className="rounded-full border border-rose-200 bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                        >
                          Reject
                        </button>
                      ) : null}
                      {app.status === "approved" ? (
                        <button
                          type="button"
                          disabled={busyId === app.id}
                          onClick={() => void runAction(app, "suspend")}
                          className="rounded-full border border-blue-200 bg-blue-50 px-4 py-2 text-xs font-semibold text-blue-800 hover:bg-blue-100 disabled:opacity-50"
                        >
                          Suspend
                        </button>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}
      </PageTransition>
    </WorkspaceShell>
  );
}
