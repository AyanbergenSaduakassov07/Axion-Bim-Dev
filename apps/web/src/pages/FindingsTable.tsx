import { ChevronDown, ChevronRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client";
import type { Finding, Issue } from "../api/client";
import { FINDINGS_PAGE, useFindingGroups, useFindings, type FindingQuery } from "../api/queries";
import { backendLang, tokenLabel, useT } from "../i18n";
import { Empty, input, Q, SEVERITIES, Severity, Status } from "../ui";
import { splitRuleGroups, toggleRule, type FindingRule } from "./findings/rule-groups";
import { IssueCell } from "./IssueControls";
import { ISSUE_STATES, isOverdue, stateOf, todayIso } from "./issues";
import { elementLabel, GlobalIdCopy } from "./element-label";

const FILTERS = ["severity", "status", "category", "rule_id"] as const;
type FilterKey = (typeof FILTERS)[number];
const LABEL: Record<FilterKey, string> = { severity: "Severity", status: "Status", category: "Category", rule_id: "Rule" };

type Issues = Map<string, Issue>;
const OVERDUE = "overdue";

function matchesIssue(i: Issue | undefined, state: string, assignee: string, today: string) {
  if (state === OVERDUE ? !isOverdue(i, today) : state && stateOf(i) !== state) return false;
  return !assignee || (i?.assignee ?? "") === assignee;
}

const MAX_OPEN_RULES = Math.floor(200 / FINDINGS_PAGE);
const EMPTY_ROWS: Finding[] = [];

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
  const { lang, t } = useT();
  const [search, setSearch] = useSearchParams();
  const rules = search.getAll("rule");
  const prefixes = search.getAll("rulePrefix").filter(Boolean);
  const scoped = rules.length > 0 || prefixes.length > 0;
  const inScope = (group: { rule_id: string }) =>
    !scoped || rules.includes(group.rule_id) || prefixes.some((prefix) => group.rule_id.startsWith(prefix));
  const [globalId, setGlobalId] = useState("");
  const [filters, setFilters] = useState<Partial<Record<FilterKey, string>>>({});
  const [issueState, setIssueState] = useState("");
  const [assignee, setAssignee] = useState("");
  const [open, setOpen] = useState<string[]>([]);
  const [exportOpen, setExportOpen] = useState(false);
  const [loaded, setLoaded] = useState<ReadonlyMap<string, Finding[]>>(new Map());
  const scope: FindingQuery = { global_id: globalId.trim(), severity: filters.severity, status: filters.status, category: filters.category };
  const facets = useFindingGroups(auditId, { global_id: scope.global_id });
  const params = new URLSearchParams({ lang: backendLang(lang) });
  for (const [key, value] of Object.entries({ ...scope, rule: filters.rule_id })) {
    if (value) params.set(key, value);
  }
  const scopeKey = params.toString();
  const groups = useQuery({
    // Policy, stage, and waiver changes already invalidate the gate query family.
    queryKey: ["gate", auditId, "finding-rules", scopeKey],
    queryFn: () => api<FindingRule[]>(`/audits/${auditId}/findings/rules?${scopeKey}`),
  });
  const filtered = (groups.data ?? []).filter(inScope);
  const filteredFacets = (facets.data ?? []).filter(inScope);
  const { design, exporter, exportCount } = splitRuleGroups(filtered, SEVERITIES);
  const options = useMemo(
    () => Object.fromEntries(FILTERS.map((k) => [k, [...new Set((facets.data ?? []).map((g) => g[k]))].sort()])) as Record<FilterKey, string[]>,
    [facets.data],
  );
  const assignees = useMemo(() => [...new Set([...(issues?.values() ?? [])].map((i) => i.assignee ?? ""))].filter(Boolean).sort(), [issues]);
  const total = (facets.data ?? groups.data ?? []).reduce((sum, group) => sum + group.n, 0);
  const count = filtered.reduce((sum, group) => sum + group.n, 0);
  const setRows = useCallback((ruleId: string, rows: Finding[]) => {
    setLoaded((previous) => {
      if (rows.length ? previous.get(ruleId) === rows : !previous.has(ruleId)) return previous;
      const next = new Map(previous);
      if (rows.length) next.set(ruleId, rows);
      else next.delete(ruleId);
      return next;
    });
  }, []);
  const keep = useCallback(
    (f: Finding) => !issues || matchesIssue(issues.get(f.identity_key), issueState, assignee, todayIso()),
    [issues, issueState, assignee],
  );
  const visible = exportOpen ? [...design, ...exporter] : design;
  const rows = visible.filter((group) => open.includes(group.rule_id)).flatMap((group) => loaded.get(group.rule_id) ?? []);
  const toggleExport = () => {
    if (exportOpen) setOpen((previous) => previous.filter((id) => !exporter.some((group) => group.rule_id === id)));
    setExportOpen(!exportOpen);
  };
  const renderRule = (group: FindingRule) => {
    const ruleId = group.rule_id;
    const expanded = open.includes(ruleId);
    return (
      <RuleRow key={ruleId} group={group} expanded={expanded} toggle={() => setOpen((previous) => toggleRule(previous, ruleId, MAX_OPEN_RULES))}>
        {expanded && (
          <GroupRows key={scopeKey} auditId={auditId} group={group} scope={scope}
            selected={selected} onSelect={onSelect} onRows={setRows} issues={issues} keep={keep} />
        )}
      </RuleRow>
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-end gap-2 border-b border-line p-2">
        {FILTERS.map((k) => (
          <label key={k} className="text-xs text-muted">
            <span className="block">{t(LABEL[k])}</span>
            <select className={`${input} max-w-44 text-fg`} value={filters[k] ?? ""} onChange={(e) => setFilters({ ...filters, [k]: e.target.value || undefined })}>
              <option value="">{t("All")}</option>
              {options[k].filter((o) => !scoped || filteredFacets.some((group) => group[k] === o)).map((o) => (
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
        {scoped && <button className="text-xs underline underline-offset-2" onClick={() => {
          const next = new URLSearchParams(search);
          next.delete("rule");
          next.delete("rulePrefix");
          setSearch(next);
        }}>{t("Clear evidence filter")}</button>}
        <span className="ml-auto pb-1.5 text-xs text-muted" aria-live="polite" data-testid="finding-count">
          {t("{n} of {total} findings", { n: count, total })}
        </span>
      </div>
      <div role="list" aria-label={t("Findings")} className="min-h-64 flex-1 overflow-y-auto text-[13px]">
        <Q q={groups} rows={4}>
          {() => count === 0 ? (
            <Empty>{scoped || Object.values(scope).some(Boolean) || filters.rule_id
              ? t("No findings match the filters.")
              : t("No open issues: nothing failed, warned or errored in this audit.")}</Empty>
          ) : (
            <>
              {design.map(renderRule)}
              {exporter.length > 0 && (
                <div role="listitem" className="border-b border-line/60">
                  <button aria-expanded={exportOpen} onClick={toggleExport}
                    className="flex w-full cursor-pointer items-center gap-2 px-2 py-2 text-left font-medium hover:bg-raised">
                    {exportOpen ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                    {t("Fix in the export settings ({n} findings, {m} rules)", { n: exportCount, m: exporter.length })}
                  </button>
                  {exportOpen && (
                    <div role="list" className="pl-4">
                      <p className="px-2 pb-2 text-xs text-muted">{t("These findings usually come from the IFC export settings in Revit or Archicad.")}</p>
                      {exporter.map(renderRule)}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </Q>
      </div>
    </div>
  );
}

function RuleRow({
  group, expanded, toggle, children,
}: {
  group: FindingRule;
  expanded: boolean;
  toggle: () => void;
  children: ReactNode;
}) {
  const { t } = useT();
  const id = useId();
  return (
    <div role="listitem" className="border-b border-line/60">
      <button aria-expanded={expanded} aria-controls={id} onClick={toggle}
        className="flex w-full cursor-pointer items-center gap-2 px-2 py-2 text-left hover:bg-raised">
        {expanded ? <ChevronDown size={14} className="shrink-0" aria-hidden /> : <ChevronRight size={14} className="shrink-0" aria-hidden />}
        <span className="min-w-0 flex-1">
          <span className="block break-words"><code className="mr-2 text-xs">{group.rule_id}</code>{t(group.title)}</span>
          {group.source && <span className="block break-words text-xs text-muted">{t(group.source.label)}</span>}
        </span>
        <span className="shrink-0 text-right">
          <Severity value={group.severity} />
          {group.blocking && <span className="block text-xs text-sev-critical">{t("Blocks delivery")}</span>}
        </span>
        <span className="shrink-0 text-right text-xs tabular-nums text-muted">
          <span className="block">{t("Affected elements: {n}", { n: group.element_count })}</span>
          <span className="block">{t("{n} findings", { n: group.n })}</span>
        </span>
      </button>
      <div id={id}>{children}</div>
    </div>
  );
}

function GroupRows({
  auditId, group, scope, selected, onSelect, onRows, issues, keep,
}: {
  auditId: number;
  group: FindingRule;
  scope: FindingQuery;
  selected: string | null;
  onSelect: (f: Finding | null) => void;
  onRows: (ruleId: string, rows: Finding[]) => void;
  issues?: Issues;
  keep: (f: Finding) => boolean;
}) {
  const { t } = useT();
  const [page, setPage] = useState(0);
  const q = useFindings(auditId, { ...scope, rule: group.rule_id }, { page });
  const rows = useMemo(() => (q.data ?? []).filter(keep), [q.data, keep]);
  useEffect(() => {
    onRows(group.rule_id, rows);
    return () => onRows(group.rule_id, EMPTY_ROWS);
  }, [group.rule_id, rows, onRows]);
  const last = Math.ceil(group.n / FINDINGS_PAGE) - 1;
  const onKey = (f: Finding) => (e: KeyboardEvent) => {
    if (e.target !== e.currentTarget) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect(f);
    } else if (e.key === "Escape") onSelect(null);
  };
  return (
    <div className="pb-1 pl-6">
      <Q q={q} rows={3} empty={() => rows.length === 0 && t("No findings match the filters.")}>
        {() => (
          <div role="grid" aria-label={group.rule_id}>
          {rows.map((f) => (
            <div
              key={f.identity_key}
              role="row"
              tabIndex={0}
              aria-selected={f.identity_key === selected}
              onClick={() => onSelect(f)}
              onKeyDown={onKey(f)}
              className={`flex min-h-10 cursor-pointer items-center border-t border-line/40 ${f.identity_key === selected ? "bg-raised outline outline-1 -outline-offset-1 outline-accent" : "hover:bg-raised"}`}
            >
              <Cell w="w-28">{f.ifc_class ?? "—"}</Cell>
              <div role="presentation" className="w-80 shrink-0 py-0.5">
                <Cell w="font-medium">
                  {f.global_id || f.step_id != null || f.ifc_class || f.element_name
                    ? elementLabel(t, { name: f.element_name, ifcClass: f.ifc_class, storey: f.storey_name })
                    : t("model")}
                </Cell>
                <Cell w="text-xs text-muted">
                  {f.global_id ? <GlobalIdCopy value={f.global_id} t={t} /> : f.step_id != null && <code>#{f.step_id}</code>}
                </Cell>
              </div>
              {issues && <Cell w="w-60"><IssueCell issue={issues.get(f.identity_key)} /></Cell>}
              <Cell w="w-28"><Status value={f.status} /></Cell>
              <Cell w="flex-1" title={f.message}>
                {f.basis === "declared" && <span className="mr-1 rounded border border-line px-1 text-xs text-muted" data-testid="declared-chip">{t("Declared by the designer")}</span>}
                {f.message}
              </Cell>
            </div>
          ))}
          </div>
        )}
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

function Cell({ w, title, children }: { w: string; title?: string; children: ReactNode }) {
  return (
    <div role="gridcell" title={title} className={`${w} min-w-0 shrink-0 truncate px-2`}>
      {children}
    </div>
  );
}
