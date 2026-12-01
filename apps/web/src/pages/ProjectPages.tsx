import { ChevronRight, Ellipsis, FileText, Info, Plus, Trash2 } from "lucide-react";
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useOutletContext, useParams, useSearchParams } from "react-router";
import type { ProjectPage } from "../api/client";
import { usePageMutations, usePages, useProjects } from "../api/queries";
import { useT } from "../i18n";
import type { RouteContext } from "../shell/commands";
import { Breadcrumb, btn, ErrorState, Q } from "../ui";
import { applySlash, matchingCommands, mentionHref, pageBlocks, pieces, slashQuery, type PageBlock, type SlashCommand } from "./pageMarkdown";

export function ProjectPages() {
  const projectId = Number(useParams().projectId);
  const [params, setParams] = useSearchParams();
  const selected = Number(params.get("page")) || null;
  const q = usePages(projectId);
  const mut = usePageMutations(projectId);
  const project = useProjects().data?.find((p) => p.id === projectId);
  const canWrite = project?.role !== "viewer";
  const { t } = useT();
  const open = (id: number) => setParams({ page: String(id) });
  const create = (parent_id: number | null) =>
    mut.create.mutate({ title: t("Untitled"), body: "", parent_id }, { onSuccess: (p) => open(p.id) });
  const pages = q.data ?? [];
  const trail = pageTrail(pages, selected);
  const page = trail.at(-1);
  const remove = (id: number) => mut.remove.mutate(id, {
    onSuccess: () => {
      if (trail.some((item) => item.id === id)) setParams({});
    },
  });
  const projectCrumbs = [
    { label: t("Projects"), to: "/" },
    { label: project?.name ?? t("Project {id}", { id: projectId }), to: `/projects/${projectId}` },
    { label: t("Pages"), to: `/projects/${projectId}/pages` },
  ];

  return (
    <div className="flex h-[var(--page-h,calc(100dvh-4.5rem))] min-h-[28rem] flex-col gap-4 sm:flex-row">
      <aside aria-label={t("Pages")} className="shrink-0 overflow-auto border-line/60 text-[13px] leading-6 max-sm:max-h-48 max-sm:border-b sm:w-52 sm:border-r sm:pr-2">
        <div className="mb-1 flex items-center justify-between px-1">
          <h2 className="text-xs font-medium text-muted">{t("Pages")}</h2>
          {canWrite && (
            <button type="button" className={btn} onClick={() => create(null)} disabled={mut.create.isPending}>
              <Plus size={14} aria-hidden /> {t("New page")}
            </button>
          )}
        </div>
        {mut.create.isError && <ErrorState error={mut.create.error} />}
        {mut.remove.isError && <ErrorState error={mut.remove.error} />}
        <Q q={q} empty={(d) => d.length === 0 && t("No pages yet.")}>
          {(data) => <Tree pages={data} parent={null} selected={selected} onOpen={open}
            onCreate={canWrite && !mut.create.isPending ? create : undefined}
            onRemove={canWrite && !mut.remove.isPending ? remove : undefined} />}
        </Q>
      </aside>
      <div className="min-h-0 min-w-0 flex-1 overflow-auto px-2 pb-8 sm:px-4">
        <div className="mx-auto w-full max-w-[720px] space-y-7">
          <Breadcrumb items={[...projectCrumbs, ...trail.slice(0, -1).map((p) => ({
            label: p.title, to: `/projects/${projectId}/pages?page=${p.id}`,
          }))]} />
          {page ? <Editor key={page.id} page={page} canWrite={canWrite} /> : (
            <p className="flex items-center gap-2 text-[13px] text-muted">
              <Info size={14} aria-hidden /> {t("Pages are notes. They never change the gate, the score or the findings.")}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function pageTrail(pages: ProjectPage[], selected: number | null): ProjectPage[] {
  const byId = new Map(pages.map((p) => [p.id, p]));
  const trail: ProjectPage[] = [];
  for (let id = selected; id != null && byId.has(id);) {
    const page = byId.get(id)!;
    byId.delete(id);
    trail.unshift(page);
    id = page.parent_id;
  }
  return trail;
}

type TreeProps = {
  pages: ProjectPage[];
  parent: number | null;
  selected: number | null;
  onOpen: (id: number) => void;
  onCreate?: (id: number) => void;
  onRemove?: (id: number) => void;
};

function Tree({ pages, parent, ...actions }: TreeProps) {
  const level = pages.filter((p) => p.parent_id === parent);
  if (!level.length) return null;
  return (
    <ul className={parent == null ? "space-y-0.5" : "ml-3 space-y-0.5"}>
      {level.map((p) => (
        <TreeItem key={p.id} page={p} hasChildren={pages.some((child) => child.parent_id === p.id)} {...actions}>
          <Tree pages={pages} parent={p.id} {...actions} />
        </TreeItem>
      ))}
    </ul>
  );
}

type TreeItemProps = Omit<TreeProps, "pages" | "parent"> & { page: ProjectPage; hasChildren: boolean; children: ReactNode };
const rowAction = "shrink-0 rounded-md p-1 text-muted opacity-0 transition hover:bg-line/60 hover:text-fg group-hover:opacity-100 group-focus-within:opacity-100 pointer-coarse:opacity-100";

function TreeItem({ page, selected, hasChildren, children, onOpen, onCreate, onRemove }: TreeItemProps) {
  const { t } = useT();
  const [expanded, setExpanded] = useState(true);
  const [menu, setMenu] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const current = selected === page.id;
  const closeMenu = () => { setMenu(false); setConfirming(false); };
  return (
    <li>
      <div onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) closeMenu(); }}
        onKeyDown={(e) => { if (menu && e.key === "Escape") { closeMenu(); menuButton.current?.focus(); } }}>
        <div className={`group flex min-w-0 items-center gap-0.5 rounded-md px-1 transition-colors hover:bg-raised ${current ? "bg-raised font-medium" : ""}`}>
          {hasChildren ? (
            <button type="button" aria-label={t(expanded ? "Collapse {title}" : "Expand {title}", { title: page.title })}
              aria-expanded={expanded} className="rounded-md p-0.5 text-muted transition-colors hover:bg-line/60" onClick={() => setExpanded(!expanded)}>
              <ChevronRight size={12} aria-hidden className={`transition-transform ${expanded ? "rotate-90" : ""}`} />
            </button>
          ) : <span className="w-4 shrink-0" />}
          <button type="button" aria-current={current ? "page" : undefined} title={page.title} onClick={() => onOpen(page.id)}
            className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md text-left">
            <FileText size={13} aria-hidden className="shrink-0 text-muted" />
            <span className="truncate">{page.title}</span>
          </button>
          {onCreate && <button type="button" aria-label={t("New subpage")} title={t("New subpage")} className={rowAction}
            onClick={() => { setExpanded(true); onCreate(page.id); }}><Plus size={14} aria-hidden /></button>}
          {onRemove && <button ref={menuButton} type="button" aria-label={t("Page actions for {title}", { title: page.title })}
            aria-expanded={menu} className={rowAction} onClick={() => menu ? closeMenu() : setMenu(true)}><Ellipsis size={14} aria-hidden /></button>}
        </div>
        {menu && onRemove && (
          <div className="my-1 flex justify-end">
            <button type="button" onClick={() => confirming ? (closeMenu(), onRemove(page.id)) : setConfirming(true)}
              className={`${btn} text-sev-critical`}><Trash2 size={14} aria-hidden /> {confirming ? t("Delete with subpages?") : t("Delete")}</button>
          </div>
        )}
      </div>
      {expanded && hasChildren && children}
    </li>
  );
}

const SAVE_DELAY = 1500;

function usePageDraft(page: ProjectPage, canWrite: boolean) {
  const { update } = usePageMutations(page.project_id);
  const { mutate, isPending, isError, variables, error } = update;
  const [title, setTitle] = useState<string | null>(null);
  const [body, setBody] = useState<string | null>(null);
  const titleText = title ?? page.title;
  const bodyText = body ?? page.body;
  const saved = update.data ?? page;
  const validTitle = titleText.trim() || saved.title;
  const matches = (draft: { title?: string | null; body?: string | null } | undefined) => draft?.title === validTitle && draft.body === bodyText;
  const unsent = !matches(isPending ? variables?.patch : saved);
  const failed = isError && matches(variables?.patch);
  const save = useCallback(() => {
    if (!canWrite) return;
    if (titleText !== validTitle) setTitle(validTitle);
    if (unsent) mutate({ id: page.id, patch: { title: validTitle, body: bodyText } });
  }, [bodyText, canWrite, mutate, page.id, titleText, unsent, validTitle]);

  useEffect(() => {
    if (!canWrite || !unsent || failed) return;
    const timer = setTimeout(save, SAVE_DELAY);
    return () => clearTimeout(timer);
  }, [canWrite, failed, save, unsent]);

  return { title: titleText, body: bodyText, setTitle, setBody, save, error: failed ? error : null, saving: isPending || unsent };
}

function Editor({ page, canWrite }: { page: ProjectPage; canWrite: boolean }) {
  const { t } = useT();
  const { title, body, setTitle, setBody, save, error, saving } = usePageDraft(page, canWrite);
  const [editing, setEditing] = useState(false);
  const view = useRef<HTMLElement>(null);
  const restoreFocus = useRef(false);
  const edit = () => { if (canWrite) setEditing(true); };
  const stop = (focus = false) => {
    save();
    restoreFocus.current = focus;
    setEditing(false);
  };

  useLayoutEffect(() => {
    if (!editing && restoreFocus.current) {
      restoreFocus.current = false;
      view.current?.focus();
    }
  }, [editing]);

  useEffect(() => {
    if (!canWrite) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing) return;
      const key = e.key.toLowerCase();
      if ((e.metaKey || e.ctrlKey) && key === "s") {
        e.preventDefault();
        save();
      } else if (!editing && key === "e" && !e.metaKey && !e.ctrlKey && !e.altKey &&
        !(e.target instanceof HTMLElement && e.target.closest("input,textarea,select,[contenteditable]"))) {
        e.preventDefault();
        setEditing(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canWrite, editing, save]);

  return (
    <div className="space-y-4">
      <header className="flex items-start gap-2">
        <h1 className="min-w-0 flex-1 text-[32px] leading-tight font-semibold tracking-tight">
          {canWrite ? <input aria-label={t("Page title")} className="w-full rounded-md bg-transparent placeholder:text-muted"
            value={title} placeholder={t("Untitled")} maxLength={200} onChange={(e) => setTitle(e.target.value)} onBlur={save} /> : title}
        </h1>
        {canWrite && <span role="status" className="shrink-0 pt-1.5 text-xs text-muted">{error ? t("Save failed") : saving ? t("Saving…") : t("Saved")}</span>}
      </header>
      {error && <ErrorState error={error} retry={save} />}
      {editing && canWrite ? <SlashTextarea value={body} onChange={setBody} onBlur={() => stop()} onEscape={() => stop(true)} /> : (
        <article ref={view} aria-label={t("Preview")} aria-keyshortcuts={canWrite ? "E" : undefined} tabIndex={canWrite ? 0 : undefined}
          className={`min-h-24 rounded-md ${canWrite ? "cursor-text" : ""}`}
          onClick={(e) => { if (!(e.target instanceof Element && e.target.closest("a,button,input"))) edit(); }}
          onKeyDown={(e) => { if (canWrite && e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); edit(); } }}>
          <Rendered body={body} projectId={page.project_id} />
        </article>
      )}
    </div>
  );
}

function SlashTextarea({ value, onChange, onBlur, onEscape }: { value: string; onChange: (v: string) => void; onBlur: () => void; onEscape: () => void }) {
  const { t } = useT();
  const ref = useRef<HTMLTextAreaElement>(null);
  const [caret, setCaret] = useState(value.length);
  const [active, setActive] = useState(0);
  const [pendingCaret, setPendingCaret] = useState<number | null>(null);
  const query = slashQuery(value, caret);
  const options = query == null ? [] : matchingCommands(query);

  useLayoutEffect(() => {
    const input = ref.current;
    input?.focus();
    if (input) input.setSelectionRange(input.value.length, input.value.length);
  }, []);

  useEffect(() => {
    if (pendingCaret == null || !ref.current) return;
    ref.current.setSelectionRange(pendingCaret, pendingCaret);
    setCaret(pendingCaret);
    setPendingCaret(null);
  }, [pendingCaret]);

  const pick = (command: SlashCommand) => {
    const next = applySlash(value, caret, command);
    onChange(next.text);
    setPendingCaret(next.caret);
    ref.current?.focus();
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onEscape();
      return;
    }
    if (!options.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i + (e.key === "ArrowDown" ? 1 : options.length - 1)) % options.length);
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      pick(options[Math.min(active, options.length - 1)]);
    }
  };

  return (
    <div className="relative grid min-h-24 text-[15px] leading-7">
      {/* Mirror the editor's wrapping so it grows with content and column width. */}
      <div aria-hidden className="invisible col-start-1 row-start-1 min-w-0 break-words whitespace-pre-wrap">{value}{" "}</div>
      <textarea
        ref={ref}
        aria-label={t("Page body (Markdown)")}
        placeholder={t("Type / for headings, lists, checklists, tables, dividers and callouts. Mention @calc:ID, @finding:ID, @element:GlobalId or @clash:ID.")}
        className="col-start-1 row-start-1 min-w-0 resize-none overflow-hidden rounded-md bg-transparent font-sans placeholder:text-muted"
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setCaret(e.target.selectionStart);
          setActive(0);
        }}
        onSelect={(e) => setCaret(e.currentTarget.selectionStart)}
        onBlur={onBlur}
        onKeyDown={onKey}
      />
      {options.length > 0 && (
        <ul role="listbox" aria-label={t("Insert block")} className="absolute left-0 top-8 z-10 w-48 rounded-md border border-line/60 bg-panel p-1 text-[13px] shadow-sm">
          {options.map((c, i) => (
            <li
              key={c.id}
              role="option"
              aria-selected={i === active}
              className="cursor-pointer rounded-md px-2 py-1 transition-colors hover:bg-raised aria-selected:bg-raised aria-selected:font-medium"
              onMouseDown={(e) => (e.preventDefault(), pick(c))}
            >
              {t(c.label)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Markdown → React elements; text is only ever a React child, never HTML. */
function Rendered({ body, projectId }: { body: string; projectId: number }) {
  const { t } = useT();
  const ctx = useOutletContext<RouteContext | undefined>();
  const line = (s: string) => <Line text={s} projectId={projectId} revisionId={ctx?.revisionId} />;
  const blocks = pageBlocks(body);
  if (!blocks.length) return <p className="text-sm text-muted">{t("Empty page.")}</p>;
  return <div className="space-y-3 text-[15px] leading-7 wrap-anywhere">{blocks.map((b, i) => <Block key={i} b={b} line={line} />)}</div>;
}

function Block({ b, line }: { b: PageBlock; line: (s: string) => ReactNode }) {
  switch (b.kind) {
    case "h":
      return b.level === 1 ? <h2 className="text-xl font-semibold">{line(b.text)}</h2> : b.level === 2 ? <h3 className="text-lg font-semibold">{line(b.text)}</h3> : <h4 className="font-semibold">{line(b.text)}</h4>;
    case "hr":
      return <hr className="border-line" />;
    case "ul":
    case "ol": {
      const items = b.items.map((s, j) => <li key={j}>{line(s)}</li>);
      return b.kind === "ol" ? <ol className="list-decimal space-y-1 pl-6">{items}</ol> : <ul className="list-disc space-y-1 pl-6">{items}</ul>;
    }
    case "check":
      return (
        <ul className="space-y-1">
          {b.items.map((it, j) => (
            <li key={j} className="flex items-start gap-2">
              <input type="checkbox" checked={it.done} readOnly disabled className="mt-1.5 accent-accent" />
              <span className={it.done ? "text-muted line-through" : undefined}>{line(it.text)}</span>
            </li>
          ))}
        </ul>
      );
    case "table": {
      const [head, ...rows] = b.rows;
      return (
        <div className="overflow-auto">
          <table className="data-table">
            <thead><tr>{head.map((c, j) => <th key={j}>{line(c)}</th>)}</tr></thead>
            <tbody>{rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{line(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    }
    case "callout":
      return (
        <aside className="flex gap-2 rounded-md border-l-4 border-accent bg-raised px-3 py-2">
          <Info size={16} aria-hidden className="mt-1.5 shrink-0 text-accent" />
          <div>{b.lines.map((s, j) => <Fragment key={j}>{j > 0 && <br />}{line(s)}</Fragment>)}</div>
        </aside>
      );
    case "p":
      return <p>{b.lines.map((s, j) => <Fragment key={j}>{j > 0 && <br />}{line(s)}</Fragment>)}</p>;
  }
}

function Line({ text, projectId, revisionId }: { text: string; projectId: number; revisionId?: number }) {
  const { t } = useT();
  return (
    <>
      {pieces(text).map((p, i) => {
        if (p.kind !== "mention") {
          if (p.kind === "b") return <strong key={i}>{p.text}</strong>;
          if (p.kind === "code") return <code key={i} className="rounded bg-raised px-1 font-mono text-[0.85em]">{p.text}</code>;
          return <Fragment key={i}>{p.text}</Fragment>;
        }
        const label = `${p.type}:${p.type === "element" ? p.id.slice(0, 8) : p.id}`;
        const chip = "mx-0.5 inline-flex items-center rounded-full border border-line/60 bg-panel px-2 align-baseline font-mono text-xs leading-5";
        const to = mentionHref(p.type, p.id, { projectId, revisionId });
        return to ? (
          <Link key={i} to={to} title={`@${p.type}:${p.id}`} className={chip + " text-accent hover:border-accent"}>@{label}</Link>
        ) : (
          <span key={i} title={t("Open a revision first.")} className={chip + " text-muted"}>@{label}</span>
        );
      })}
    </>
  );
}
