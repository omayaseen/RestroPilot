import {
  FACILITY_TYPE_LABELS,
  SECTION_TYPE_LABELS,
  type DiningSectionType,
  type FacilityType,
  type SnapshotElement,
  type SnapshotSection,
} from "@/features/floorPlan/types/floorPlan";

type SectionPropertiesPanelProps =
  | {
      kind: "section";
      section: SnapshotSection;
      onChange: (patch: Partial<SnapshotSection>) => void;
      onDelete: () => void;
    }
  | {
      kind: "element";
      element: SnapshotElement;
      onChange: (patch: Partial<SnapshotElement>) => void;
      onDelete: () => void;
    };

const SECTION_TYPES = Object.keys(SECTION_TYPE_LABELS) as DiningSectionType[];
const FACILITY_TYPES = Object.keys(FACILITY_TYPE_LABELS) as FacilityType[];

export function SectionPropertiesPanel(props: SectionPropertiesPanelProps) {
  if (props.kind === "section") {
    const { section, onChange, onDelete } = props;
    const fillColor =
      typeof section.visual_props.fill_color === "string"
        ? section.visual_props.fill_color
        : "#0ea5e9";

    return (
      <div className="space-y-3 rounded-xl border border-[#E2E8F0] bg-white/75 p-4 text-xs">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Dining Section</h3>
          <button
            type="button"
            onClick={onDelete}
            className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] text-rose-700 hover:bg-rose-100"
          >
            Remove
          </button>
        </div>

        <label className="block space-y-1">
          <span className="text-slate-500">Section Name</span>
          <input
            type="text"
            value={section.name}
            onChange={(e) => onChange({ name: e.target.value })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900"
          />
        </label>

        <label className="block space-y-1">
          <span className="text-slate-500">Type</span>
          <select
            value={section.section_type}
            onChange={(e) => onChange({ section_type: e.target.value as DiningSectionType })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-slate-900"
          >
            {SECTION_TYPES.map((t) => (
              <option key={t} value={t}>
                {SECTION_TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-2">
          <label className="block space-y-1">
            <span className="text-slate-500">X</span>
            <input
              type="number"
              value={Math.round(section.pos_x)}
              onChange={(e) => onChange({ pos_x: Number(e.target.value) || 0 })}
              className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-slate-500">Y</span>
            <input
              type="number"
              value={Math.round(section.pos_y)}
              onChange={(e) => onChange({ pos_y: Number(e.target.value) || 0 })}
              className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-slate-500">Width</span>
            <input
              type="number"
              min={40}
              max={5000}
              value={Math.round(section.width)}
              onChange={(e) =>
                onChange({ width: Math.max(40, Math.min(5000, Number(e.target.value) || 260)) })
              }
              className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-slate-500">Height</span>
            <input
              type="number"
              min={40}
              max={5000}
              value={Math.round(section.height)}
              onChange={(e) =>
                onChange({ height: Math.max(40, Math.min(5000, Number(e.target.value) || 200)) })
              }
              className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
            />
          </label>
        </div>

        <label className="flex items-center justify-between text-slate-500">
          <span>Tint Color</span>
          <input
            type="color"
            value={fillColor}
            onChange={(e) =>
              onChange({ visual_props: { ...section.visual_props, fill_color: e.target.value } })
            }
            className="h-7 w-12 cursor-pointer rounded border border-[#CBD5E1] bg-[#F8FAFC]"
          />
        </label>
      </div>
    );
  }

  const { element, onChange, onDelete } = props;
  return (
    <div className="space-y-3 rounded-xl border border-[#E2E8F0] bg-white/75 p-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">Facility Element</h3>
        <button
          type="button"
          onClick={onDelete}
          className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] text-rose-700 hover:bg-rose-100"
        >
          Remove
        </button>
      </div>

      <label className="block space-y-1">
        <span className="text-slate-500">Element Type</span>
        <select
          value={element.element_type}
          onChange={(e) => onChange({ element_type: e.target.value as FacilityType })}
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 text-slate-900"
        >
          {FACILITY_TYPES.map((t) => (
            <option key={t} value={t}>
              {FACILITY_TYPE_LABELS[t]}
            </option>
          ))}
        </select>
      </label>

      <label className="block space-y-1">
        <span className="text-slate-500">Label</span>
        <input
          type="text"
          value={element.label ?? ""}
          onChange={(e) => onChange({ label: e.target.value || null })}
          placeholder={FACILITY_TYPE_LABELS[element.element_type]}
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1.5 text-slate-900"
        />
      </label>

      <div className="grid grid-cols-2 gap-2">
        <label className="block space-y-1">
          <span className="text-slate-500">X</span>
          <input
            type="number"
            value={Math.round(element.pos_x)}
            onChange={(e) => onChange({ pos_x: Number(e.target.value) || 0 })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Y</span>
          <input
            type="number"
            value={Math.round(element.pos_y)}
            onChange={(e) => onChange({ pos_y: Number(e.target.value) || 0 })}
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Width</span>
          <input
            type="number"
            min={4}
            max={5000}
            value={Math.round(element.width)}
            onChange={(e) =>
              onChange({ width: Math.max(4, Math.min(5000, Number(e.target.value) || 40)) })
            }
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-500">Height</span>
          <input
            type="number"
            min={4}
            max={5000}
            value={Math.round(element.height)}
            onChange={(e) =>
              onChange({ height: Math.max(4, Math.min(5000, Number(e.target.value) || 20)) })
            }
            className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 text-slate-900"
          />
        </label>
      </div>

      <label className="block space-y-1">
        <div className="flex justify-between">
          <span className="text-slate-500">Rotation</span>
          <span className="text-slate-800">{Math.round(element.rotation)}°</span>
        </div>
        <input
          type="range"
          min={-180}
          max={180}
          step={5}
          value={element.rotation}
          onChange={(e) => onChange({ rotation: Number(e.target.value) })}
          className="w-full accent-amber-500"
        />
      </label>
    </div>
  );
}
