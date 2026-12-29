import {
  Box, Calculator, ChevronRight, ClipboardList, CircleUser, FileText, FolderOpen, History, LayoutDashboard,
  NotebookText, PanelLeft, PanelRight, Search, ShieldCheck, Sigma, Terminal, Upload, Users, Waypoints, X,
} from "lucide-react";
import { CopilotMark, type IconProps } from "../copilot/CopilotMark";
import { useContext, useEffect, useLayoutEffect, useRef, useState, type ComponentType, type ContextType, type CSSProperties, type ReactElement, type ReactNode } from "react";

type LucideIcon = ComponentType<IconProps>;
import { NavLink, UNSAFE_LocationContext, useLocation, useNavigate, useOutlet } from "react-router";
import { auth } from "../api/client";
import { useModel, useModels, usePages, useProjects, useRevision, useRevisions } from "../api/queries";
import { useT, type T } from "../i18n";
import { btn, fmt } from "../ui";
import { IsActivePageContext, selectElement, setActivePickerPage, useActiveViewer } from "./activeViewer";
import { SystemsPanel } from "./InspectorSystems";
import { PropertiesPanel } from "./PropertiesPanel";
import { CopilotDock } from "./CopilotDock";
import { copilotShortcutLabel, isCopilotShortcut, onMac } from "./copilotShortcut";
import { carryContext, commandPath, parseCommand, routeContext, sectionCut, suggest, type RouteContext } from "./commands";
import { rememberPage, revisionPageKey } from "./keepAlive";
import { closeTab, readTabs, tabKey, TABS_STORAGE, visitTab } from "./tabs";

// Fixed chrome heights so pages sized to the viewport (Explorer, Quality, Copilot) fit between ribbon and command line.
const CHROME = "2.75rem + 1.75rem + 36px + 32px + 2.25rem"; // app header, ribbon rows, open pages, command line
const pageHeight = { "--page-h": `calc(100dvh - (${CHROME}) - 2rem)` } as CSSProperties; // 2rem: centre padding
const WIDE = "(min-width: 80rem)"; // side panels start open only where the centre keeps room for the 3D view

const wide = () => typeof window !== "undefined" && window.matchMedia(WIDE).matches;

/** BIM workspace with a ribbon, model tree, properties and command line. */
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
      if (isCopilotShortcut(e, onMac())) {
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
          <nav aria-label={t("Model tree")} className="panel-enter w-60 shrink-0 overflow-auto border-r border-line/60 bg-panel px-2 py-2 text-[13px] leading-6">
            {route.revisionId != null && (
              <div role="tablist" aria-label={t("Left panel")} className="mb-2 flex gap-1 border-b border-line/60 pb-1 text-xs">
                {(["tree", "systems"] as const).map((id) => (
                  <button key={id} type="button" role="tab" aria-selected={leftTab === id} onClick={() => setLeftTab(id)}
                    className={`rounded-md px-2 py-1 transition-colors hover:bg-raised ${leftTab === id ? "bg-raised font-semibold text-fg" : "text-muted hover:text-fg"}`}>
                    {id === "tree" ? t("Models") : t("Systems")}
                  </button>
                ))}
              </div>
            )}
            {leftTab === "systems" && route.revisionId != null ? <SystemsPanel revisionId={route.revisionId} /> : <ModelTree ctx={ctx} />}
          </nav>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <OpenPages route={route} revisionName={rev && `${rev.model_name} · r${rev.seq}`}>
            <WorkspaceOutlet context={{ ...ctx, showModelTree: showLeft }} />
          </OpenPages>
        </div>
        {right && route.revisionId != null && ( // project-level pages have no properties to show
          <aside aria-label={t("Properties")} className="panel-enter absolute inset-y-0 right-0 z-10 w-72 max-w-full shrink-0 overflow-auto border-l border-line/60 bg-panel p-3 text-[13px] leading-6 sm:static sm:z-auto">
            <PropertiesPanel revisionId={route.revisionId} />
          </aside>
        )}
        {dock && <CopilotDock ctx={ctx} onClose={() => setDock(false)} />}
      </div>
      <CommandLine ctx={ctx} />
    </div>
  );
}

