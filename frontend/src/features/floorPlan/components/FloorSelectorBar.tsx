import { useState } from "react";
import type { SnapshotFloor } from "@/features/floorPlan/types/floorPlan";

interface FloorSelectorBarProps {
  floors: SnapshotFloor[];
  activeFloorId: string | null;
  onSelectFloor: (floorId: string) => void;
  editable?: boolean;
  onAddFloor?: (name: string) => void;
  onUpdateFloor?: (floorId: string, patch: Partial<SnapshotFloor>) => void;
  onArchiveFloor?: (floorId: string) => void;
}

export function FloorSelectorBar({
  floors,
  activeFloorId,
  onSelectFloor,
  editable = false,
  onAddFloor,
  onUpdateFloor,
  onArchiveFloor,
}: FloorSelectorBarProps) {
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [editingSettings, setEditingSettings] = useState(false);

  const activeFloor = floors.find((f) => f.id === activeFloorId) ?? null;

  const handleCreate = () => {
    const trimmed = newName.trim();
    if (!trimmed || !onAddFloor) return;
    onAddFloor(trimmed);
    setNewName("");
    setAdding(false);
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          Floors
        </span>
        {floors.map((floor) => {
          const active = floor.id === activeFloorId;
          return (
            <button
              key={floor.id}
              type="button"
              onClick={() => onSelectFloor(floor.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-blue-900 text-white"
                  : "border border-[#CBD5E1] bg-slate-100 text-slate-800 hover:bg-slate-200"
              }`}
            >
              {floor.name}
            </button>
          );
        })}

        {editable && onAddFloor ? (
          adding ? (
            <div className="flex items-center gap-1">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Rooftop"
                className="w-32 rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-xs text-slate-900 focus:border-blue-800 focus:outline-none"
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleCreate();
                  if (e.key === "Escape") setAdding(false);
                }}
                autoFocus
              />
              <button
                type="button"
                onClick={handleCreate}
                className="rounded-lg bg-blue-900 px-2 py-1 text-[11px] font-semibold text-white"
              >
                Add
              </button>
              <button
                type="button"
                onClick={() => setAdding(false)}
                className="rounded-lg border border-[#CBD5E1] px-2 py-1 text-[11px] text-slate-700"
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setAdding(true)}
              className="rounded-lg border border-dashed border-[#CBD5E1] px-2.5 py-1.5 text-xs text-slate-700 hover:border-blue-700 hover:text-blue-900"
            >
              + Add Floor
            </button>
          )
        ) : null}
      </div>

      {editable && activeFloor && onUpdateFloor ? (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEditingSettings((v) => !v)}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800 hover:bg-slate-200"
          >
            {editingSettings ? "Hide Floor Settings" : "Floor Settings"}
          </button>
          {editingSettings ? (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label className="flex items-center gap-1 text-slate-500">
                Name
                <input
                  type="text"
                  value={activeFloor.name}
                  onChange={(e) => onUpdateFloor(activeFloor.id, { name: e.target.value })}
                  className="w-28 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-0.5 text-xs text-slate-900"
                />
              </label>
              <label className="flex items-center gap-1 text-slate-500">
                W
                <input
                  type="number"
                  min={400}
                  max={5000}
                  step={50}
                  value={activeFloor.width}
                  onChange={(e) =>
                    onUpdateFloor(activeFloor.id, {
                      width: Math.max(400, Math.min(5000, Number(e.target.value) || 1200)),
                    })
                  }
                  className="w-20 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-1.5 py-0.5 text-xs text-slate-900"
                />
              </label>
              <label className="flex items-center gap-1 text-slate-500">
                H
                <input
                  type="number"
                  min={300}
                  max={5000}
                  step={50}
                  value={activeFloor.height}
                  onChange={(e) =>
                    onUpdateFloor(activeFloor.id, {
                      height: Math.max(300, Math.min(5000, Number(e.target.value) || 800)),
                    })
                  }
                  className="w-20 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-1.5 py-0.5 text-xs text-slate-900"
                />
              </label>
              {floors.length > 1 && onArchiveFloor ? (
                <button
                  type="button"
                  onClick={() => onArchiveFloor(activeFloor.id)}
                  className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] text-rose-700 hover:bg-rose-100"
                >
                  Remove Floor
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
