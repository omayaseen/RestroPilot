import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createFloorPlanDraft,
  fetchFloorPlanVersion,
  fetchFloorPlanVersions,
  publishFloorPlanVersion,
  restoreFloorPlanVersion,
  updateFloorPlanDraft,
} from "@/features/floorPlan/api/floorPlanApi";
import { FacilityToolbar } from "@/features/floorPlan/components/FacilityToolbar";
import { FloorPlanCanvas } from "@/features/floorPlan/components/FloorPlanCanvas";
import { FloorSelectorBar } from "@/features/floorPlan/components/FloorSelectorBar";
import { SectionPropertiesPanel } from "@/features/floorPlan/components/SectionPropertiesPanel";
import { TablePropertiesPanel } from "@/features/floorPlan/components/TablePropertiesPanel";
import { VersionHistoryDrawer } from "@/features/floorPlan/components/VersionHistoryDrawer";
import type {
  CanvasSelectionItem,
  CanvasSelectionKind,
  FacilityType,
  FloorPlanLayoutSnapshot,
  FloorPlanVersionDetail,
  FloorPlanVersionSummary,
  SnapshotElement,
  SnapshotFloor,
  SnapshotSection,
  SnapshotTable,
  TableShape,
} from "@/features/floorPlan/types/floorPlan";
import { ApiError } from "@/lib/apiClient";

const EMPTY_LAYOUT: FloorPlanLayoutSnapshot = {
  floors: [],
  sections: [],
  tables: [],
  elements: [],
};

function makeId(): string {
  return crypto.randomUUID();
}

function defaultSizeForShape(shape: TableShape): { w: number; h: number } {
  switch (shape) {
    case "rectangle":
      return { w: 120, h: 72 };
    case "oval":
      return { w: 112, h: 72 };
    case "round":
      return { w: 80, h: 80 };
    case "custom":
      return { w: 96, h: 84 };
    default:
      return { w: 80, h: 80 };
  }
}

function defaultSizeForFacility(type: FacilityType): { w: number; h: number } {
  switch (type) {
    case "wall":
    case "partition":
      return { w: 180, h: 14 };
    case "door":
      return { w: 72, h: 16 };
    case "window":
      return { w: 110, h: 12 };
    case "kitchen":
      return { w: 220, h: 120 };
    case "bar":
    case "counter":
      return { w: 180, h: 52 };
    case "reception":
      return { w: 110, h: 56 };
    case "restroom":
      return { w: 110, h: 90 };
    default:
      return { w: 100, h: 60 };
  }
}