type CachedPage = { key: string; outlet: ReactElement; location: ContextType<typeof UNSAFE_LocationContext> };

function WorkspaceOutlet({ context }: { context: RouteContext & { showModelTree: boolean } }) {
  const location = useContext(UNSAFE_LocationContext);
  const outlet = useOutlet(context);
  const key = outlet && revisionPageKey(location.location.pathname);
  const [pages, setPages] = useState<CachedPage[]>([]);
  const current = pages[0];
  if (key && (current?.key !== key || current.outlet !== outlet || current.location !== location)) {
    setPages(rememberPage(pages, { key, outlet, location }));
  }

  useLayoutEffect(() => {
    setActivePickerPage(key);
    return () => setActivePickerPage(null);
  }, [key]);

  // Keep the DOM order stable when a revisit changes the LRU order.
  const slots = [...pages].sort((a, b) => a.key.localeCompare(b.key));
  return (
    <>
      {slots.map((page) => {
        const active = page.key === key;
        return (
          <div key={page.key} aria-hidden={active ? undefined : true} inert={!active}
            className={active ? undefined : "invisible pointer-events-none absolute inset-4 overflow-clip"}>
            <IsActivePageContext.Provider value={active}>
              {/* A hidden outlet still reads location for deep links such as ?focus and ?finding. */}
              <UNSAFE_LocationContext.Provider value={page.location}>{page.outlet}</UNSAFE_LocationContext.Provider>
            </IsActivePageContext.Provider>
          </div>
        );
      })}
      {!key && outlet}
    </>
  );
}

const PAGE_KINDS: Record<string, [string, LucideIcon]> = {
  "/": ["Projects", FolderOpen],
  "/account": ["Account", CircleUser],
  "/projects/:id": ["Overview", LayoutDashboard],
  "/projects/:id/members": ["Members", Users],
  "/projects/:id/copilot": ["Copilot", CopilotMark],
  "/projects/:id/calculations": ["Calculations", ClipboardList],
  "/projects/:id/pages": ["Pages", NotebookText],
  "/models/:id/upload": ["New revision", Upload],
  "/models/:id/revisions": ["Timeline", History],
  "/revisions/:id/quality": ["Audit report", ShieldCheck],
  "/revisions/:id/explorer": ["3D view", Box],
  "/revisions/:id/quantities": ["Takeoff", Sigma],
  "/revisions/:id/query": ["Model query", Search],
};

const pageKind = (key: string) => PAGE_KINDS[key.split("?", 1)[0].replace(/\/\d+(?=\/|$)/g, "/:id")] ?? ["Page", FileText] as const;
const tabId = (key: string) => `workspace-tab-${encodeURIComponent(key)}`;

