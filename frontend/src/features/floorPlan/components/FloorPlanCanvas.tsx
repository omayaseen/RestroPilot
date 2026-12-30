import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import {
  FACILITY_TYPE_LABELS,
  LIVE_STATUS_META,
  type CanvasSelectionItem,
  type CanvasSelectionKind,
  type LiveTableStateResponse,
  type SnapshotElement,
  type SnapshotFloor,
  type SnapshotSection,
  type SnapshotTable,
} from "@/features/floorPlan/types/floorPlan";

interface FloorPlanCanvasProps {
  floor: SnapshotFloor;
  sections: SnapshotSection[];
  tables: SnapshotTable[];
  elements: SnapshotElement[];
  mode: "edit" | "preview" | "live";
  zoom: number;
  showGrid?: boolean;
  snapToGrid?: boolean;
  gridSize?: number;
  selection?: CanvasSelectionItem[];
  onSelectionChange?: (items: CanvasSelectionItem[]) => void;
  onMoveItems?: (
    updates: Array<{ kind: CanvasSelectionKind; id: string; pos_x: number; pos_y: number }>,
  ) => void;
  onResizeItem?: (
    kind: CanvasSelectionKind,
    id: string,
    patch: { width: number; height: number },
  ) => void;
  onRotateItem?: (kind: CanvasSelectionKind, id: string, rotation: number) => void;
  onDragCommit?: () => void;
  liveTablesById?: Map<string, LiveTableStateResponse>;
  selectedLiveTableId?: string | null;
  onSelectLiveTable?: (tableId: string) => void;
}

type DragState =
  | {
      kind: "pan";
      startX: number;
      startY: number;
      origPanX: number;
      origPanY: number;
    }
  | {
      kind: "move";
      startSvgX: number;
      startSvgY: number;
      items: Array<{
        kind: CanvasSelectionKind;
        id: string;
        origX: number;
        origY: number;
        w: number;
        h: number;
      }>;
    }
  | {
      kind: "resize";
      itemKind: CanvasSelectionKind;
      id: string;
      startSvgX: number;
      startSvgY: number;
      origW: number;
      origH: number;
    }
  | {
      kind: "rotate";
      itemKind: CanvasSelectionKind;
      id: string;
      cx: number;
      cy: number;
    };

function chairPositions(table: SnapshotTable): Array<{ x: number; y: number }> {
  const count = Math.min(table.capacity, 16);
  const pts: Array<{ x: number; y: number }> = [];
  const hw = table.width / 2;
  const hh = table.height / 2;

  if (table.shape === "round" || table.shape === "oval") {
    const rx = hw + 10;
    const ry = hh + 10;
    for (let i = 0; i < count; i += 1) {
      const angle = (Math.PI * 2 * i) / count - Math.PI / 2;
      pts.push({ x: Math.cos(angle) * rx, y: Math.sin(angle) * ry });
    }
    return pts;
  }

  // Distribute along top/bottom first, then left/right
  const perLong = Math.ceil(count / 2);
  const topCount = Math.min(perLong, count);
  const bottomCount = Math.max(0, Math.min(count - topCount, perLong));
  const rem = count - topCount - bottomCount;
  const leftCount = Math.ceil(rem / 2);
  const rightCount = rem - leftCount;

  for (let i = 0; i < topCount; i += 1) {
    const t = (i + 1) / (topCount + 1);
    pts.push({ x: -hw + table.width * t, y: -hh - 10 });
  }
  for (let i = 0; i < bottomCount; i += 1) {
    const t = (i + 1) / (bottomCount + 1);
    pts.push({ x: -hw + table.width * t, y: hh + 10 });
  }
  for (let i = 0; i < leftCount; i += 1) {
    const t = (i + 1) / (leftCount + 1);
    pts.push({ x: -hw - 10, y: -hh + table.height * t });
  }
  for (let i = 0; i < rightCount; i += 1) {
    const t = (i + 1) / (rightCount + 1);
    pts.push({ x: hw + 10, y: -hh + table.height * t });
  }
  return pts;
}

function elementFill(type: SnapshotElement["element_type"]): {
  fill: string;
  stroke: string;
  text: string;
} {
  switch (type) {
    case "wall":
    case "partition":
      return { fill: "#CBD5E1", stroke: "#64748b", text: "#44403C" };
    case "door":
      return { fill: "#78350f", stroke: "#f59e0b", text: "#fde68a" };
    case "window":
      return { fill: "#0c4a6e", stroke: "#38bdf8", text: "#bae6fd" };
    case "kitchen":
      return { fill: "#451a03", stroke: "#fb923c", text: "#fed7aa" };
    case "bar":
    case "counter":
      return { fill: "#3b0764", stroke: "#c084fc", text: "#e9d5ff" };
    case "reception":
      return { fill: "#064e3b", stroke: "#34d399", text: "#a7f3d0" };
    case "restroom":
      return { fill: "#1e3a5f", stroke: "#60a5fa", text: "#bfdbfe" };
    default:
      return { fill: "#E2E8F0", stroke: "#475569", text: "#cbd5e1" };
  }
}

