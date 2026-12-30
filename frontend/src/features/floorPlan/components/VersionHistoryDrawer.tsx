import type { FloorPlanVersionSummary } from "@/features/floorPlan/types/floorPlan";

interface VersionHistoryDrawerProps {
  open: boolean;
  onClose: () => void;
  versions: FloorPlanVersionSummary[];
  activeDraftId: string | null;
  busy: boolean;
  onOpenDraft: (versionId: string) => void;
  onRestore: (versionId: string, publishImmediately: boolean) => void;
}

const STATUS_BADGE: Record<string, string> = {
  published: "border-emerald-200 bg-emerald-50 text-emerald-700",
  draft: "border-amber-200 bg-blue-50 text-blue-900",
  archived: "border-[#CBD5E1] bg-slate-100 text-slate-700",
};

export function VersionHistoryDrawer({
  open,
  onClose,
  versions,
  activeDraftId,
  busy,
  onOpenDraft,
  onRestore,
}: VersionHistoryDrawerProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-md flex-col border-l border-[#E2E8F0] bg-[#F8FAFC] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Version History</h2>
            <p className="text-xs text-slate-500">
              Open a draft or restore any earlier layout snapshot safely.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-xs text-slate-800 hover:bg-slate-200"
          >
            Close
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {versions.length === 0 ? (
            <p className="rounded-xl border border-[#E2E8F0] bg-white p-4 text-center text-xs text-slate-500">
              No saved versions yet.
            </p>
          ) : (
            versions.map((v) => (
              <div
                key={v.id}
                className={`rounded-xl border p-3.5 text-xs ${
                  v.id === activeDraftId
                    ? "border-amber-500/50 bg-blue-900/5"
                    : "border-[#E2E8F0] bg-white"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-slate-900">
                        v{v.version_number}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${STATUS_BADGE[v.status] ?? STATUS_BADGE.archived}`}
                      >
                        {v.is_active_published ? "Live Published" : v.status}
                      </span>
                    </div>
                    {v.title ? <p className="mt-1 font-medium text-slate-800">{v.title}</p> : null}
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {v.floor_count} floor{v.floor_count === 1 ? "" : "s"} · {v.table_count} table
                      {v.table_count === 1 ? "" : "s"} · rev {v.edit_revision}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      Updated {new Date(v.updated_at).toLocaleString()}
                    </p>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  {v.status === "draft" ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onOpenDraft(v.id)}
                      className="rounded-lg bg-blue-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-950 disabled:opacity-50"
                    >
                      {v.id === activeDraftId ? "Editing" : "Open Draft"}
                    </button>
                  ) : null}
                  {!v.is_active_published ? (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onRestore(v.id, false)}
                        className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800 hover:bg-slate-200 disabled:opacity-50"
                      >
                        Load as Draft
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onRestore(v.id, true)}
                        className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 hover:bg-emerald-500/25 disabled:opacity-50"
                      >
                        Restore &amp; Publish
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