export function FloorPlanDesignerPage({
  tenantId,
  branchId,
}: {
  tenantId: string;
  branchId: string;
}) {
  const [versions, setVersions] = useState<FloorPlanVersionSummary[]>([]);
  const [activeDraft, setActiveDraft] = useState<FloorPlanVersionDetail | null>(null);
  const [layout, setLayout] = useState<FloorPlanLayoutSnapshot>(EMPTY_LAYOUT);
  const [past, setPast] = useState<FloorPlanLayoutSnapshot[]>([]);
  const [future, setFuture] = useState<FloorPlanLayoutSnapshot[]>([]);
  const lastCommittedRef = useRef<FloorPlanLayoutSnapshot>(EMPTY_LAYOUT);

  const [activeFloorId, setActiveFloorId] = useState<string | null>(null);
  const [selection, setSelection] = useState<CanvasSelectionItem[]>([]);
  const [previewMode, setPreviewMode] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [showGrid, setShowGrid] = useState(true);
  const [snapToGrid, setSnapToGrid] = useState(true);

  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const applyLoadedDraft = useCallback((draft: FloorPlanVersionDetail) => {
    setActiveDraft(draft);
    setLayout(draft.layout_snapshot);
    lastCommittedRef.current = draft.layout_snapshot;
    setPast([]);
    setFuture([]);
    setDirty(false);
    setSelection([]);
    setActiveFloorId((prev) =>
      prev && draft.layout_snapshot.floors.some((f) => f.id === prev)
        ? prev
        : (draft.layout_snapshot.floors[0]?.id ?? null),
    );
  }, []);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await fetchFloorPlanVersions(tenantId, branchId);
      setVersions(list);
      const existingDraft = list.find((v) => v.status === "draft");
      if (existingDraft) {
        const detail = await fetchFloorPlanVersion(tenantId, branchId, existingDraft.id);
        applyLoadedDraft(detail);
      } else {
        const created = await createFloorPlanDraft(tenantId, branchId);
        const updatedList = await fetchFloorPlanVersions(tenantId, branchId);
        setVersions(updatedList);
        applyLoadedDraft(created);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load floor plan designer.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, branchId, applyLoadedDraft]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const commitLayout = useCallback((next: FloorPlanLayoutSnapshot) => {
    setPast((prev) => [...prev.slice(-29), lastCommittedRef.current]);
    setFuture([]);
    lastCommittedRef.current = next;
    setLayout(next);
    setDirty(true);
  }, []);

  const undo = useCallback(() => {
    setPast((prev) => {
      if (prev.length === 0) return prev;
      const previous = prev[prev.length - 1];
      setFuture((f) => [layout, ...f.slice(0, 29)]);
      lastCommittedRef.current = previous;
      setLayout(previous);
      setDirty(true);
      setSelection([]);
      return prev.slice(0, -1);
    });
  }, [layout]);

  const redo = useCallback(() => {
    setFuture((prev) => {
      if (prev.length === 0) return prev;
      const next = prev[0];
      setPast((p) => [...p.slice(-29), layout]);
      lastCommittedRef.current = next;
      setLayout(next);
      setDirty(true);
      setSelection([]);
      return prev.slice(1);
    });
  }, [layout]);

  const activeFloor = useMemo(
    () => layout.floors.find((f) => f.id === activeFloorId) ?? layout.floors[0] ?? null,
    [layout.floors, activeFloorId],
  );

  const floorSections = useMemo(
    () => (activeFloor ? layout.sections.filter((s) => s.floor_id === activeFloor.id) : []),
    [layout.sections, activeFloor],
  );
  const floorTables = useMemo(
    () => (activeFloor ? layout.tables.filter((t) => t.floor_id === activeFloor.id) : []),
    [layout.tables, activeFloor],
  );
  const floorElements = useMemo(
    () => (activeFloor ? layout.elements.filter((e) => e.floor_id === activeFloor.id) : []),
    [layout.elements, activeFloor],
  );

  const handleAddFloor = (name: string) => {
    const newFloor: SnapshotFloor = {
      id: makeId(),
      name,
      width: 1200,
      height: 800,
      canvas_settings: { grid_size: 20, show_grid: true },
      display_order: layout.floors.length,
      is_active: true,
    };
    commitLayout({ ...layout, floors: [...layout.floors, newFloor] });
    setActiveFloorId(newFloor.id);
  };

  const handleUpdateFloor = (floorId: string, patch: Partial<SnapshotFloor>) => {
    commitLayout({
      ...layout,
      floors: layout.floors.map((f) => (f.id === floorId ? { ...f, ...patch } : f)),
    });
  };

  const handleArchiveFloor = (floorId: string) => {
    if (layout.floors.length <= 1) return;
    const remainingFloors = layout.floors.filter((f) => f.id !== floorId);
    commitLayout({
      floors: remainingFloors,
      sections: layout.sections.filter((s) => s.floor_id !== floorId),
      tables: layout.tables.filter((t) => t.floor_id !== floorId),
      elements: layout.elements.filter((e) => e.floor_id !== floorId),
    });
    setActiveFloorId(remainingFloors[0]?.id ?? null);
    setSelection([]);
  };

  const nextTableNumber = () => {
    const existing = new Set(layout.tables.map((t) => t.table_number.toLowerCase()));
    let n = layout.tables.length + 1;
    while (existing.has(`t${n}`)) n += 1;
    return `T${n}`;
  };

  const handleAddTable = (shape: TableShape) => {
    if (!activeFloor) return;
    const { w, h } = defaultSizeForShape(shape);
    const offset = (floorTables.length % 6) * 28;
    const tbl: SnapshotTable = {
      id: makeId(),
      floor_id: activeFloor.id,
      section_id: null,
      table_number: nextTableNumber(),
      capacity: shape === "rectangle" ? 6 : 4,
      shape,
      pos_x: 120 + offset,
      pos_y: 120 + offset,
      width: w,
      height: h,
      rotation: 0,
      description: null,
      visual_props: {},
      is_active: true,
    };
    commitLayout({ ...layout, tables: [...layout.tables, tbl] });
    setSelection([{ kind: "table", id: tbl.id }]);
  };

  const handleAddSection = () => {
    if (!activeFloor) return;
    const sec: SnapshotSection = {
      id: makeId(),
      floor_id: activeFloor.id,
      name: `Section ${floorSections.length + 1}`,
      section_type: "indoor",
      pos_x: 60,
      pos_y: 60,
      width: 340,
      height: 240,
      visual_props: { fill_color: "#0ea5e9" },
      is_active: true,
    };
    commitLayout({ ...layout, sections: [...layout.sections, sec] });
    setSelection([{ kind: "section", id: sec.id }]);
  };

  const handleAddElement = (elementType: FacilityType) => {
    if (!activeFloor) return;
    const { w, h } = defaultSizeForFacility(elementType);
    const el: SnapshotElement = {
      id: makeId(),
      floor_id: activeFloor.id,
      element_type: elementType,
      label: null,
      pos_x: 200,
      pos_y: 60,
      width: w,
      height: h,
      rotation: 0,
      visual_props: {},
    };
    commitLayout({ ...layout, elements: [...layout.elements, el] });
    setSelection([{ kind: "element", id: el.id }]);
  };

  const handleDeleteSelected = useCallback(() => {
    if (selection.length === 0) return;
    const tblIds = new Set(selection.filter((s) => s.kind === "table").map((s) => s.id));
    const secIds = new Set(selection.filter((s) => s.kind === "section").map((s) => s.id));
    const elIds = new Set(selection.filter((s) => s.kind === "element").map((s) => s.id));

    commitLayout({
      ...layout,
      sections: layout.sections.filter((s) => !secIds.has(s.id)),
      tables: layout.tables
        .filter((t) => !tblIds.has(t.id))
        .map((t) => (t.section_id && secIds.has(t.section_id) ? { ...t, section_id: null } : t)),
      elements: layout.elements.filter((e) => !elIds.has(e.id)),
    });
    setSelection([]);
  }, [selection, layout, commitLayout]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (previewMode) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if (e.key === "Delete" || e.key === "Backspace") {
        if (selection.length > 0) {
          e.preventDefault();
          handleDeleteSelected();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [previewMode, selection.length, undo, redo, handleDeleteSelected]);

  const handleMoveItems = (
    updates: Array<{ kind: CanvasSelectionKind; id: string; pos_x: number; pos_y: number }>,
  ) => {
    const map = new Map(updates.map((u) => [`${u.kind}:${u.id}`, u]));
    setLayout((prev) => ({
      ...prev,
      sections: prev.sections.map((s) => {
        const u = map.get(`section:${s.id}`);
        return u ? { ...s, pos_x: u.pos_x, pos_y: u.pos_y } : s;
      }),
      tables: prev.tables.map((t) => {
        const u = map.get(`table:${t.id}`);
        return u ? { ...t, pos_x: u.pos_x, pos_y: u.pos_y } : t;
      }),
      elements: prev.elements.map((el) => {
        const u = map.get(`element:${el.id}`);
        return u ? { ...el, pos_x: u.pos_x, pos_y: u.pos_y } : el;
      }),
    }));
    setDirty(true);
  };

  const handleResizeItem = (
    kind: CanvasSelectionKind,
    id: string,
    patch: { width: number; height: number },
  ) => {
    setLayout((prev) => {
      if (kind === "table") {
        return { ...prev, tables: prev.tables.map((t) => (t.id === id ? { ...t, ...patch } : t)) };
      }
      if (kind === "section") {
        return {
          ...prev,
          sections: prev.sections.map((s) => (s.id === id ? { ...s, ...patch } : s)),
        };
      }
      return {
        ...prev,
        elements: prev.elements.map((el) => (el.id === id ? { ...el, ...patch } : el)),
      };
    });
    setDirty(true);
  };

  const handleRotateItem = (kind: CanvasSelectionKind, id: string, rotation: number) => {
    setLayout((prev) => {
      if (kind === "table") {
        return { ...prev, tables: prev.tables.map((t) => (t.id === id ? { ...t, rotation } : t)) };
      }
      return {
        ...prev,
        elements: prev.elements.map((el) => (el.id === id ? { ...el, rotation } : el)),
      };
    });
    setDirty(true);
  };

  const handleDragCommit = () => {
    setPast((prev) => [...prev.slice(-29), lastCommittedRef.current]);
    setFuture([]);
    lastCommittedRef.current = layout;
  };

  const handleSaveDraft = async (): Promise<FloorPlanVersionDetail | null> => {
    if (!activeDraft) return null;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateFloorPlanDraft(tenantId, branchId, activeDraft.id, {
        expected_edit_revision: activeDraft.edit_revision,
        title: activeDraft.title,
        notes: activeDraft.notes,
        layout_snapshot: layout,
      });
      setActiveDraft(updated);
      setLayout(updated.layout_snapshot);
      lastCommittedRef.current = updated.layout_snapshot;
      setDirty(false);
      setNotice(`Saved draft v${updated.version_number} (rev ${updated.edit_revision}).`);
      setVersions(await fetchFloorPlanVersions(tenantId, branchId));
      return updated;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save draft.");
      return null;
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async () => {
    if (!activeDraft) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      let target = activeDraft;
      if (dirty) {
        const saved = await updateFloorPlanDraft(tenantId, branchId, activeDraft.id, {
          expected_edit_revision: activeDraft.edit_revision,
          title: activeDraft.title,
          notes: activeDraft.notes,
          layout_snapshot: layout,
        });
        target = saved;
      }
      const published = await publishFloorPlanVersion(tenantId, branchId, target.id, {
        expected_edit_revision: target.edit_revision,
      });
      // Immediately create a fresh draft cloned from the newly published version for future edits
      const nextDraft = await createFloorPlanDraft(tenantId, branchId, {
        source_version_id: published.id,
      });
      setVersions(await fetchFloorPlanVersions(tenantId, branchId));
      applyLoadedDraft(nextDraft);
      setPreviewMode(false);
      setNotice(
        `Published v${published.version_number} to Live Operations. Opened draft v${nextDraft.version_number} for future edits.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to publish floor plan.");
    } finally {
      setBusy(false);
    }
  };

  const handleOpenDraft = async (versionId: string) => {
    setBusy(true);
    setError(null);
    try {
      const detail = await fetchFloorPlanVersion(tenantId, branchId, versionId);
      applyLoadedDraft(detail);
      setHistoryOpen(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to open draft.");
    } finally {
      setBusy(false);
    }
  };

  const handleRestore = async (versionId: string, publishImmediately: boolean) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const restored = await restoreFloorPlanVersion(tenantId, branchId, versionId, {
        publish_immediately: publishImmediately,
      });
      if (publishImmediately) {
        const nextDraft = await createFloorPlanDraft(tenantId, branchId, {
          source_version_id: restored.id,
        });
        applyLoadedDraft(nextDraft);
        setNotice(`Restored & published as v${restored.version_number}.`);
      } else {
        applyLoadedDraft(restored);
        setNotice(`Loaded restored layout into draft v${restored.version_number}.`);
      }
      setVersions(await fetchFloorPlanVersions(tenantId, branchId));
      setHistoryOpen(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to restore version.");
    } finally {
      setBusy(false);
    }
  };

  const singleSelection = selection.length === 1 ? selection[0] : null;
  const selectedTable =
    singleSelection?.kind === "table"
      ? (layout.tables.find((t) => t.id === singleSelection.id) ?? null)
      : null;
  const selectedSection =
    singleSelection?.kind === "section"
      ? (layout.sections.find((s) => s.id === singleSelection.id) ?? null)
      : null;
  const selectedElement =
    singleSelection?.kind === "element"
      ? (layout.elements.find((e) => e.id === singleSelection.id) ?? null)
      : null;

  const livePublished = versions.find((v) => v.is_active_published) ?? null;

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
        Loading floor plan designer...
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header & Publishing Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">Floor Plan Designer</h2>
            {activeDraft ? (
              <span className="rounded-full border border-amber-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-900">
                Draft v{activeDraft.version_number} · rev {activeDraft.edit_revision}
              </span>
            ) : null}
            {dirty ? (
              <span className="rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] text-blue-900">
                Unsaved
              </span>
            ) : null}
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {livePublished
              ? `Live layout: v${livePublished.version_number} (${livePublished.table_count} tables). Edits stay in draft until published.`
              : "No published layout yet. Design your floors and publish when ready."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setHistoryOpen(true)}
            className="rounded-lg border border-[#CBD5E1] bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-200"
          >
            History ({versions.length})
          </button>
          <button
            type="button"
            onClick={() => setPreviewMode((v) => !v)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
              previewMode
                ? "border-sky-500/50 bg-sky-100 text-sky-800"
                : "border-[#CBD5E1] bg-slate-100 text-slate-800 hover:bg-slate-200"
            }`}
          >
            {previewMode ? "Back to Edit" : "Preview"}
          </button>
          <button
            type="button"
            disabled={busy || !activeDraft}
            onClick={() => void handleSaveDraft()}
            className="rounded-lg border border-amber-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-900 hover:bg-blue-900/25 disabled:opacity-50"
          >
            {busy ? "Saving..." : "Save Draft"}
          </button>
          <button
            type="button"
            disabled={busy || !activeDraft || layout.floors.length === 0}
            onClick={() => void handlePublish()}
            className="rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-400 disabled:opacity-50"
          >
            Publish Live
          </button>
        </div>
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

      <FloorSelectorBar
        floors={layout.floors}
        activeFloorId={activeFloor?.id ?? null}
        onSelectFloor={(fid) => {
          setActiveFloorId(fid);
          setSelection([]);
        }}
        editable={!previewMode}
        onAddFloor={handleAddFloor}
        onUpdateFloor={handleUpdateFloor}
        onArchiveFloor={handleArchiveFloor}
      />

      {!previewMode ? (
        <FacilityToolbar
          onAddTable={handleAddTable}
          onAddSection={handleAddSection}
          onAddElement={handleAddElement}
          onUndo={undo}
          onRedo={redo}
          canUndo={past.length > 0}
          canRedo={future.length > 0}
          zoom={zoom}
          onZoomChange={setZoom}
          showGrid={showGrid}
          onToggleGrid={() => setShowGrid((g) => !g)}
          snapToGrid={snapToGrid}
          onToggleSnap={() => setSnapToGrid((s) => !s)}
          selectionCount={selection.length}
          onDeleteSelected={handleDeleteSelected}
        />
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-4">
        <div className={previewMode ? "xl:col-span-4" : "xl:col-span-3"}>
          {activeFloor ? (
            <FloorPlanCanvas
              floor={activeFloor}
              sections={floorSections}
              tables={floorTables}
              elements={floorElements}
              mode={previewMode ? "preview" : "edit"}
              zoom={zoom}
              showGrid={showGrid && !previewMode}
              snapToGrid={snapToGrid}
              selection={selection}
              onSelectionChange={setSelection}
              onMoveItems={handleMoveItems}
              onResizeItem={handleResizeItem}
              onRotateItem={handleRotateItem}
              onDragCommit={handleDragCommit}
            />
          ) : (
            <div className="flex h-64 items-center justify-center rounded-2xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] text-xs text-slate-500">
              Add a floor to begin designing.
            </div>
          )}
        </div>

        {!previewMode ? (
          <div className="space-y-4">
            {selectedTable ? (
              <TablePropertiesPanel
                table={selectedTable}
                sectionsOnFloor={floorSections}
                onChange={(patch) =>
                  commitLayout({
                    ...layout,
                    tables: layout.tables.map((t) =>
                      t.id === selectedTable.id ? { ...t, ...patch } : t,
                    ),
                  })
                }
                onDelete={handleDeleteSelected}
              />
            ) : selectedSection ? (
              <SectionPropertiesPanel
                kind="section"
                section={selectedSection}
                onChange={(patch) =>
                  commitLayout({
                    ...layout,
                    sections: layout.sections.map((s) =>
                      s.id === selectedSection.id ? { ...s, ...patch } : s,
                    ),
                  })
                }
                onDelete={handleDeleteSelected}
              />
            ) : selectedElement ? (
              <SectionPropertiesPanel
                kind="element"
                element={selectedElement}
                onChange={(patch) =>
                  commitLayout({
                    ...layout,
                    elements: layout.elements.map((el) =>
                      el.id === selectedElement.id ? { ...el, ...patch } : el,
                    ),
                  })
                }
                onDelete={handleDeleteSelected}
              />
            ) : (
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 text-xs text-slate-500">
                <h3 className="text-sm font-semibold text-slate-900">Properties</h3>
                <p className="mt-2">
                  {selection.length > 1
                    ? `${selection.length} items selected. Drag together or delete them from the toolbar.`
                    : "Click a table, dining section, or facility element on the canvas to edit its properties."}
                </p>
                <dl className="mt-4 space-y-1.5 border-t border-[#E2E8F0] pt-3">
                  <div className="flex justify-between">
                    <dt>Total floors</dt>
                    <dd className="font-semibold text-slate-900">{layout.floors.length}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>Total tables</dt>
                    <dd className="font-semibold text-slate-900">{layout.tables.length}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>Total seats</dt>
                    <dd className="font-semibold text-slate-900">
                      {layout.tables.reduce((acc, t) => acc + t.capacity, 0)}
                    </dd>
                  </div>
                </dl>
              </div>
            )}
          </div>
        ) : null}
      </div>

      <VersionHistoryDrawer
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        versions={versions}
        activeDraftId={activeDraft?.id ?? null}
        busy={busy}
        onOpenDraft={(id) => void handleOpenDraft(id)}
        onRestore={(id, publish) => void handleRestore(id, publish)}
      />
    </div>
  );
}
