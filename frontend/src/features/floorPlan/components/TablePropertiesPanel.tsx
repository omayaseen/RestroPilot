import type {
  SnapshotSection,
  SnapshotTable,
  TableShape,
} from "@/features/floorPlan/types/floorPlan";

interface TablePropertiesPanelProps {
  table: SnapshotTable;
  sectionsOnFloor: SnapshotSection[];
  onChange: (patch: Partial<SnapshotTable>) => void;
  onDelete: () => void;
}

const SHAPES: TableShape[] = ["round", "square", "rectangle", "oval", "custom"];

export function TablePropertiesPanel({
  table,
  sectionsOnFloor,
  onChange,
  onDelete,
}: TablePropertiesPanelProps) {
  return (
    <div className="space-y-3 rounded-xl border border-[#E2E8F0] bg-white/75 p-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">Table Properties</h3>
        <button
          type="button"
          onClick={onDelete}
          className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] text-rose-700 hover:bg-rose-100"
        >
          Remove
        </button>
      </div>

      <label className="block space-y-1">
        <span className="text-slate-500">Table Number / Label</span>
        <input
          type="text"
          value={table.table_number}
          onChange={(e) => onChange({ table_number: e.target.value })}
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900 focus:border-blue-800 focus:outline-none"
        />
      </label>

      <div className="grid grid-cols-2 gap-2">
        <label className="block space-y-1">
          <span className="text-slate-500">Seats</span>
          <input
            type="number"
            min={1}
            max={50}
            value={table.capacity}
            onChange={(e) =>
              onChange({ capacity: Math.max(1, Math.min(50, Number(e.target.value) || 1)) })
            }
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900"
          />
        </label>

        <label className="block space-y-1">
          <span className="text-slate-500">Shape</span>
          <select
            value={table.shape}
            onChange={(e) => onChange({ shape: e.target.value as TableShape })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-slate-900"
          >
            {SHAPES.map((s) => (
              <option key={s} value={s} className="capitalize">
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>

      <label className="block space-y-1">
        <span className="text-slate-500">Dining Section</span>
        <select
          value={table.section_id ?? ""}
          onChange={(e) => onChange({ section_id: e.target.value || null })}
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-slate-900"
        >
          <option value="">None</option>
          {sectionsOnFloor.map((sec) => (
            <option key={sec.id} value={sec.id}>
              {sec.name}
            </option>
          ))}
        </select>
      </label>

      <div className="grid grid-cols-2 gap-2">
        <label className="block space-y-1">
          <span className="text-slate-500">X</span>
          <input
            type="number"
            value={Math.round(table.pos_x)}
            onChange={(e) => onChange({ pos_x: Number(e.target.value) || 0 })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Y</span>
          <input
            type="number"
            value={Math.round(table.pos_y)}
            onChange={(e) => onChange({ pos_y: Number(e.target.value) || 0 })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Width</span>
          <input
            type="number"
            min={20}
            max={1000}
            value={Math.round(table.width)}
            onChange={(e) =>
              onChange({ width: Math.max(20, Math.min(1000, Number(e.target.value) || 80)) })
            }
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Height</span>
          <input
            type="number"
            min={20}
            max={1000}
            value={Math.round(table.height)}
            onChange={(e) =>
              onChange({ height: Math.max(20, Math.min(1000, Number(e.target.value) || 80)) })
            }
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
      </div>

      <label className="block space-y-1">
        <div className="flex justify-between">
          <span className="text-slate-500">Rotation</span>
          <span className="text-slate-800">{Math.round(table.rotation)}°</span>
        </div>
        <input
          type="range"
          min={-180}
          max={180}
          step={5}
          value={table.rotation}
          onChange={(e) => onChange({ rotation: Number(e.target.value) })}
          className="w-full accent-amber-500"
        />
      </label>

      <label className="block space-y-1">
        <span className="text-slate-500">Description</span>
        <textarea
          rows={2}
          value={table.description ?? ""}
          onChange={(e) => onChange({ description: e.target.value || null })}
          placeholder="Window booth, wheelchair accessible..."
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-slate-900"
        />
      </label>

      <label className="flex items-center gap-2 text-slate-700">
        <input
          type="checkbox"
          checked={table.is_active}
          onChange={(e) => onChange({ is_active: e.target.checked })}
          className="accent-amber-500"
        />
        Active for service
      </label>
    </div>
  );
}
