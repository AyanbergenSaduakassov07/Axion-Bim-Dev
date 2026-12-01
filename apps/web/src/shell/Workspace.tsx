import {
  Bot, Box, Calculator, ChevronRight, ClipboardList, CircleUser, FileText, FolderOpen, History, LayoutDashboard,
  PanelLeft, PanelRight, Search, ShieldCheck, Sigma, Terminal, Upload, Users, Waypoints, type LucideIcon,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useModels, useProjects, useRevision, useRevisions } from "../api/queries";
import { useT, type T } from "../i18n";
import { fmt } from "../ui";
import { selectElement, useActiveViewer } from "./activeViewer";
import { SystemsPanel } from "./InspectorSystems";
import { PropertiesPanel } from "./PropertiesPanel";
import { CopilotDock } from "./CopilotDock";
import { carryContext, commandPath, parseCommand, routeContext, sectionCut, suggest, type RouteContext } from "./commands";

// Fixed chrome heights so pages sized to the viewport (Explorer, Quality, Copilot) fit between ribbon and command line.
const CHROME = "2.75rem + 5.25rem + 2.25rem"; // app header, ribbon, command line
const pageHeight = { "--page-h": `calc(100dvh - (${CHROME}) - 2rem)` } as CSSProperties; // 2rem: centre padding
const WIDE = "(min-width: 80rem)"; // side panels start open only where the centre keeps room for the 3D view

const wide = () => typeof window !== "undefined" && window.matchMedia(WIDE).matches;

/** Autodesk-style workspace around the existing pages: ribbon, model tree, properties, command line. */
export function Workspace() {
  const { pathname } = useLocation();
  const route = routeContext(pathname);
  const rev = useRevision(route.revisionId).data;
  const last = useRef<RouteContext>({});
  const ctx = carryContext(last.current, { ...route, projectId: route.projectId ?? rev?.project_id, modelId: route.modelId ?? rev?.model_id });
  last.current = ctx; // same input gives the same result, so a repeated render is harmless
  const [left, setLeft] = useState(wide);
  const [explorerLeft, setExplorerLeft] = useState(false);
  const inExplorer = route.revisionId != null && /\/explorer\/?$/.test(pathname);
  const showLeft = inExplorer ? explorerLeft : left;
  const [right, setRight] = useState(wide);
  const [leftTab, setLeftTab] = useState<"tree" | "systems">("tree");
  const { selected } = useActiveViewer();
  useLayoutEffect(() => selectElement(null), [route.revisionId]); // clear the previous revision before Explorer applies a focus link
  useEffect(() => {
    if (selected != null) setRight(true);
  }, [selected]);
  const [dock, setDock] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "j") {
        e.preventDefault();
        setDock((d) => !d);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const { t } = useT();

  return (
    <div className="-m-4 flex h-[calc(100dvh-2.75rem)] flex-col" style={pageHeight}>
      <Ribbon ctx={ctx} left={showLeft} right={right} dock={dock}
        onLeft={() => inExplorer ? setExplorerLeft(!explorerLeft) : setLeft(!left)}
        onRight={() => setRight(!right)} onDock={() => setDock(!dock)} />
      <div className="relative flex min-h-0 flex-1">
        {showLeft && (
          <nav aria-label={t("Model tree")} className="w-60 shrink-0 overflow-auto border-r border-line bg-panel py-2 text-sm">
            {route.revisionId != null && (
              <div role="tablist" aria-label={t("Left panel")} className="mb-1 flex gap-1 border-b border-line px-2 text-xs">
                {(["tree", "systems"] as const).map((id) => (
                  <button key={id} type="button" role="tab" aria-selected={leftTab === id} onClick={() => setLeftTab(id)}
                    className={`-mb-px border-b-2 px-2 py-1 ${leftTab === id ? "border-accent text-fg" : "border-transparent text-muted hover:text-fg"}`}>
                    {id === "tree" ? t("Models") : t("Systems")}
                  </button>
                ))}
              </div>
            )}
            {leftTab === "systems" && route.revisionId != null ? <SystemsPanel revisionId={route.revisionId} /> : <ModelTree ctx={ctx} />}
          </nav>
        )}
        <div className="min-w-0 flex-1 overflow-auto p-4">
          <Outlet context={showLeft} />
        </div>
        {right && (
          <aside aria-label={t("Properties")} className="absolute inset-y-0 right-0 z-10 w-72 max-w-full shrink-0 overflow-auto border-l border-line bg-panel p-3 text-xs sm:static sm:z-auto">
            <PropertiesPanel revisionId={route.revisionId} />
          </aside>
        )}
        {dock && <CopilotDock ctx={ctx} onClose={() => setDock(false)} />}
      </div>
      <CommandLine ctx={ctx} />
    </div>
  );
}

