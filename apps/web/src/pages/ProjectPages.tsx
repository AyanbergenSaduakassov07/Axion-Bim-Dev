import { FilePlus, FileText, Info, Plus, Save, Trash2 } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useOutletContext, useParams, useSearchParams } from "react-router";
import type { ProjectPage } from "../api/client";
import { usePageMutations, usePages, useProjects } from "../api/queries";
import { useT } from "../i18n";
import type { RouteContext } from "../shell/commands";
import { btn, btnPrimary, ErrorState, input, Q } from "../ui";
import { applySlash, matchingCommands, mentionHref, pageBlocks, pieces, slashQuery, type PageBlock, type SlashCommand } from "./pageMarkdown";

/** Notion-style project pages (P24 U3): a page tree, a Markdown editor with `/` commands and a live preview. */
export function ProjectPages() {
  const projectId = Number(useParams().projectId);
  const [params, setParams] = useSearchParams();
  const selected = Number(params.get("page")) || null;
  const q = usePages(projectId);
  const mut = usePageMutations(projectId);
  const role = useProjects().data?.find((p) => p.id === projectId)?.role;
  const canWrite = role !== "viewer";
  const { t } = useT();
  const open = (id: number) => setParams({ page: String(id) });
  const create = (parent_id: number | null) =>
    mut.create.mutate({ title: t("Untitled"), body: "", parent_id }, { onSuccess: (p) => open(p.id) });

  return (
    <div className="flex h-[var(--page-h,calc(100dvh-4.5rem))] min-h-[28rem] gap-3">
      <aside aria-label={t("Pages")} className="flex w-56 shrink-0 flex-col gap-2 rounded-md border border-line bg-panel p-2 text-sm">
        <div className="flex items-center justify-between">
          <h1 className="font-mono text-[11px] font-medium uppercase tracking-[0.16em] text-muted">{t("Pages")}</h1>
          {canWrite && (
            <button type="button" className={btn + " h-7 px-2"} onClick={() => create(null)} disabled={mut.create.isPending}>
              <Plus size={14} aria-hidden /> {t("New page")}
            </button>
          )}
        </div>
        {mut.create.isError && <ErrorState error={mut.create.error} />}
        <Q q={q} empty={(d) => d.length === 0 && t("No pages yet.")}>
          {(pages) => <Tree pages={pages} parent={null} selected={selected} onOpen={open} />}
        </Q>
      </aside>
      <div className="min-w-0 flex-1">
        {selected && q.data?.some((p) => p.id === selected) ? (
          <Editor
            key={selected}
            page={q.data.find((p) => p.id === selected)!}
            canWrite={canWrite}
            onSubpage={() => create(selected)}
            onDeleted={() => setParams({})}
          />
        ) : (
          <p className="flex items-center gap-2 p-4 text-sm text-muted">
            <Info size={14} aria-hidden /> {t("Pages are notes. They never change the gate, the score or the findings.")}
          </p>
        )}
      </div>
    </div>
  );
}

function Tree({ pages, parent, selected, onOpen }: { pages: ProjectPage[]; parent: number | null; selected: number | null; onOpen: (id: number) => void }) {
  const level = pages.filter((p) => p.parent_id === parent);
  if (!level.length) return null;
  return (
    <ul className={parent == null ? "space-y-0.5" : "ml-3 space-y-0.5 border-l border-line pl-1"}>
      {level.map((p) => (
        <li key={p.id}>
          <button
            type="button"
            aria-current={p.id === selected ? "page" : undefined}
            onClick={() => onOpen(p.id)}
            className="flex w-full items-center gap-1.5 truncate rounded px-1.5 py-0.5 text-left hover:bg-raised aria-[current=page]:bg-raised aria-[current=page]:text-accent"
          >
            <FileText size={13} aria-hidden className="shrink-0" />
            <span className="truncate">{p.title}</span>
          </button>
          <Tree pages={pages} parent={p.id} selected={selected} onOpen={onOpen} />
        </li>
      ))}
    </ul>
  );
}