function OpenPages({ route, revisionName, children }: { route: RouteContext; revisionName?: string; children: ReactNode }) {
  const { t } = useT();
  const { pathname, search, hash } = useLocation();
  const navigate = useNavigate();
  const href = pathname + search + hash;
  const current = tabKey(href);
  const project = useProjects().data?.find((p) => p.id === route.projectId);
  const model = useModel(route.modelId ?? 0, route.modelId != null).data;
  const pageId = Number(new URLSearchParams(search).get("page"));
  const page = usePages(route.projectId ?? 0, current.includes("?page=")).data?.find((p) => p.id === pageId);
  const name = revisionName ?? model?.name ?? page?.title ?? project?.name;
  const [tabs, setTabs] = useState(() => {
    try { return readTabs(localStorage.getItem(`${TABS_STORAGE}.${auth.scope()}`)); } catch { return []; }
  });

  useLayoutEffect(() => {
    setTabs((previous) => visitTab(previous, { href, name }));
  }, [href, name]);

  useEffect(() => {
    try { localStorage.setItem(`${TABS_STORAGE}.${auth.scope()}`, JSON.stringify(tabs)); } catch { /* tabs still work in memory */ }
  }, [tabs]);

  const close = (key: string) => {
    const next = closeTab(tabs, key, current);
    setTabs(next.tabs);
    if (key !== current) return;
    const target = next.tabs.find((tab) => tabKey(tab.href) === next.active);
    if (next.active) document.getElementById(tabId(next.active))?.focus();
    if (target || current !== "/") void navigate(target?.href ?? "/", { replace: true });
  };

  return (
    <>
      <nav aria-label={t("Open pages")} className="flex h-[36px] shrink-0 items-center gap-0.5 overflow-x-auto border-b border-line/60 bg-panel px-1 [scrollbar-width:none]">
        {/* close buttons may not sit inside a tablist, so it owns the tabs by id instead of wrapping them */}
        <div role="tablist" aria-label={t("Open pages")} aria-owns={tabs.map((tab) => tabId(tabKey(tab.href))).join(" ")} />
        {tabs.map((tab, index) => {
          const key = tabKey(tab.href);
          const [kind, Icon] = pageKind(key);
          const label = tab.name ? `${t(kind)} · ${tab.name}` : t(kind);
          const selected = key === current;
          return (
            <div key={key} onMouseDown={(e) => { if (e.button === 1) e.preventDefault(); }}
              onAuxClick={(e) => { if (e.button === 1) close(key); }}
              className={`group flex h-[30px] min-w-16 max-w-44 shrink-0 items-center rounded-md text-[13px] transition-colors hover:bg-raised ${selected ? "bg-raised text-fg" : "text-muted"}`}>
              <button type="button" role="tab" id={tabId(key)} aria-selected={selected} aria-controls="workspace-page"
                tabIndex={selected || (!tabs.some((x) => tabKey(x.href) === current) && index === 0) ? 0 : -1} title={label}
                className={`flex h-full min-w-0 cursor-pointer items-center gap-1.5 rounded-md px-2.5 focus-visible:outline-offset-[-2px] ${selected ? "font-semibold" : ""}`}
                onClick={() => { if (!selected) void navigate(tab.href); }}
                onKeyDown={(e) => {
                  if (e.key === "Delete") return close(key);
                  const offset = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
                  if (!offset) return;
                  e.preventDefault();
                  document.getElementById(tabId(tabKey(tabs[(index + offset + tabs.length) % tabs.length].href)))?.focus();
                }}>
                <Icon size={14} aria-hidden className="shrink-0" /> <span className="truncate">{label}</span>
              </button>
              <button type="button" aria-label={t("Close {title}", { title: label })} onClick={() => close(key)}
                className={`mr-0.5 cursor-pointer rounded-md p-1 transition-colors hover:bg-line/60 focus-visible:opacity-100 group-hover:opacity-100 pointer-coarse:opacity-100 ${selected ? "" : "opacity-0"}`}>
                <X size={12} aria-hidden />
              </button>
            </div>
          );
        })}
      </nav>
      <div id="workspace-page" role="tabpanel" aria-labelledby={tabId(current)} className="relative min-h-0 flex-1 overflow-auto p-4">
        {children}
      </div>
    </>
  );
}

type Item = { label: string; icon: LucideIcon; to: string | null; reason: string };
type Tab = { id: string; label: string; items: Item[] };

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
      it(t("Copilot"), CopilotMark, p ? `/projects/${p}/copilot` : null, project),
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
    { id: "docs", label: t("Docs"), items: [it(t("Pages"), NotebookText, p ? `/projects/${p}/pages` : null, project)] },
  ];
}

