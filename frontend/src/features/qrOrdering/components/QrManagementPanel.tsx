import { useCallback, useEffect, useMemo, useState } from "react";
import type { RestaurantRole } from "@/features/auth/types/auth";
import {
  closeStaffTableSession,
  fetchBranchTableSessions,
  fetchQrTables,
  generateTableQr,
  openStaffTableSession,
  revokeTableQr,
} from "@/features/qrOrdering/api/qrApi";
import type {
  QrTableOverviewItem,
  TableSessionRecord,
} from "@/features/qrOrdering/types/qrOrdering";
import { buildQrMatrix, qrMatrixToSvgPath } from "@/features/qrOrdering/utils/qrSvg";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

function QrSvgPreview({ url }: { url: string }) {
  const { path, size } = useMemo(() => qrMatrixToSvgPath(buildQrMatrix(url)), [url]);
  const pad = 2;
  const vb = `-${pad} -${pad} ${size + pad * 2} ${size + pad * 2}`;
  return (
    <svg
      viewBox={vb}
      className="h-28 w-28 rounded-lg bg-white p-1"
      shapeRendering="crispEdges"
      aria-label="Table QR code"
    >
      <path d={path} fill="#F8FAFC" />
    </svg>
  );
}

export function QrManagementPanel({
  tenantId,
  branchId,
  roles,
}: {
  tenantId: string;
  branchId: string;
  roles: Set<RestaurantRole>;
}) {
  const canManageQr = roles.has("owner") || roles.has("manager");
  const canOpenSession = roles.has("owner") || roles.has("manager") || roles.has("waiter");
  const canViewQrTables = canOpenSession;

  const [tables, setTables] = useState<QrTableOverviewItem[]>([]);
  const [sessions, setSessions] = useState<TableSessionRecord[]>([]);
  const [showClosed, setShowClosed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [tbls, sess] = await Promise.all([
        canViewQrTables ? fetchQrTables(tenantId, branchId) : Promise.resolve([]),
        fetchBranchTableSessions(tenantId, branchId, showClosed),
      ]);
      setTables(tbls);
      setSessions(sess);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load QR codes & sessions.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, showClosed, canViewQrTables]);

  useEffect(() => {
    void load();
  }, [load]);

  const wsState = useRealtimeSocket(`/ws/tenants/${tenantId}/branches/${branchId}/orders`, {
    onEvent: (msg) => {
      if (msg.event.startsWith("qr_") || msg.event.startsWith("floor_plan.")) {
        void load();
      }
    },
    onReconnect: () => void load(),
  });

  const handleGenerate = async (tableId: string, tableNumber: string) => {
    setBusyId(tableId);
    setError(null);
    setNotice(null);
    try {
      await generateTableQr(tenantId, branchId, tableId);
      setNotice(`Generated new QR code for Table ${tableNumber}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate QR code.");
    } finally {
      setBusyId(null);
    }
  };

  const handleRevoke = async (tableId: string, tableNumber: string) => {
    setBusyId(tableId);
    setError(null);
    setNotice(null);
    try {
      await revokeTableQr(tenantId, branchId, tableId);
      setNotice(`Revoked QR code for Table ${tableNumber}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to revoke QR code.");
    } finally {
      setBusyId(null);
    }
  };

  const handleOpenSession = async (tableId: string, tableNumber: string) => {
    setBusyId(tableId);
    setError(null);
    setNotice(null);
    try {
      await openStaffTableSession(tenantId, branchId, tableId);
      setNotice(`Opened table session for Table ${tableNumber}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to open session.");
    } finally {
      setBusyId(null);
    }
  };

  const handleCloseSession = async (sessionId: string, tableNumber: string) => {
    setBusyId(sessionId);
    setError(null);
    setNotice(null);
    try {
      await closeStaffTableSession(tenantId, branchId, sessionId);
      setNotice(`Closed table session for Table ${tableNumber}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to close session.");
    } finally {
      setBusyId(null);
    }
  };

  const copyUrl = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      setNotice("Copied QR link to clipboard.");
    } catch {
      setNotice(`QR URL: ${url}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Table QR Codes &amp; Sessions</h2>
          <p className="text-xs text-slate-500">
            Generate revocable QR codes for dine-in ordering and manage active table sessions.
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
            wsState === "connected"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-amber-200 bg-blue-50 text-blue-800"
          }`}
        >
          {wsState === "connected" ? "Live" : "REST"}
        </span>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}

      {/* Table QR Grid (hidden for Cashier who has session-only access) */}
      {canViewQrTables ? (
        <section className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Dining Tables ({tables.length})</h3>
        {loading ? (
          <p className="text-xs text-slate-500">Loading tables...</p>
        ) : tables.length === 0 ? (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-center text-xs text-slate-500">
            Publish a floor plan with dining tables to generate QR codes.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {tables.map((t) => {
              const scanUrl = t.active_qr
                ? `${window.location.origin}${t.active_qr.scan_path}`
                : null;
              return (
                <article
                  key={t.table_id}
                  className="flex flex-col gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-bold text-slate-900">Table {t.table_number}</p>
                      <p className="text-slate-500">
                        {t.floor_name}
                        {t.section_name ? ` / ${t.section_name}` : ""} · {t.capacity} seats
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] ${
                        t.open_session
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-[#CBD5E1] bg-slate-100 text-slate-500"
                      }`}
                    >
                      {t.open_session ? "Session Open" : "Idle"}
                    </span>
                  </div>

                  {scanUrl && t.active_qr ? (
                    <div className="flex items-center gap-3">
                      <QrSvgPreview url={scanUrl} />
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <p className="truncate font-mono text-[10px] text-slate-500">{scanUrl}</p>
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => void copyUrl(scanUrl)}
                            className="rounded border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[10px] text-slate-800"
                          >
                            Copy URL
                          </button>
                          <Link
                            to={t.active_qr.scan_path}
                            className="rounded border border-amber-200 bg-blue-50 px-2 py-1 text-[10px] text-blue-900"
                          >
                            Open Menu
                          </Link>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-3 text-center text-slate-500">
                      No active QR code
                    </p>
                  )}

                  <div className="flex flex-wrap gap-1.5 border-t border-[#E2E8F0] pt-2">
                    {canManageQr ? (
                      <>
                        <button
                          type="button"
                          disabled={busyId === t.table_id}
                          onClick={() => void handleGenerate(t.table_id, t.table_number)}
                          className="rounded-lg bg-blue-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-950 disabled:opacity-50"
                        >
                          {t.active_qr ? "Regenerate QR" : "Generate QR"}
                        </button>
                        {t.active_qr ? (
                          <button
                            type="button"
                            disabled={busyId === t.table_id}
                            onClick={() => void handleRevoke(t.table_id, t.table_number)}
                            className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] text-rose-700"
                          >
                            Revoke
                          </button>
                        ) : null}
                      </>
                    ) : null}
                    {canOpenSession && !t.open_session ? (
                      <button
                        type="button"
                        disabled={busyId === t.table_id}
                        onClick={() => void handleOpenSession(t.table_id, t.table_number)}
                        className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] text-emerald-800"
                      >
                        Open Session
                      </button>
                    ) : null}
                    {t.open_session ? (
                      <button
                        type="button"
                        disabled={busyId === t.open_session.id}
                        onClick={() =>
                          void handleCloseSession(t.open_session!.id, t.table_number)
                        }
                        className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800"
                      >
                        Close Session ({t.open_session.order_count})
                      </button>
                    ) : null}
                  </div>
                </article>
              );
            })}
          </div>
        )}
        </section>
      ) : null}

      {/* Active Sessions Table */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Table Sessions ({sessions.length})</h3>
          <label className="flex items-center gap-1.5 text-xs text-slate-500">
            <input
              type="checkbox"
              checked={showClosed}
              onChange={(e) => setShowClosed(e.target.checked)}
              className="accent-amber-500"
            />
            Include closed
          </label>
        </div>

        {sessions.length === 0 ? (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 text-center text-xs text-slate-500">
            No table sessions found.
          </div>
        ) : (
          <div className="space-y-2">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3.5 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">Table {s.table_number_snapshot}</span>
                  <span
                    className={`ml-2 rounded-full border px-2 py-0.5 text-[10px] capitalize ${
                      s.status === "open"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : "border-[#CBD5E1] bg-slate-100 text-slate-500"
                    }`}
                  >
                    {s.status}
                  </span>
                  <p className="mt-0.5 text-slate-500">
                    {s.order_count} order(s) · Total ₹{Number(s.total_amount).toFixed(2)} · Opened{" "}
                    {new Date(s.opened_at).toLocaleTimeString()}
                  </p>
                </div>
                {s.status === "open" ? (
                  <button
                    type="button"
                    disabled={busyId === s.id}
                    onClick={() => void handleCloseSession(s.id, s.table_number_snapshot)}
                    className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
                  >
                    Close Session
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