export function FloorPlanCanvas({
  floor,
  sections,
  tables,
  elements,
  mode,
  zoom,
  showGrid = true,
  snapToGrid = true,
  gridSize = 20,
  selection = [],
  onSelectionChange,
  onMoveItems,
  onResizeItem,
  onRotateItem,
  onDragCommit,
  liveTablesById,
  selectedLiveTableId,
  onSelectLiveTable,
}: FloorPlanCanvasProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [drag, setDrag] = useState<DragState | null>(null);
  const [guides, setGuides] = useState<{ x: number | null; y: number | null }>({
    x: null,
    y: null,
  });

  const editable = mode === "edit";

  const isSelected = (kind: CanvasSelectionKind, id: string) =>
    selection.some((s) => s.kind === kind && s.id === id);

  const clientToSvg = (clientX: number, clientY: number) => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    return {
      x: (clientX - rect.left - pan.x) / zoom,
      y: (clientY - rect.top - pan.y) / zoom,
    };
  };

  const snap = (val: number) => (snapToGrid ? Math.round(val / gridSize) * gridSize : val);

  const handleBackgroundPointerDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (e.target !== svgRef.current && (e.target as Element).getAttribute("data-canvas-bg") !== "1") {
      return;
    }
    if (editable && onSelectionChange && !e.shiftKey) {
      onSelectionChange([]);
    }
    setDrag({
      kind: "pan",
      startX: e.clientX,
      startY: e.clientY,
      origPanX: pan.x,
      origPanY: pan.y,
    });
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const findItemBox = (kind: CanvasSelectionKind, id: string) => {
    if (kind === "table") {
      const t = tables.find((x) => x.id === id);
      return t ? { x: t.pos_x, y: t.pos_y, w: t.width, h: t.height } : null;
    }
    if (kind === "section") {
      const s = sections.find((x) => x.id === id);
      return s ? { x: s.pos_x, y: s.pos_y, w: s.width, h: s.height } : null;
    }
    const el = elements.find((x) => x.id === id);
    return el ? { x: el.pos_x, y: el.pos_y, w: el.width, h: el.height } : null;
  };

  const startMove = (e: ReactPointerEvent, kind: CanvasSelectionKind, id: string) => {
    e.stopPropagation();
    if (!editable) return;

    let nextSelection = selection;
    if (e.shiftKey) {
      nextSelection = isSelected(kind, id)
        ? selection.filter((s) => !(s.kind === kind && s.id === id))
        : [...selection, { kind, id }];
      onSelectionChange?.(nextSelection);
    } else if (!isSelected(kind, id)) {
      nextSelection = [{ kind, id }];
      onSelectionChange?.(nextSelection);
    }

    const pt = clientToSvg(e.clientX, e.clientY);
    const items = nextSelection
      .map((s) => {
        const box = findItemBox(s.kind, s.id);
        return box ? { kind: s.kind, id: s.id, origX: box.x, origY: box.y, w: box.w, h: box.h } : null;
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    setDrag({ kind: "move", startSvgX: pt.x, startSvgY: pt.y, items });
    svgRef.current?.setPointerCapture(e.pointerId);
  };

  const startResize = (
    e: ReactPointerEvent,
    itemKind: CanvasSelectionKind,
    id: string,
    origW: number,
    origH: number,
  ) => {
    e.stopPropagation();
    if (!editable) return;
    const pt = clientToSvg(e.clientX, e.clientY);
    setDrag({ kind: "resize", itemKind, id, startSvgX: pt.x, startSvgY: pt.y, origW, origH });
    svgRef.current?.setPointerCapture(e.pointerId);
  };

  const startRotate = (
    e: ReactPointerEvent,
    itemKind: CanvasSelectionKind,
    id: string,
    cx: number,
    cy: number,
  ) => {
    e.stopPropagation();
    if (!editable) return;
    setDrag({ kind: "rotate", itemKind, id, cx, cy });
    svgRef.current?.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    if (drag.kind === "pan") {
      setPan({
        x: drag.origPanX + (e.clientX - drag.startX),
        y: drag.origPanY + (e.clientY - drag.startY),
      });
      return;
    }

    const pt = clientToSvg(e.clientX, e.clientY);
    if (drag.kind === "move" && onMoveItems) {
      const dx = pt.x - drag.startSvgX;
      const dy = pt.y - drag.startSvgY;

      let guideX: number | null = null;
      let guideY: number | null = null;

      // Alignment guide check for single table drag
      let adjDx = dx;
      let adjDy = dy;
      if (drag.items.length === 1) {
        const primary = drag.items[0];
        const cx = snap(primary.origX + dx) + primary.w / 2;
        const cy = snap(primary.origY + dy) + primary.h / 2;
        const others = tables.filter((t) => t.id !== primary.id);
        for (const other of others) {
          const ocx = other.pos_x + other.width / 2;
          const ocy = other.pos_y + other.height / 2;
          if (Math.abs(cx - ocx) <= 6) {
            adjDx = ocx - primary.w / 2 - primary.origX;
            guideX = ocx;
          }
          if (Math.abs(cy - ocy) <= 6) {
            adjDy = ocy - primary.h / 2 - primary.origY;
            guideY = ocy;
          }
        }
      }
      setGuides({ x: guideX, y: guideY });

      onMoveItems(
        drag.items.map((item) => ({
          kind: item.kind,
          id: item.id,
          pos_x: guideX !== null && drag.items.length === 1 ? item.origX + adjDx : snap(item.origX + dx),
          pos_y: guideY !== null && drag.items.length === 1 ? item.origY + adjDy : snap(item.origY + dy),
        })),
      );
      return;
    }

    if (drag.kind === "resize" && onResizeItem) {
      const minDim = drag.itemKind === "element" ? 12 : drag.itemKind === "section" ? 40 : 32;
      const nextW = Math.max(minDim, snap(drag.origW + (pt.x - drag.startSvgX)));
      const nextH = Math.max(minDim, snap(drag.origH + (pt.y - drag.startSvgY)));
      onResizeItem(drag.itemKind, drag.id, { width: nextW, height: nextH });
      return;
    }

    if (drag.kind === "rotate" && onRotateItem) {
      const angleRad = Math.atan2(pt.y - drag.cy, pt.x - drag.cx);
      let deg = (angleRad * 180) / Math.PI + 90;
      if (snapToGrid) deg = Math.round(deg / 5) * 5;
      onRotateItem(drag.itemKind, drag.id, Math.max(-360, Math.min(360, deg)));
    }
  };

  const handlePointerUp = () => {
    if (drag && (drag.kind === "move" || drag.kind === "resize" || drag.kind === "rotate")) {
      onDragCommit?.();
    }
    setDrag(null);
    setGuides({ x: null, y: null });
  };

  const gridPatternId = `fp-grid-${floor.id}`;

  return (
    <div className="relative h-[560px] w-full overflow-hidden rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] shadow-inner">
      <svg
        ref={svgRef}
        className="h-full w-full touch-none select-none"
        style={{ cursor: drag?.kind === "pan" ? "grabbing" : editable ? "default" : "grab" }}
        onPointerDown={handleBackgroundPointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <defs>
          <pattern
            id={gridPatternId}
            width={gridSize}
            height={gridSize}
            patternUnits="userSpaceOnUse"
          >
            <path
              d={`M ${gridSize} 0 L 0 0 0 ${gridSize}`}
              fill="none"
              stroke="#E2E8F0"
              strokeWidth={0.8}
            />
          </pattern>
        </defs>

        <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
          {/* Floor Sheet */}
          <rect
            data-canvas-bg="1"
            x={0}
            y={0}
            width={floor.width}
            height={floor.height}
            rx={12}
            fill="#F8FAFC"
            stroke="#CBD5E1"
            strokeWidth={2}
          />
          {showGrid ? (
            <rect
              data-canvas-bg="1"
              x={0}
              y={0}
              width={floor.width}
              height={floor.height}
              rx={12}
              fill={`url(#${gridPatternId})`}
              pointerEvents="none"
            />
          ) : null}

          {/* Alignment Guides */}
          {guides.x !== null ? (
            <line
              x1={guides.x}
              y1={0}
              x2={guides.x}
              y2={floor.height}
              stroke="#f59e0b"
              strokeWidth={1}
              strokeDasharray="4 4"
              pointerEvents="none"
            />
          ) : null}
          {guides.y !== null ? (
            <line
              x1={0}
              y1={guides.y}
              x2={floor.width}
              y2={guides.y}
              stroke="#f59e0b"
              strokeWidth={1}
              strokeDasharray="4 4"
              pointerEvents="none"
            />
          ) : null}

          {/* Layer 1: Dining Sections */}
          {sections.map((sec) => {
            const selected = editable && isSelected("section", sec.id);
            const tint =
              typeof sec.visual_props.fill_color === "string"
                ? sec.visual_props.fill_color
                : "#0ea5e9";
            return (
              <g
                key={sec.id}
                transform={`translate(${sec.pos_x}, ${sec.pos_y})`}
                onPointerDown={(e) => startMove(e, "section", sec.id)}
                style={{ cursor: editable ? "move" : "default" }}
              >
                <rect
                  width={sec.width}
                  height={sec.height}
                  rx={10}
                  fill={tint}
                  fillOpacity={0.09}
                  stroke={selected ? "#fbbf24" : tint}
                  strokeOpacity={selected ? 1 : 0.45}
                  strokeWidth={selected ? 2 : 1.25}
                  strokeDasharray={selected ? undefined : "6 4"}
                />
                <text
                  x={10}
                  y={20}
                  fontSize={12}
                  fontWeight={600}
                  fill={tint}
                  opacity={0.9}
                  pointerEvents="none"
                >
                  {sec.name}
                </text>
                {selected ? (
                  <rect
                    x={sec.width - 10}
                    y={sec.height - 10}
                    width={10}
                    height={10}
                    rx={2}
                    fill="#fbbf24"
                    style={{ cursor: "nwse-resize" }}
                    onPointerDown={(e) => startResize(e, "section", sec.id, sec.width, sec.height)}
                  />
                ) : null}
              </g>
            );
          })}

          {/* Layer 2: Facilities (Walls, Doors, Kitchen, Reception, etc.) */}
          {elements.map((el) => {
            const selected = editable && isSelected("element", el.id);
            const palette = elementFill(el.element_type);
            const cx = el.pos_x + el.width / 2;
            const cy = el.pos_y + el.height / 2;
            return (
              <g
                key={el.id}
                transform={`translate(${cx}, ${cy}) rotate(${el.rotation})`}
                onPointerDown={(e) => startMove(e, "element", el.id)}
                style={{ cursor: editable ? "move" : "default" }}
              >
                <rect
                  x={-el.width / 2}
                  y={-el.height / 2}
                  width={el.width}
                  height={el.height}
                  rx={el.element_type === "wall" ? 2 : 6}
                  fill={palette.fill}
                  stroke={selected ? "#fbbf24" : palette.stroke}
                  strokeWidth={selected ? 2.2 : 1.2}
                />
                {el.height >= 20 && el.width >= 36 ? (
                  <text
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize={11}
                    fontWeight={600}
                    fill={palette.text}
                    pointerEvents="none"
                  >
                    {el.label || FACILITY_TYPE_LABELS[el.element_type]}
                  </text>
                ) : null}
                {selected ? (
                  <>
                    <rect
                      x={el.width / 2 - 5}
                      y={el.height / 2 - 5}
                      width={10}
                      height={10}
                      rx={2}
                      fill="#fbbf24"
                      style={{ cursor: "nwse-resize" }}
                      onPointerDown={(e) =>
                        startResize(e, "element", el.id, el.width, el.height)
                      }
                    />
                    <line
                      x1={0}
                      y1={-el.height / 2}
                      x2={0}
                      y2={-el.height / 2 - 18}
                      stroke="#fbbf24"
                      strokeWidth={1.2}
                    />
                    <circle
                      cx={0}
                      cy={-el.height / 2 - 20}
                      r={5}
                      fill="#fbbf24"
                      style={{ cursor: "grab" }}
                      onPointerDown={(e) => startRotate(e, "element", el.id, cx, cy)}
                    />
                  </>
                ) : null}
              </g>
            );
          })}

          {/* Layer 3: Tables */}
          {tables.map((tbl) => {
            const selected =
              (editable && isSelected("table", tbl.id)) ||
              (mode === "live" && selectedLiveTableId === tbl.id);
            const liveState = liveTablesById?.get(tbl.id);
            const statusMeta =
              mode === "live" && liveState ? LIVE_STATUS_META[liveState.live_status] : null;
            const fill = statusMeta ? statusMeta.fill : tbl.is_active ? "#E2E8F0" : "#F8FAFC";
            const stroke = selected
              ? "#fbbf24"
              : statusMeta
                ? statusMeta.stroke
                : tbl.is_active
                  ? "#f59e0b"
                  : "#475569";

            const cx = tbl.pos_x + tbl.width / 2;
            const cy = tbl.pos_y + tbl.height / 2;
            const chairs = chairPositions(tbl);

            return (
              <g
                key={tbl.id}
                transform={`translate(${cx}, ${cy}) rotate(${tbl.rotation})`}
                onPointerDown={(e) => {
                  if (editable) {
                    startMove(e, "table", tbl.id);
                  } else if (mode === "live" && onSelectLiveTable) {
                    e.stopPropagation();
                    onSelectLiveTable(tbl.id);
                  }
                }}
                style={{ cursor: editable ? "move" : mode === "live" ? "pointer" : "default" }}
              >
                {/* Chairs */}
                {chairs.map((pt, idx) => (
                  <circle
                    key={idx}
                    cx={pt.x}
                    cy={pt.y}
                    r={4.5}
                    fill="#E2E8F0"
                    stroke={stroke}
                    strokeOpacity={0.65}
                    strokeWidth={1}
                    pointerEvents="none"
                  />
                ))}

                {/* Table body by shape */}
                {tbl.shape === "round" || tbl.shape === "oval" ? (
                  <ellipse
                    rx={tbl.width / 2}
                    ry={tbl.height / 2}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={selected ? 2.8 : 1.8}
                  />
                ) : tbl.shape === "custom" ? (
                  <polygon
                    points={`${-tbl.width / 2 + 12},${-tbl.height / 2} ${tbl.width / 2 - 12},${-tbl.height / 2} ${tbl.width / 2},${-tbl.height / 2 + 12} ${tbl.width / 2},${tbl.height / 2 - 12} ${tbl.width / 2 - 12},${tbl.height / 2} ${-tbl.width / 2 + 12},${tbl.height / 2} ${-tbl.width / 2},${tbl.height / 2 - 12} ${-tbl.width / 2},${-tbl.height / 2 + 12}`}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={selected ? 2.8 : 1.8}
                  />
                ) : (
                  <rect
                    x={-tbl.width / 2}
                    y={-tbl.height / 2}
                    width={tbl.width}
                    height={tbl.height}
                    rx={tbl.shape === "square" ? 8 : 6}
                    fill={fill}
                    stroke={stroke}
                    strokeWidth={selected ? 2.8 : 1.8}
                  />
                )}

                {/* Label & Seat Count */}
                <text
                  y={-5}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize={12}
                  fontWeight={700}
                  fill="#0f172a"
                  pointerEvents="none"
                >
                  {tbl.table_number}
                </text>
                <text
                  y={11}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize={10}
                  fontWeight={500}
                  fill="#475569"
                  pointerEvents="none"
                >
                  {tbl.capacity} seats
                </text>

                {/* Active order count pill in Live Ops */}
                {mode === "live" && liveState && liveState.active_orders.length > 0 ? (
                  <g transform={`translate(${tbl.width / 2 - 6}, ${-tbl.height / 2 + 6})`}>
                    <circle r={9} fill="#1e3a8a" stroke="#F8FAFC" strokeWidth={1.5} />
                    <text
                      textAnchor="middle"
                      dominantBaseline="central"
                      fontSize={9}
                      fontWeight={700}
                      fill="#ffffff"
                      pointerEvents="none"
                    >
                      {liveState.active_orders.length}
                    </text>
                  </g>
                ) : null}

                {/* Editor handles */}
                {selected && editable ? (
                  <>
                    <rect
                      x={tbl.width / 2 - 5}
                      y={tbl.height / 2 - 5}
                      width={10}
                      height={10}
                      rx={2}
                      fill="#fbbf24"
                      style={{ cursor: "nwse-resize" }}
                      onPointerDown={(e) => startResize(e, "table", tbl.id, tbl.width, tbl.height)}
                    />
                    <line
                      x1={0}
                      y1={-tbl.height / 2}
                      x2={0}
                      y2={-tbl.height / 2 - 18}
                      stroke="#fbbf24"
                      strokeWidth={1.2}
                    />
                    <circle
                      cx={0}
                      cy={-tbl.height / 2 - 20}
                      r={5}
                      fill="#fbbf24"
                      style={{ cursor: "grab" }}
                      onPointerDown={(e) => startRotate(e, "table", tbl.id, cx, cy)}
                    />
                  </>
                ) : null}
              </g>
            );
          })}
        </g>
      </svg>

      <div className="pointer-events-none absolute bottom-3 left-3 flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]/85 px-2.5 py-1 text-[10px] text-slate-500">
        <span>
          {floor.name} ({floor.width}×{floor.height})
        </span>
        <span>·</span>
        <span>Drag background to pan · Shift-click to multi-select</span>
      </div>
    </div>
  );
}
