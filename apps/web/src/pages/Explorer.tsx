import { ChevronRight } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useOutletContext, useParams, useSearchParams } from "react-router";
import type { SpatialTree, TreeElement } from "../api/client";
import { useRevision, useTree } from "../api/queries";
import { fmt, Q, RevisionNav } from "../ui";
import { useT } from "../i18n";
import { useFocus, Viewport, type Viewer } from "../viewer/Viewport";
import { onPickElement, selectElement, useActiveViewer } from "../shell/activeViewer";

export function Explorer() {
  const revisionId = Number(useParams().revisionId);
  const rev = useRevision(revisionId);
  const tree = useTree(revisionId);
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const linkedElement = useSearchParams()[0].get("focus"); // copilot citation deep link
  const { selected } = useActiveViewer();
  const { showModelTree } = useOutletContext<{ showModelTree: boolean }>();
  const [target, setTarget] = useState<string | null>(linkedElement); // tree picks fly the camera; 3D clicks only select
  const focus = useFocus(viewer, target);
  const { t } = useT();

  useEffect(() => onPickElement(setTarget), []);
  useEffect(() => {
    setTarget(linkedElement);
    if (linkedElement) selectElement(linkedElement);
  }, [revisionId, linkedElement]);

  return (
    <div className="flex h-[var(--page-h,calc(100dvh-4.5rem))] flex-col gap-3">
      <RevisionNav revisionId={revisionId} title={t("Model Explorer")} />
      <div className={`grid min-h-0 flex-1 gap-3 ${showModelTree ? "" : "lg:grid-cols-[260px_minmax(0,1fr)]"}`}>
        <section aria-label={t("Spatial structure")} hidden={showModelTree} className="panel-enter min-h-0 overflow-auto rounded-md border border-line/60 bg-panel text-[13px] leading-6">
          <Q q={tree} rows={10}>
            {(st: SpatialTree) => <TreePanel tree={st} selected={selected} onPick={selectElement} viewer={viewer} />}
          </Q>
        </section>
        {rev.data ? (
          <Viewport
            key={revisionId}
            className="min-h-80"
            fileUrl={`/api/v1/revisions/${revisionId}/file`}
            sha={rev.data.file_sha256}
            onViewer={setViewer}
            overlay={
              selected === target && focus === "no_geometry" && (
                <div role="status" className="absolute inset-x-2 bottom-2 rounded border border-line bg-raised px-2 py-1 text-xs">
                  {t("Element has no renderable geometry.")}
                </div>
              )
            }
          />
        ) : (
          <div className="rounded border border-line bg-panel" />
        )}
      </div>
    </div>
  );
}

// Off-screen rows skip layout and paint (content-visibility); the DOM nodes still exist.
function TreePanel({ tree, selected, onPick, viewer }: { tree: SpatialTree; selected: string | null; onPick: (g: string) => void; viewer: Viewer | null }) {
  const { roots, children, byContainer, nodes, classes } = useMemo(() => index(tree), [tree]);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const { t } = useT();
  const toggle = async (cls: string) => {
    const next = new Set(hidden);
    if (next.has(cls)) next.delete(cls);
    else next.add(cls);
    setHidden(next);
    await viewer?.setClassVisibility(cls, !next.has(cls));
  };

  const node = (gid: string, depth: number): ReactNode => {
    const n = nodes.get(gid)!;
    const els = (byContainer.get(gid) ?? []).filter((e) => !hidden.has(e.ifc_class));
    return (
      <details key={gid} open={depth < 4} className="pl-2">
        <summary className="flex cursor-pointer list-none items-center gap-1 rounded-md px-1 transition-colors hover:bg-raised">
          <ChevronRight size={12} aria-hidden className="disclosure-chevron shrink-0 text-muted transition-transform" />
          <span className="min-w-0 truncate"><span className="text-muted">{n.ifc_class.replace("Ifc", "")}</span> {n.name ?? "—"}
            {n.elevation_m != null && <span className="text-xs text-muted"> · {fmt(n.elevation_m, 2)} m</span>}
          </span>
        </summary>
        {(children.get(gid) ?? []).map((c) => node(c, depth + 1))}
        <ul className="pl-3">
          {els.map((e) => (
            <li key={`${e.global_id}-${e.step_id}`} className="[contain-intrinsic-size:auto_1.25rem] [content-visibility:auto]">
              <button
                className={`w-full truncate rounded-md px-1 text-left transition-colors hover:bg-raised ${e.global_id === selected ? "bg-raised font-medium" : ""}`}
                onClick={() => onPick(e.global_id)}
                aria-current={e.global_id === selected || undefined}
              >
                {e.name ?? "—"} <span className="text-xs text-muted">{e.ifc_class}{e.has_geometry ? "" : ` · ${t("no geometry")}`}</span>
              </button>
            </li>
          ))}
        </ul>
      </details>
    );
  };

  return (
    <div className="space-y-2 p-2">
      <fieldset className="border-b border-line/60 pb-2">
        <legend className="mb-1 text-xs text-muted">{t("Classes")}</legend>
        {classes.map(([cls, n]) => (
          <label key={cls} className="flex items-center gap-2 rounded-md px-1 transition-colors hover:bg-raised">
            <input type="checkbox" checked={!hidden.has(cls)} onChange={() => toggle(cls)} disabled={!viewer} />
            {cls} <span className="text-xs text-muted">{n}</span>
          </label>
        ))}
      </fieldset>
      {roots.map((r) => node(r, 0))}
    </div>
  );
}

function index(tree: SpatialTree) {
  const children = new Map<string, string[]>();
  const roots: string[] = [];
  for (const n of tree.nodes) {
    if (!n.parent_global_id) roots.push(n.global_id);
    else if (children.has(n.parent_global_id)) children.get(n.parent_global_id)!.push(n.global_id);
    else children.set(n.parent_global_id, [n.global_id]);
  }
  const byContainer = new Map<string, TreeElement[]>();
  const counts = new Map<string, number>();
  for (const e of tree.elements) {
    const key = e.container_global_id ?? "";
    if (byContainer.has(key)) byContainer.get(key)!.push(e); // push, not spread: spreading made large storeys O(n²)
    else byContainer.set(key, [e]);
    counts.set(e.ifc_class, (counts.get(e.ifc_class) ?? 0) + 1);
  }
  const nodes = new Map(tree.nodes.map((n) => [n.global_id, n]));
  return { roots, children, byContainer, nodes, classes: [...counts].sort((a, b) => a[0].localeCompare(b[0])) };
}