function Ribbon({ ctx, left, right, dock, onLeft, onRight, onDock }: {
  ctx: RouteContext; left: boolean; right: boolean; dock: boolean; onLeft: () => void; onRight: () => void; onDock: () => void;
}) {
  const { t } = useT();
  const all = tabs(t, ctx);
  // A tab the user picks wins while they stay on that page; otherwise the ribbon opens on the page's own group.
  // `at` is read from window.location so a click between a URL change and React's commit still sticks.
  const [chosen, setChosen] = useState<{ id: string; at: string } | null>(null);
  const { pathname } = useLocation();
  const routeTab = all.find((x) => x.items.some((i) => i.to === pathname))?.id;
  const active = chosen?.at === pathname ? chosen.id : routeTab ?? chosen?.id ?? "home";
  const tab = all.find((x) => x.id === active) ?? all[0];
  const toggle = "cursor-pointer rounded-md p-1.5 text-muted transition-colors hover:bg-raised hover:text-fg aria-expanded:text-accent";
  return (
    <div className="shrink-0 bg-panel">
      <div className="flex h-9 items-center gap-1 overflow-x-auto border-b border-line/60 px-2 [scrollbar-width:none]">
        <button type="button" className={toggle} aria-expanded={left} aria-label={t("Model tree")} onClick={onLeft}>
          <PanelLeft size={16} aria-hidden />
        </button>
        <div role="tablist" aria-label={t("Ribbon")} className="flex h-full items-stretch text-[13px]">
          {all.map((x) => (
            <button
              key={x.id}
              type="button"
              role="tab"
              id={`ribbon-${x.id}`}
              aria-selected={x.id === tab.id}
              aria-controls="ribbon-panel"
              onClick={() => setChosen({ id: x.id, at: window.location.pathname })}
              className={`cursor-pointer border-b-2 px-3 transition-colors ${x.id === tab.id ? "border-accent font-semibold text-fg" : "border-transparent text-muted hover:text-fg"}`}
            >
              {x.label}
            </button>
          ))}
        </div>
        <button type="button" className={`ml-auto ${toggle}`} aria-expanded={dock} aria-label={t("Copilot dock")} title={`${t("Copilot dock")} (${copilotShortcutLabel(onMac())})`} onClick={onDock}>
          <CopilotMark size={16} aria-hidden />
        </button>
        <button type="button" className={toggle} aria-expanded={right} aria-label={t("Properties")} onClick={onRight}>
          <PanelRight size={16} aria-hidden />
        </button>
      </div>
      <div id="ribbon-panel" role="tabpanel" aria-labelledby={`ribbon-${tab.id}`} className="flex h-[36px] items-center gap-1 overflow-x-auto border-b border-line/60 px-2 [scrollbar-width:none]">
        {tab.items.map(({ label, icon: Icon, to, reason }) =>
          to ? (
            <NavLink
              key={label}
              to={to}
              end
              className={({ isActive }) =>
                `${btn} shrink-0 whitespace-nowrap text-fg focus-visible:outline-offset-[-2px] ${isActive ? "bg-raised font-semibold" : ""}`
              }
            >
              <Icon size={14} aria-hidden />
              {label}
            </NavLink>
          ) : (
            <span key={label} aria-disabled="true" title={reason} className={`${btn} shrink-0 cursor-not-allowed whitespace-nowrap text-muted hover:bg-transparent`}>
              <Icon size={14} aria-hidden />
              {label}
              <span className="sr-only">{reason}</span>
            </span>
          ),
        )}
      </div>
    </div>
  );
}

const row = "flex w-full cursor-pointer items-center gap-1 truncate rounded-md px-2 py-1 text-left transition-colors hover:bg-raised";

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
        <li key={r.id} className="group flex items-center rounded-md transition-colors hover:bg-raised">
          <NavLink
            to={`/revisions/${r.id}/quality`}
            aria-current={r.id === current ? "page" : undefined}
            className={`${row} min-w-0 flex-1 pl-10 ${r.id === current ? "bg-raised font-medium" : ""}`}
          >
            {t("Revision {n}", { n: r.seq })}
            <span className="ml-auto font-mono text-[10px] text-muted">{r.schema_name}</span>
          </NavLink>
          <NavLink to={`/revisions/${r.id}/explorer`} aria-label={t("3D view")} title={t("3D view")}
            className="mr-0.5 shrink-0 rounded-md p-1 text-muted opacity-0 transition hover:bg-line/60 hover:text-fg group-hover:opacity-100 group-focus-within:opacity-100 pointer-coarse:opacity-100">
            <Box size={13} aria-hidden />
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
      {open && <ul className="panel-enter">{children}</ul>}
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
