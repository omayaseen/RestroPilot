import { useCallback, useEffect, useState } from "react";
import { fetchSystemHealth } from "@/features/system/api/healthApi";
import type { HealthResponse } from "@/features/system/types/health";
import { ApiError } from "@/lib/apiClient";

type LoadState = "loading" | "ready" | "error";

export function SystemStatusCard() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const checkHealth = useCallback(async () => {
    setState("loading");
    setErrorMessage(null);
    try {
      const data = await fetchSystemHealth();
      setHealth(data);
      setState("ready");
    } catch (err) {
      setHealth(null);
      setState("error");
      setErrorMessage(
        err instanceof ApiError
          ? `${err.message} (${err.code})`
          : "Unable to reach the RestroPilot backend API.",
      );
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const isHealthy = state === "ready" && health?.status === "ok";
  const isDegraded = state === "ready" && health?.status === "degraded";

  const statusBadgeClasses = isHealthy
    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
    : isDegraded
      ? "border-amber-200 bg-blue-50 text-blue-800"
      : state === "error"
        ? "border-rose-200 bg-rose-50 text-rose-700"
        : "border-[#CBD5E1] bg-slate-100 text-slate-700";

  const statusLabel = isHealthy
    ? "Operational"
    : isDegraded
      ? "Degraded"
      : state === "error"
        ? "Unreachable"
        : "Checking...";

  return (
    <section className="rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Platform Health</h2>
          <p className="text-sm text-slate-500">
            Live connectivity check between React frontend, FastAPI backend, and PostgreSQL.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${statusBadgeClasses}`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                isHealthy
                  ? "bg-emerald-400"
                  : isDegraded
                    ? "bg-amber-400"
                    : state === "error"
                      ? "bg-rose-400"
                      : "animate-pulse bg-slate-400"
              }`}
            />
            {statusLabel}
          </span>
          <button
            type="button"
            onClick={() => void checkHealth()}
            disabled={state === "loading"}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-800 transition hover:border-[#CBD5E1] hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {state === "loading" ? "Checking..." : "Refresh"}
          </button>
        </div>
      </div>

      {state === "error" && errorMessage ? (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          <p className="font-medium">Backend API unreachable</p>
          <p className="mt-1 text-rose-700/90">{errorMessage}</p>
        </div>
      ) : null}

      {health ? (
        <dl className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <dt className="text-xs uppercase tracking-wider text-slate-500">API Service</dt>
            <dd className="mt-1 text-sm font-medium text-slate-900">{health.service}</dd>
            <dd className="mt-0.5 text-xs text-slate-500">
              v{health.version} ({health.environment})
            </dd>
          </div>

          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <dt className="text-xs uppercase tracking-wider text-slate-500">PostgreSQL</dt>
            <dd
              className={`mt-1 text-sm font-medium ${
                health.database.status === "healthy" ? "text-emerald-700" : "text-rose-700"
              }`}
            >
              {health.database.status === "healthy" ? "Connected" : "Unavailable"}
            </dd>
            <dd className="mt-0.5 text-xs text-slate-500">
              {health.database.latency_ms !== null
                ? `${health.database.latency_ms} ms round-trip`
                : health.database.error || "No latency data"}
            </dd>
          </div>

          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <dt className="text-xs uppercase tracking-wider text-slate-500">Endpoint</dt>
            <dd className="mt-1 font-mono text-sm text-slate-800">GET /api/v1/health</dd>
            <dd className="mt-0.5 text-xs text-slate-500">REST JSON contract</dd>
          </div>

          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <dt className="text-xs uppercase tracking-wider text-slate-500">Last Verified</dt>
            <dd className="mt-1 text-sm font-medium text-slate-800">
              {new Date(health.timestamp).toLocaleTimeString()}
            </dd>
            <dd className="mt-0.5 text-xs text-slate-500">UTC server clock</dd>
          </div>
        </dl>
      ) : null}
    </section>
  );
}