type Item = { label: string; icon: LucideIcon; to: string | null; reason: string };
type Tab = { id: string; label: string; items: Item[]; note?: string };

function tabs(t: T, { projectId: p, modelId: m, revisionId: r }: RouteContext): Tab[] {
  const project = t("Open a project first.");
  const revision = t("Open a revision first.");
  const model = t("Open a model first.");
  const it = (label: string, icon: LucideIcon, to: string | null, reason: string): Item => ({ label, icon, to, reason });
  return [
    { id: "home", label: t("Home"), items: [
      it(t("Projects"), FolderOpen, "/", ""),
      it(t("Overview"), LayoutDashboard, p ? `/projects/${p}` : null, project),
      it(t("Team"), Users, p ? `/projects/${p}/members` : null, project),
      it(t("Copilot"), Bot, p ? `/projects/${p}/copilot` : null, project),
      it(t("Account"), CircleUser, "/account", ""),
    ] },
    { id: "model", label: t("Model"), items: [
      it(t("3D view"), Box, r ? `/revisions/${r}/explorer` : null, revision),
      it(t("Takeoff"), Sigma, r ? `/revisions/${r}/quantities` : null, revision),
      it(t("Model query"), Search, r ? `/revisions/${r}/query` : null, revision),
      it(t("Timeline"), History, m ? `/models/${m}/revisions` : null, model),
      it(t("New revision"), Upload, m ? `/models/${m}/upload` : null, model),
    ] },
    { id: "quality", label: t("Quality"), items: [it(t("Audit report"), ShieldCheck, r ? `/revisions/${r}/quality` : null, revision)] },
    { id: "coordinate", label: t("Coordinate"), items: [it(t("Clashes"), Waypoints, p ? `/projects/${p}` : null, project)] },
    { id: "calculate", label: t("Calculate"), items: [
      it(t("Calculations"), ClipboardList, p ? `/projects/${p}/calculations` : null, project),
      it(t("Beam check"), Calculator, r ? `/revisions/${r}/explorer` : null, revision),
    ] },
    { id: "docs", label: t("Docs"), items: [], note: t("Project pages: coming in wave 2.") },
  ];
}

function Ribbon({ ctx, left, right, dock, onLeft, onRight, onDock }: {
  ctx: RouteContext; left: boolean; right: boolean; dock: boolean; onLeft: () => void; onRight: () => void; onDock: () => void;
}) {
  const { t } = useT();
  const all = tabs(t, ctx);
  const [active, setActive] = useState("home");
  const tab = all.find((x) => x.id === active) ?? all[0];
  const toggle = "rounded p-1 text-muted hover:bg-raised hover:text-fg aria-expanded:text-accent";
  return (
    <div className="h-[5.25rem] shrink-0 border-b border-line bg-panel">
      <div className="flex h-7 items-end gap-1 border-b border-line px-2">
        <button type="button" className={toggle} aria-expanded={left} aria-label={t("Model tree")} onClick={onLeft}>
          <PanelLeft size={14} aria-hidden />
        </button>
        <div role="tablist" aria-label={t("Ribbon")} className="flex text-xs">
          {all.map((x) => (
            <button
              key={x.id}
              type="button"
              role="tab"
              id={`ribbon-${x.id}`}
              aria-selected={x.id === tab.id}
              aria-controls="ribbon-panel"
              onClick={() => setActive(x.id)}
              className={`-mb-px border-b-2 px-3 py-1 ${x.id === tab.id ? "border-accent font-semibold text-fg" : "border-transparent text-muted hover:text-fg"}`}
            >
              {x.label}
            </button>
          ))}
        </div>
        <button type="button" className={`ml-auto ${toggle}`} aria-expanded={dock} aria-label={t("Copilot dock")} title={`${t("Copilot dock")} (Ctrl/Cmd+J)`} onClick={onDock}>
          <Bot size={14} aria-hidden />
        </button>
        <button type="button" className={toggle} aria-expanded={right} aria-label={t("Properties")} onClick={onRight}>
          <PanelRight size={14} aria-hidden />
        </button>
      </div>
      <div id="ribbon-panel" role="tabpanel" aria-labelledby={`ribbon-${tab.id}`} className="flex h-14 items-stretch gap-1 px-2 py-1">
        {tab.items.map(({ label, icon: Icon, to, reason }) =>
          to ? (
            <NavLink
              key={label}
              to={to}
              end
              className={({ isActive }) =>
                `flex w-20 flex-col items-center justify-center gap-0.5 rounded text-[11px] hover:bg-raised ${isActive ? "bg-raised text-accent" : "text-fg"}`
              }
            >
              <Icon size={18} aria-hidden />
              {label}
            </NavLink>
          ) : (
            <span key={label} aria-disabled="true" title={reason} className="flex w-20 cursor-not-allowed flex-col items-center justify-center gap-0.5 text-[11px] text-ne">
              <Icon size={18} aria-hidden />
              {label}
              <span className="sr-only">{reason}</span>
            </span>
          ),
        )}
        {tab.note && <p className="flex items-center gap-2 px-3 text-xs text-muted"><FileText size={14} aria-hidden />{tab.note}</p>}
      </div>
    </div>
  );
}

