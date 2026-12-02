import { ChevronDown, ChevronRight } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Finding, FindingGroup, Issue } from "../api/client";
import { FINDINGS_PAGE, useFindingGroups, useFindings, type FindingQuery } from "../api/queries";
import { tokenLabel, useT } from "../i18n";
import { Empty, input, Q, Severity, Status } from "../ui";
import { IssueCell } from "./IssueControls";
import { ISSUE_STATES, isOverdue, stateOf, todayIso } from "./issues";

const FILTERS = ["severity", "status", "category", "rule_id"] as const;
type FilterKey = (typeof FILTERS)[number];
const LABEL: Record<FilterKey, string> = { severity: "Severity", status: "Status", category: "Category", rule_id: "Rule" };

type Issues = Map<string, Issue>;
const OVERDUE = "overdue";

function matchesIssue(i: Issue | undefined, state: string, assignee: string, today: string) {
  if (state === OVERDUE ? !isOverdue(i, today) : state && stateOf(i) !== state) return false;
  return !assignee || (i?.assignee ?? "") === assignee;
}

const groupKey = (g: FindingGroup) => `${g.rule_id}|${g.severity}|${g.status}|${g.category}`;

/** Findings grouped per rule; a group pages its findings (50 at a time) only when expanded. */
export function FindingsTable({
  auditId,
  selected,
  onSelect,
  toolbar,
  issues,
}: {
  auditId: number;
  selected: string | null;
  onSelect: (finding: Finding | null) => void;
  /** Extra controls that act on the findings currently loaded in the open groups. */
  toolbar?: (rows: Finding[]) => ReactNode;
  /** Triage state by identity_key; omit to hide the issue column. */
  issues?: Issues;
}) {
  const { t } = useT();
  const [globalId, setGlobalId] = useState("");
  const groups = useFindingGroups(auditId, { global_id: globalId.trim() });
  const [filters, setFilters] = useState<Partial<Record<FilterKey, string>>>({});
  const [issueState, setIssueState] = useState("");
  const [assignee, setAssignee] = useState("");
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [loaded, setLoaded] = useState<Readonly<Record<string, Finding[]>>>({});
  const shown = useMemo(() => (groups.data ?? []).filter((g) => FILTERS.every((k) => !filters[k] || g[k] === filters[k])), [groups.data, filters]);
  const options = useMemo(
    () => Object.fromEntries(FILTERS.map((k) => [k, [...new Set((groups.data ?? []).map((g) => g[k]))].sort()])) as Record<FilterKey, string[]>,
    [groups.data],
  );
  const assignees = useMemo(() => [...new Set([...(issues?.values() ?? [])].map((i) => i.assignee ?? ""))].filter(Boolean).sort(), [issues]);
  const total = (groups.data ?? []).reduce((s, g) => s + g.n, 0);
  const count = shown.reduce((s, g) => s + g.n, 0);
  const toggle = (k: string) => setOpen((o) => new Set(o.has(k) ? [...o].filter((x) => x !== k) : [...o, k]));
  const setRows = (k: string, rows: Finding[]) => setLoaded((l) => (l[k] === rows ? l : { ...l, [k]: rows }));
  const keep = useCallback(
    (f: Finding) => !issues || matchesIssue(issues.get(f.identity_key), issueState, assignee, todayIso()),
    [issues, issueState, assignee],
  );
  const rows = useMemo(() => shown.filter((g) => open.has(groupKey(g))).flatMap((g) => loaded[groupKey(g)] ?? []), [shown, open, loaded]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-end gap-2 border-b border-line p-2">
        {FILTERS.map((k) => (
          <label key={k} className="text-xs text-muted">
            <span className="block">{t(LABEL[k])}</span>
            <select className={`${input} max-w-44 text-fg`} value={filters[k] ?? ""} onChange={(e) => setFilters({ ...filters, [k]: e.target.value || undefined })}>
              <option value="">{t("All")}</option>
              {options[k].map((o) => (
                <option key={o} value={o}>{k === "rule_id" ? o : tokenLabel(t, o)}</option>
              ))}
            </select>
          </label>
        ))}
        {issues && (
          <>
            <label className="text-xs text-muted">
              <span className="block">{t("Issue state")}</span>
              <select className={`${input} text-fg`} value={issueState} onChange={(e) => setIssueState(e.target.value)}>
                <option value="">{t("All")}</option>
                {[...ISSUE_STATES, OVERDUE].map((s) => (
                  <option key={s} value={s}>{tokenLabel(t, s)}</option>
                ))}
              </select>
            </label>
            {assignees.length > 0 && (
              <label className="text-xs text-muted">
                <span className="block">{t("Assignee")}</span>
                <select className={`${input} max-w-36 text-fg`} value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                  <option value="">{t("All")}</option>
                  {assignees.map((a) => (
                    <option key={a} value={a}>{a}</option>
                  ))}
                </select>
              </label>
            )}
          </>
        )}
        <label className="text-xs text-muted">
          <span className="block">{t("GlobalId")}</span>
          <input type="search" className={`${input} w-56 font-mono text-fg`} value={globalId} onChange={(e) => setGlobalId(e.target.value)} />
        </label>
        {toolbar?.(rows)}
        <span className="ml-auto pb-1.5 text-xs text-muted" aria-live="polite" data-testid="finding-count">
          {t("{n} of {total} findings", { n: count, total })}
        </span>
      </div>
      <div role="list" aria-label={t("Findings")} className="min-h-64 flex-1 overflow-y-auto text-[13px]">
        <Q q={groups} rows={4}>
          {() =>
            shown.length === 0 ? (
              <Empty>{total === 0 ? t("No open issues: nothing failed, warned or errored in this audit.") : t("No findings match the filters.")}</Empty>
            ) : (
              shown.map((g) => {
                const k = groupKey(g);
                const on = open.has(k);
                return (
                  <div key={k} role="listitem" className="border-b border-line/60">
                    <button
                      aria-expanded={on}
                      onClick={() => toggle(k)}
                      className="flex w-full cursor-pointer items-center gap-2 px-2 py-1.5 text-left hover:bg-raised"
                    >
                      {on ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                      <span className="w-24 shrink-0"><Severity value={g.severity} /></span>
                      <span className="w-28 shrink-0"><Status value={g.status} /></span>
                      <span className="w-40 shrink-0 truncate" title={g.source?.label}>{g.rule_id}</span>
                      <span className="w-14 shrink-0 text-right tabular-nums">{g.n}</span>
                      <span className="min-w-0 flex-1 truncate text-muted" title={g.message}>{g.message}</span>
                    </button>
                    {on && (
                      <GroupRows
                        auditId={auditId}
                        group={g}
                        globalId={globalId.trim()}
                        selected={selected}
                        onSelect={onSelect}
                        onRows={(rs) => setRows(k, rs)}
                        issues={issues}
                        keep={keep}
                      />
                    )}
                  </div>
                );
              })
            )
          }
        </Q>
      </div>
    </div>
  );
}

function GroupRows({
  auditId, group, globalId, selected, onSelect, onRows, issues, keep,
}: {
  auditId: number;
  group: FindingGroup;
  globalId: string;
  selected: string | null;
  onSelect: (f: Finding | null) => void;
  onRows: (rows: Finding[]) => void;
  issues?: Issues;
  keep: (f: Finding) => boolean;
}) {
  const { t } = useT();
  const [page, setPage] = useState(0);
  const query: FindingQuery = { rule: group.rule_id, severity: group.severity, status: group.status, category: group.category, global_id: globalId };
  const q = useFindings(auditId, query, { page });
  const rows = useMemo(() => (q.data ?? []).filter(keep), [q.data, keep]);
  useEffect(() => onRows(rows), [rows, onRows]);
  const last = Math.ceil(group.n / FINDINGS_PAGE) - 1;
  const onKey = (f: Finding) => (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect(f);
    } else if (e.key === "Escape") onSelect(null);
  };
  return (
    <div className="pb-1 pl-6">
      <Q q={q} rows={3}>
        {() =>
          rows.map((f) => (
            <div
              key={f.identity_key}
              role="row"
              tabIndex={0}
              aria-selected={f.identity_key === selected}
              onClick={() => onSelect(f)}
              onKeyDown={onKey(f)}
              className={`flex h-8 cursor-pointer items-center border-t border-line/40 ${f.identity_key === selected ? "bg-raised outline outline-1 -outline-offset-1 outline-accent" : "hover:bg-raised"}`}
            >
              <Cell w="w-28">{f.ifc_class ?? "—"}</Cell>
              <Cell w="w-28" title={f.element_name ?? undefined}>{f.element_name ?? "—"}</Cell>
              <Cell w="w-52" mono>{f.global_id ?? t("model")}</Cell>
              {issues && <Cell w="w-60"><IssueCell issue={issues.get(f.identity_key)} /></Cell>}
              <Cell w="flex-1" title={f.message}>{f.message}</Cell>
            </div>
          ))
        }
      </Q>
      {last > 0 && (
        <div className="flex items-center gap-2 px-2 pt-1 text-xs text-muted">
          <button className="cursor-pointer disabled:opacity-40" disabled={page === 0} onClick={() => setPage(page - 1)}>{t("Previous")}</button>
          <span>{page * FINDINGS_PAGE + 1}–{Math.min((page + 1) * FINDINGS_PAGE, group.n)} / {group.n}</span>
          <button className="cursor-pointer disabled:opacity-40" disabled={page >= last} onClick={() => setPage(page + 1)}>{t("Next")}</button>
        </div>
      )}
    </div>
  );
}

function Cell({ w, mono, title, children }: { w: string; mono?: boolean; title?: string; children: ReactNode }) {
  return (
    <div role="gridcell" title={title} className={`${w} min-w-0 shrink-0 truncate px-2 ${mono ? "font-mono" : ""}`}>
      {children}
    </div>
  );
}