function Editor({ page, canWrite, onSubpage, onDeleted }: { page: ProjectPage; canWrite: boolean; onSubpage: () => void; onDeleted: () => void }) {
  const { t } = useT();
  const mut = usePageMutations(page.project_id);
  const [title, setTitle] = useState(page.title);
  const [body, setBody] = useState(page.body);
  const [confirming, setConfirming] = useState(false);
  const dirty = title.trim() !== page.title || body !== page.body;
  const save = () => mut.update.mutate({ id: page.id, patch: { title: title.trim() || page.title, body } });

  return (
    <div className="flex h-full flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label={t("Page title")}
          className={input + " h-9 min-w-48 flex-1 text-base font-semibold"}
          value={title}
          maxLength={200}
          readOnly={!canWrite}
          onChange={(e) => setTitle(e.target.value)}
        />
        {canWrite && (
          <>
            <button type="button" className={btnPrimary} onClick={save} disabled={!dirty || mut.update.isPending}>
              <Save size={14} aria-hidden /> {dirty ? t("Save") : t("Saved")}
            </button>
            <button type="button" className={btn} onClick={onSubpage}>
              <FilePlus size={14} aria-hidden /> {t("New subpage")}
            </button>
            <button
              type="button"
              className={btn + (confirming ? " border-sev-critical text-sev-critical" : "")}
              onClick={() => (confirming ? mut.remove.mutate(page.id, { onSuccess: onDeleted }) : setConfirming(true))}
              onBlur={() => setConfirming(false)}
            >
              <Trash2 size={14} aria-hidden /> {confirming ? t("Delete with subpages?") : t("Delete")}
            </button>
          </>
        )}
      </div>
      {(mut.update.isError || mut.remove.isError) && <ErrorState error={(mut.update.error ?? mut.remove.error)!} />}
      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-2">
        {canWrite && <SlashTextarea value={body} onChange={setBody} onSave={() => dirty && save()} />}
        <article aria-label={t("Preview")} className="min-h-0 overflow-auto rounded-md border border-line bg-panel p-4">
          <Rendered body={body} projectId={page.project_id} />
        </article>
      </div>
    </div>
  );
}

function SlashTextarea({ value, onChange, onSave }: { value: string; onChange: (v: string) => void; onSave: () => void }) {
  const { t } = useT();
  const ref = useRef<HTMLTextAreaElement>(null);
  const [caret, setCaret] = useState(0);
  const [active, setActive] = useState(0);
  const [pendingCaret, setPendingCaret] = useState<number | null>(null);
  const query = slashQuery(value, caret);
  const options = query == null ? [] : matchingCommands(query);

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
    if ((e.metaKey || e.ctrlKey) && e.key === "s") return e.preventDefault(), onSave();
    if (!options.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i + (e.key === "ArrowDown" ? 1 : options.length - 1)) % options.length);
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      pick(options[Math.min(active, options.length - 1)]);
    } else if (e.key === "Escape") setCaret(-1);
  };

  return (
    <div className="relative min-h-[16rem]">
      <textarea
        ref={ref}
        aria-label={t("Page body (Markdown)")}
        placeholder={t("Type / for headings, lists, checklists, tables, dividers and callouts. Mention @calc:ID, @finding:ID, @element:GlobalId or @clash:ID.")}
        className="h-full w-full resize-none rounded-md border border-line bg-bg p-3 font-mono text-[13px] leading-6 placeholder:text-muted"
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setCaret(e.target.selectionStart);
          setActive(0);
        }}
        onSelect={(e) => setCaret(e.currentTarget.selectionStart)}
        onKeyDown={onKey}
      />
      {options.length > 0 && (
        <ul role="listbox" aria-label={t("Insert block")} className="absolute left-3 top-10 z-10 w-48 rounded-md border border-line bg-panel py-1 text-sm shadow-lg">
          {options.map((c, i) => (
            <li
              key={c.id}
              role="option"
              aria-selected={i === active}
              className="cursor-pointer px-3 py-1 aria-selected:bg-raised aria-selected:text-accent"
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
  return <div className="space-y-3 text-[15px] leading-7">{blocks.map((b, i) => <Block key={i} b={b} line={line} />)}</div>;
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
          <table className="w-full border-collapse text-sm">
            <thead><tr>{head.map((c, j) => <th key={j} className="border border-line bg-raised px-2 py-1 text-left font-medium">{line(c)}</th>)}</tr></thead>
            <tbody>{rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k} className="border border-line px-2 py-1">{line(c)}</td>)}</tr>)}</tbody>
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
        const chip = "mx-0.5 inline-flex items-center rounded-full border border-line bg-raised px-2 align-baseline font-mono text-xs leading-5";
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
