import { Box, ChevronDown, ChevronRight, Folder, Layers, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import type { KeyboardEvent, ReactNode } from "react";
import { useState } from "react";
import { Link, useLocation } from "react-router";
import { useModels, useProjects, useRevisions } from "../api/queries";
import { useT } from "../i18n";
import type { Workspace } from "./workspace";

const VIEWS = [
  ["quality", "Quality"],
  ["explorer", "3D model"],
  ["quantities", "Quantities"],
  ["query", "Query"],
] as const;

/** Arrow keys move between visible items (WAI-ARIA tree pattern); Enter follows the link. */
function moveFocus(e: KeyboardEvent<HTMLElement>) {
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp" && e.key !== "Home" && e.key !== "End") return;
  const items = [...e.currentTarget.querySelectorAll<HTMLElement>("[role=treeitem]")];
  const i = items.indexOf(document.activeElement as HTMLElement);
  const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 }[e.key];
  items[Math.max(0, Math.min(items.length - 1, next))]?.focus();
  e.preventDefault();
}

function Item(p: { to: string; depth: number; icon?: ReactNode; open?: boolean; current?: boolean; tabbable?: boolean; children: ReactNode }) {
  return (
    <Link
      role="treeitem"
      aria-expanded={p.open}
      aria-current={p.current ? "page" : undefined}
      tabIndex={p.current || p.tabbable ? 0 : -1}
      to={p.to}
      style={{ paddingLeft: 8 + p.depth * 14 }}
      className={`flex h-7 items-center gap-1.5 truncate pr-2 text-[13px] ${
        p.current ? "bg-accent/25 text-chrome-fg" : "text-chrome-muted hover:bg-chrome-line/60 hover:text-chrome-fg"
      }`}
    >
      <span className="w-3 shrink-0 text-chrome-muted">
        {p.open === undefined ? null : p.open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
      </span>
      {p.icon}
      <span className="truncate">{p.children}</span>
    </Link>
  );
}

function Revisions({ modelId, ws }: { modelId: number; ws: Workspace }) {
  const { t } = useT();
  const { pathname } = useLocation();
  const revisions = useRevisions(modelId).data ?? [];
  return (
    <div role="group">
      {[...revisions].reverse().map((r) => {
        const open = r.id === ws.revisionId;
        return (
          <div key={r.id}>
            <Item to={`/revisions/${r.id}/quality`} depth={3} open={open}>
              <span className="font-mono">r{r.seq}</span> <span className="text-chrome-muted">· {r.schema_name}</span>
            </Item>
            {open && (
              <div role="group">
                {VIEWS.map(([path, label]) => (
                  <Item key={path} to={`/revisions/${r.id}/${path}`} depth={4} current={pathname.endsWith(`/${path}`)}>
                    {t(label)}
                  </Item>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Models({ projectId, ws }: { projectId: number; ws: Workspace }) {
  const models = useModels(projectId).data ?? [];
  return (
    <div role="group">
      {models.map((m) => {
        const open = m.id === ws.modelId;
        return (
          <div key={m.id}>
            <Item
              to={`/projects/${projectId}?model=${m.id}`}
              depth={2}
              open={open}
              current={open && ws.revisionId == null}
              icon={<Box className="size-3.5 shrink-0" />}
            >
              {m.name}
            </Item>
            {open && <Revisions modelId={m.id} ws={ws} />}
          </div>
        );
      })}
    </div>
  );
}

/** Revit-style Project Browser: projects, their models, revisions and the views of the open revision. */
export function ProjectBrowser({ ws }: { ws: Workspace }) {
  const { t } = useT();
  const [collapsed, setCollapsed] = useState(false);
  const projects = useProjects().data ?? [];
  if (collapsed)
    return (
      <aside className="hidden w-9 shrink-0 flex-col items-center border-r border-chrome-line bg-chrome-2 pt-1 lg:flex">
        <button
          className="grid size-8 cursor-pointer place-items-center rounded text-chrome-muted hover:bg-chrome-line hover:text-chrome-fg"
          aria-label={t("Show project browser")}
          title={t("Show project browser")}
          onClick={() => setCollapsed(false)}
        >
          <PanelLeftOpen className="size-4" />
        </button>
      </aside>
    );
  return (
    <aside className="chrome-scroll hidden w-64 shrink-0 flex-col overflow-y-auto border-r border-chrome-line bg-chrome-2 lg:flex">
      <div className="flex h-8 items-center justify-between border-b border-chrome-line pl-3 pr-1">
        <span className="font-mono text-[10.5px] uppercase tracking-[0.1em] text-chrome-muted">{t("Project Browser")}</span>
        <button
          className="grid size-7 cursor-pointer place-items-center rounded text-chrome-muted hover:bg-chrome-line hover:text-chrome-fg"
          aria-label={t("Hide project browser")}
          title={t("Hide project browser")}
          onClick={() => setCollapsed(true)}
        >
          <PanelLeftClose className="size-4" />
        </button>
      </div>
      <div role="tree" aria-label={t("Project Browser")} className="py-1" onKeyDown={moveFocus}>
        <Item
          to="/"
          depth={0}
          open
          current={ws.projectId == null}
          tabbable={!projects.some((p) => p.id === ws.projectId)}
          icon={<Layers className="size-3.5 shrink-0" />}>
          {t("Projects")}
        </Item>
        <div role="group">
          {projects.map((p) => {
            const open = p.id === ws.projectId;
            return (
              <div key={p.id}>
                <Item
                  to={`/projects/${p.id}`}
                  depth={1}
                  open={open}
                  current={open && ws.modelId == null}
                  icon={<Folder className="size-3.5 shrink-0" />}
                >
                  {p.name}
                </Item>
                {open && <Models projectId={p.id} ws={ws} />}
              </div>
            );
          })}
        </div>
      </div>
    </aside>
  );
}