const row = "flex w-full items-center gap-1 truncate px-2 py-0.5 text-left hover:bg-raised";

/** Project → models → revisions; a branch loads its children only when opened. */
function ModelTree({ ctx }: { ctx: RouteContext }) {
  const projects = useProjects().data ?? [];
  return (
    <ul>
      {projects.map((p) => (
        <Branch key={p.id} label={p.name} depth={0} startOpen={p.id === ctx.projectId}>
          <ModelBranches projectId={p.id} ctx={ctx} />
        </Branch>
      ))}
    </ul>
  );
}

function ModelBranches({ projectId, ctx }: { projectId: number; ctx: RouteContext }) {
  const { t } = useT();
  const models = useModels(projectId).data;
  if (models && !models.length) return <li className="px-6 text-xs text-muted">{t("No models yet.")}</li>;
  return (
    <>
      {models?.map((m) => (
        <Branch key={m.id} label={m.name} depth={1} startOpen={m.id === ctx.modelId}>
          <RevisionLeaves modelId={m.id} current={ctx.revisionId} />
        </Branch>
      ))}
    </>
  );
}

function RevisionLeaves({ modelId, current }: { modelId: number; current?: number }) {
  const { t } = useT();
  const revisions = useRevisions(modelId).data;
  if (revisions && !revisions.length) return <li className="pl-10 text-xs text-muted">{t("No revisions yet.")}</li>;
  return (
    <>
      {revisions?.map((r) => (
        <li key={r.id}>
          <NavLink
            to={`/revisions/${r.id}/quality`}
            aria-current={r.id === current ? "page" : undefined}
            className={`${row} pl-10 ${r.id === current ? "text-accent" : ""}`}
          >
            {t("Revision {n}", { n: r.seq })}
            <span className="ml-auto font-mono text-[10px] text-muted">{r.schema_name}</span>
          </NavLink>
        </li>
      ))}
    </>
  );
}

function Branch({ label, depth, startOpen, children }: { label: string; depth: number; startOpen: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(startOpen);
  useEffect(() => {
    if (startOpen) setOpen(true); // navigating elsewhere reveals the current branch, never closes one
  }, [startOpen]);
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={row} style={{ paddingLeft: `${0.5 + depth}rem` }}>
        <ChevronRight size={12} aria-hidden className={`shrink-0 transition-transform ${open ? "rotate-90" : ""}`} />
        <span className="truncate">{label}</span>
      </button>
      {open && <ul>{children}</ul>}
    </li>
  );
}

const IFC_CLASS = /^Ifc[A-Za-z0-9]+$/; // also keeps the viewer's class regex free of user-typed metacharacters

