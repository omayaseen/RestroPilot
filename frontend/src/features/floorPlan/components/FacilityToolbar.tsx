import type { FacilityType, TableShape } from "@/features/floorPlan/types/floorPlan";

interface FacilityToolbarProps {
  onAddTable: (shape: TableShape) => void;
  onAddSection: () => void;
  onAddElement: (type: FacilityType) => void;
  onUndo: () => void;
  onRedo: () => void;
  canUndo: boolean;
  canRedo: boolean;
  zoom: number;
  onZoomChange: (zoom: number) => void;
  showGrid: boolean;
  onToggleGrid: () => void;
  snapToGrid: boolean;
  onToggleSnap: () => void;
  selectionCount: number;
  onDeleteSelected: () => void;
}

const TABLE_BUTTONS: Array<{ shape: TableShape; label: string }> = [
  { shape: "round", label: "Round" },
  { shape: "square", label: "Square" },
  { shape: "rectangle", label: "Rect" },
  { shape: "oval", label: "Oval" },
  { shape: "custom", label: "Custom" },
];

const FACILITY_BUTTONS: Array<{ type: FacilityType; label: string }> = [
  { type: "wall", label: "Wall" },
  { type: "door", label: "Door" },
  { type: "window", label: "Window" },
  { type: "partition", label: "Partition" },
  { type: "kitchen", label: "Kitchen" },
  { type: "reception", label: "Reception" },
  { type: "counter", label: "Counter" },
  { type: "bar", label: "Bar" },
  { type: "restroom", label: "Restroom" },
];

export function FacilityToolbar({
  onAddTable,
  onAddSection,
  onAddElement,
  onUndo,
  onRedo,
  canUndo,
  canRedo,
  zoom,
  onZoomChange,
  showGrid,
  onToggleGrid,
  snapToGrid,
  onToggleSnap,
  selectionCount,
  onDeleteSelected,
}: FacilityToolbarProps) {
  return (
    <div className="space-y-2 rounded-xl border border-[#E2E8F0] bg-white p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Tables
          </span>
          {TABLE_BUTTONS.map((btn) => (
            <button
              key={btn.shape}
              type="button"
              onClick={() => onAddTable(btn.shape)}
              className="rounded-lg border border-amber-200 bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-900 hover:bg-blue-100"
            >
              + {btn.label}
            </button>
          ))}
          <button
            type="button"
            onClick={onAddSection}
            className="ml-2 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-[11px] font-medium text-sky-800 hover:bg-sky-100"
          >
            + Dining Section
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={!canUndo}
            onClick={onUndo}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800 disabled:opacity-40"
          >
            Undo
          </button>
          <button
            type="button"
            disabled={!canRedo}
            onClick={onRedo}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800 disabled:opacity-40"
          >
            Redo
          </button>
          <span className="mx-1 h-4 w-px bg-slate-200" />
          <button
            type="button"
            onClick={() => onZoomChange(Math.max(0.4, Number((zoom - 0.1).toFixed(2))))}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[11px] text-slate-800"
          >
            -
          </button>
          <span className="w-11 text-center text-[11px] font-medium text-slate-700">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => onZoomChange(Math.min(2.0, Number((zoom + 0.1).toFixed(2))))}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[11px] text-slate-800"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(1)}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2 py-1 text-[11px] text-slate-700"
          >
            Reset
          </button>
          <span className="mx-1 h-4 w-px bg-slate-200" />
          <button
            type="button"
            onClick={onToggleGrid}
            className={`rounded-lg border px-2 py-1 text-[11px] ${
              showGrid
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-[#CBD5E1] bg-slate-100 text-slate-500"
            }`}
          >
            Grid
          </button>
          <button
            type="button"
            onClick={onToggleSnap}
            className={`rounded-lg border px-2 py-1 text-[11px] ${
              snapToGrid
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-[#CBD5E1] bg-slate-100 text-slate-500"
            }`}
          >
            Snap
          </button>
          {selectionCount > 0 ? (
            <button
              type="button"
              onClick={onDeleteSelected}
              className="ml-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-500/25"
            >
              Delete ({selectionCount})
            </button>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 border-t border-[#E2E8F0] pt-2">
        <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
          Facilities
        </span>
        {FACILITY_BUTTONS.map((btn) => (
          <button
            key={btn.type}
            type="button"
            onClick={() => onAddElement(btn.type)}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100/90 px-2.5 py-1 text-[11px] text-slate-800 hover:border-slate-500 hover:bg-slate-200"
          >
            + {btn.label}
          </button>
        ))}
      </div>
    </div>
  );
}