/** AutoCAD-style command line; Ctrl/Cmd+K focuses it and lists the commands. */
function CommandLine({ ctx }: { ctx: RouteContext }) {
  const { t } = useT();
  const navigate = useNavigate();
  const { viewer, selected } = useActiveViewer();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(true);
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const fail = (e: unknown) => setMessage(e instanceof Error ? e.message : String(e));
  const run = (typed: string) => {
    setText("");
    setOpen(false);
    const parsed = parseCommand(typed);
    if (!parsed) return setMessage(t("Unknown command: {text}. Press Ctrl+K for the list.", { text: typed.trim() }));
    const { command, arg } = parsed;
    const name = command.aliases[0];
    if (command.needs !== "viewer") {
      const path = commandPath(command.id, ctx);
      if (!path) return setMessage(t("{name} needs an open project, model or revision.", { name }));
      setMessage(name);
      return navigate(path);
    }
    if (!viewer) return setMessage(t("{name} needs an open 3D view: open the 3D model first.", { name }));
    setMessage(name);
    if (command.id === "fit") viewer.fitAll().catch(fail);
    if (command.id === "unisolate") viewer.isolate(null).catch(fail);
    if (command.id === "isolate") {
      if (!selected) return setMessage(t("Select an element first."));
      viewer.isolate([selected]).catch(fail);
    }
    if (command.id === "section") {
      const cut = sectionCut(arg);
      if (cut == null) return setMessage(t("Type SECTION OFF or a height between 1 and 99 percent."));
      viewer.setSection(cut === "off" ? null : { min: [0, 0, 0], max: [100, cut, 100] }); // scene Y is up
    }
    if (command.id === "hide" || command.id === "show") {
      if (!IFC_CLASS.test(arg)) return setMessage(t("Type an IFC class, for example {example}.", { example: `${name} IfcSlab` }));
      viewer.setClassVisibility(arg, command.id === "show").catch(fail);
    }
    if (command.id === "measure") {
      setMessage(t("Pick two points on the model."));
      viewer.setMeasuring((m) => {
        if (!m) return;
        setMessage(t("Distance = {d} m (horizontal {h} m, vertical {v} m)", { d: fmt(m.distance, 3), h: fmt(m.horizontal, 3), v: fmt(m.vertical, 3) }));
        viewer.setMeasuring(null); // like AutoCAD DIST: one distance, then back to the prompt
      });
    }
  };

  const list = suggest(text);
  return (
    <div className="relative h-9 shrink-0 border-t border-line bg-ink text-ink-fg">
      {open && list.length > 0 && (
        <ul aria-label={t("Commands")} className="absolute bottom-full left-0 z-20 max-h-72 w-[min(32rem,100%)] overflow-auto border border-line bg-panel py-1 text-xs text-fg shadow-lg">
          {list.map((c) => {
            const off = c.needs === "viewer" ? !viewer : !commandPath(c.id, ctx);
            return (
              <li key={c.id}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()} // keep focus in the input
                  onClick={() => run(c.aliases[0])}
                  className={`flex w-full gap-3 px-3 py-1 text-left hover:bg-raised ${off ? "text-ne" : ""}`}
                >
                  <span className="w-20 font-mono font-semibold">{c.aliases[0]}</span>
                  <span className="flex-1">{t(c.label)}</span>
                  {off && <span className="text-[10px]">{c.needs === "viewer" ? t("needs a 3D view") : t("needs context")}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <form
        className="flex h-full items-center gap-2 px-3 font-mono text-xs"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) run(text);
        }}
      >
        <Terminal size={14} aria-hidden className="text-hv" />
        <p aria-live="polite" className="max-w-[45%] truncate text-ink-muted" data-testid="command-output">
          {message ?? t("Type a command, or press Ctrl+K for the list.")}
        </p>
        <label className="flex flex-1 items-center gap-2">
          <span className="text-ink-muted">{t("Command:")}</span>
          <input
            ref={input}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onBlur={() => setOpen(false)}
            onKeyDown={(e) => {
              if (e.key !== "Escape") return;
              setOpen(false);
              setText("");
              viewer?.setMeasuring(null);
              input.current?.blur();
            }}
            spellCheck={false}
            autoComplete="off"
            className="h-6 flex-1 rounded bg-white/10 px-2 text-ink-fg outline-none placeholder:text-ink-muted focus-visible:outline focus-visible:outline-1 focus-visible:outline-hv"
            placeholder="FIT, Z E, DI, SECTION 40, HIDE IfcSlab…"
          />
        </label>
        <kbd className="hidden rounded border border-white/20 px-1 text-[10px] text-ink-muted sm:inline">Ctrl K</kbd>
      </form>
    </div>
  );
}
