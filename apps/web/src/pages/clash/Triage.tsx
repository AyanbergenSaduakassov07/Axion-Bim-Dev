import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import type { ClashGroupBy, ClashResult, ClashRun, ClashStatus } from "../../api/client";
import { useClashCompare, useClashGroups, useClashResults, useClashToIssue, useSetClashStatus, type ClashFilter } from "../../api/queries";
import { useT } from "../../i18n";
import { btn, ErrorState, fmt, input } from "../../ui";
import { elementLabel, GlobalIdCopy } from "../element-label";
import { zoneSettingsKey } from "./zonePairs";

const PAGE = 100; // API caps limit at 500: page by offset, never grow the limit
const STATUSES: ClashStatus[] = ["new", "active", "approved"];
const STATUS_CLS: Record<ClashStatus, string> = {
  new: "border-sev-high text-sev-high",
  active: "border-line text-fg",
  approved: "border-ok text-ok",
};

type Mode = ClashRun["mode"];
type View = "none" | ClashGroupBy;
type OpenClash = (result: ClashResult) => void;

/** Individual elements link to their revision Explorer. */
type ElementSide = { revisionId: number; model: string; globalId: string; ifcClass: string; storey: string | null; name?: string | null };

function ElementLink({ revisionId, model, globalId, ifcClass, storey, name }: ElementSide) {
  const { t } = useT();
  return (
    <>
      <Link className="text-xs hover:underline" to={`/revisions/${revisionId}/explorer?focus=${encodeURIComponent(globalId)}`}>
        <span className="font-medium">{elementLabel(t, { name, ifcClass, storey })}</span> · <span className="text-muted">{model}</span>
      </Link>
      <GlobalIdCopy value={globalId} t={t} />
    </>
  );
}

const sideA = (r: ClashResult): ElementSide => ({ revisionId: r.a_revision_id, model: r.a_model, globalId: r.a_global_id, ifcClass: r.a_ifc_class, storey: r.a_storey, name: r.a_element_name });
const sideB = (r: ClashResult): ElementSide => ({ revisionId: r.b_revision_id, model: r.b_model, globalId: r.b_global_id, ifcClass: r.b_ifc_class, storey: r.b_storey, name: r.b_element_name });

// "New" alone already means the revision-diff column in ru, so clash statuses get their own keys
const STATUS_LABEL: Record<ClashStatus, string> = { new: "First seen", active: "Still active", approved: "Approved clash" };
const NO_STOREY = "(no storey)"; // API group key, shown translated
const NO_SYSTEM = "(no system)";

function StatusBadge({ value }: { value: ClashStatus }) {
  const { t } = useT();
  return <span className={`rounded border px-1.5 py-0.5 text-xs ${STATUS_CLS[value]}`}>{t(STATUS_LABEL[value])}</span>;
}

function groupLabel(t: (s: string) => string, label: string): string {
  if (label === NO_STOREY) return t("No storey");
  if (label === NO_SYSTEM) return t("(no system)");
  return label;
}

function Pager({ offset, total, setOffset }: { offset: number; total: number; setOffset: (n: number) => void }) {
  const { t } = useT();
  if (total <= PAGE) return null;
  return (
    <div className="flex items-center gap-2 text-xs text-muted">
      <button className={btn} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
        {t("Previous")}
      </button>
      <span>{t("{from}–{to} of {total}", { from: offset + 1, to: Math.min(offset + PAGE, total), total })}</span>
      <button className={btn} disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
        {t("Next")}
      </button>
    </div>
  );
}

const ISSUE_STATE = {
  open: "open", in_progress: "in progress", disputed: "disputed", accepted: "accepted", closed: "closed",
} as const;

function IssueCell({ r, runId, canWrite }: { r: ClashResult; runId: number; canWrite: boolean }) {
  const { t } = useT();
  const create = useClashToIssue(runId);
  const [assignee, setAssignee] = useState("");
  const [due, setDue] = useState("");
  if (r.issue_state)
    return (
      <div className="text-xs" data-testid="clash-issue">
        <span className="rounded border border-line px-1.5 py-0.5">{t(ISSUE_STATE[r.issue_state])}</span>
        {r.issue_assignee && <span className="ml-1">{r.issue_assignee}</span>}
        {r.issue_due_date && <span className="ml-1 text-muted">{r.issue_due_date}</span>}
      </div>
    );
  if (!canWrite) return null;
  return (
    <div className="flex flex-wrap items-center gap-1 text-xs">
      <input className={`${input} w-24`} aria-label={t("Assignee")} placeholder={t("Assignee")} value={assignee} onChange={(e) => setAssignee(e.target.value)} />
      <input className={`${input} w-32`} type="date" aria-label={t("Due date")} value={due} onChange={(e) => setDue(e.target.value)} />
      <button type="button" className={btn} disabled={create.isPending} onClick={() => create.mutate({ clash_key: r.clash_key, assignee, due_date: due })}>
        {t("Track as issue")}
      </button>
      {create.isError && <ErrorState error={create.error} />}
    </div>
  );
}

const insulationNote = (t: (s: string, v?: Record<string, string | number>) => string, r: ClashResult) =>
  r.insulation === "applied"
    ? t("includes {mm} mm insulation", { mm: fmt(r.inflated_by_m * 1000, 0) })
    : r.insulation === "unknown"
      ? t("insulation unknown")
      : r.insulation === "off"
        ? t("insulation off for this pair")
        : null;

function ResultRow({ r, mode, projectId, runId, canWrite, onOpenClash }: {
  r: ClashResult; mode: Mode; projectId: number; runId: number; canWrite: boolean; onOpenClash: OpenClash;
}) {
  const { t } = useT();
  const set = useSetClashStatus(projectId);
  const approved = r.status === "approved";
  return (
    <tr className="border-t border-line align-top">
      <td className="py-1 pr-3">
        {r.a_ifc_class} × {r.b_ifc_class}
      </td>
      {mode === "openings" ? (
        <td className="py-1 pr-3 text-sev-high">{t(r.reason ?? "")}</td>
      ) : mode === "zones" ? (
        <td className={`py-1 pr-3 ${r.kind === "soft" ? "text-muted" : "text-sev-high"}`}>
          {r.kind === "soft" ? t("Inside zone") : t("Crosses boundary")}
        </td>
      ) : (
        <td className="py-1 pr-3 text-right tabular-nums">
          {mode === "clearance" ? fmt((r.distance_m ?? 0) * 1000, 1) : fmt(r.depth_m * 1000, 0)}
          {mode === "hard" && r.reason && <div className="text-xs text-muted">{t(r.reason)}</div>}
          {mode === "hard" && <div className="text-xs text-muted">{insulationNote(t, r)}</div>}
        </td>
      )}
      <td className="space-y-0.5 py-1 pr-3">
        <div>
          <ElementLink {...sideA(r)} />
        </div>
        <div>
          <ElementLink {...sideB(r)} />
        </div>
        <button type="button" className={btn} onClick={() => onOpenClash(r)} aria-label={`${t("View clash in 3D")}: ${r.a_global_id} / ${r.b_global_id}`}>{t("View clash in 3D")}</button>
      </td>
      <td className="py-1">
        <div className="flex items-center gap-2">
          <StatusBadge value={r.status} />
          {canWrite && (
          <button
            className="text-xs text-muted hover:text-fg hover:underline disabled:opacity-50"
            disabled={set.isPending}
            onClick={() => set.mutate({ clash_key: r.clash_key, status: approved ? null : "approved" })}
          >
            {approved ? t("Clear approval") : t("Approve")}
          </button>
          )}
        </div>
        {set.isError && <ErrorState error={set.error} />}
        <IssueCell r={r} runId={runId} canWrite={canWrite} />
      </td>
    </tr>
  );
}

function Results({ run, filter, canWrite, onOpenClash }: {
  run: ClashRun; filter: ClashFilter; canWrite: boolean; onOpenClash: OpenClash;
}) {
  const { t } = useT();
  const [offset, setOffset] = useState(0);
  const q = useClashResults(run.id, PAGE, filter, offset);
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return null;
  if (q.data.total === 0) {
    if (run.mode === "zones" || run.mode === "openings" || filter.status || filter.group) return <p className="text-muted">{t("No clashes match.")}</p>;
    return (
      <p className="text-muted">
        {run.mode === "clearance" ? t("No elements closer than the clearance.") : t("No hard clashes deeper than the tolerance.")}
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <div className="overflow-x-auto">
      <table className="w-full text-left" data-testid="clash-results">
        <thead className="text-xs text-muted">
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Classes")}</th>
            {run.mode === "openings" ? (
              <th className="py-1 pr-3 font-normal">{t("Reason")}</th>
            ) : run.mode === "zones" ? (
              <th className="py-1 pr-3 font-normal">{t("Kind")}</th>
            ) : (
              <th className="py-1 pr-3 text-right font-normal">{run.mode === "clearance" ? t("Gap, mm") : t("Depth, mm")}</th>
            )}
            <th className="py-1 pr-3 font-normal">{t("Elements")}</th>
            <th className="py-1 font-normal">{t("Status")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((r) => (
            <ResultRow key={r.id} r={r} mode={run.mode} projectId={run.project_id} runId={run.id} canWrite={canWrite} onOpenClash={onOpenClash} />
          ))}
        </tbody>
      </table>
      </div>
      <Pager offset={offset} total={q.data.total} setOffset={setOffset} />
    </div>
  );
}

function Groups({ run, by, open, returnTo }: { run: ClashRun; by: ClashGroupBy; open: (key: string, label: string) => void; returnTo?: string }) {
  const { t } = useT();
  const [offset, setOffset] = useState(0);
  const q = useClashGroups(run.id, by, PAGE, offset);
  const table = useRef<HTMLTableElement>(null);
  useEffect(() => {
    // back from a drill-down: focus the group button that opened it
    if (returnTo != null) table.current?.querySelector<HTMLButtonElement>(`button[data-key="${CSS.escape(returnTo)}"]`)?.focus();
  }, [returnTo, q.data]);
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return null;
  if (q.data.total_groups === 0) return <p className="text-muted">{t("No clashes match.")}</p>;
  return (
    <div className="space-y-2">
      <table ref={table} className="w-full text-left" data-testid="clash-groups">
        <thead className="text-xs text-muted">
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Group")}</th>
            <th className="py-1 pr-3 text-right font-normal">{t("Clashes")}</th>
            <th className="py-1 pr-3 text-right font-normal">{t("Max depth, mm")}</th>
            <th className="py-1 font-normal">{t("New / active / approved")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((g) => (
            <tr key={g.key} className="border-t border-line">
              <td className="py-1 pr-3">
                <button className="text-left hover:underline" data-key={g.key} onClick={() => open(g.key, groupLabel(t, g.label))}>
                  {groupLabel(t, g.label)}
                </button>
              </td>
              <td className="py-1 pr-3 text-right tabular-nums">{g.count}</td>
              <td className="py-1 pr-3 text-right tabular-nums">{fmt(g.max_depth_m * 1000, 0)}</td>
              <td className="py-1 tabular-nums">
                {g.statuses.new} / {g.statuses.active} / {g.statuses.approved}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager offset={offset} total={q.data.total_groups} setOffset={setOffset} />
    </div>
  );
}

function unorderedPairsKey(pairs: readonly (readonly (string | number)[])[]): string {
  const keys = pairs.map((pair) => JSON.stringify([...pair].sort()));
  return JSON.stringify([...new Set(keys)].sort());
}

function sameRunSettings(a: ClashRun, b: ClashRun): boolean {
  if (a.mode !== b.mode || a.engine !== b.engine) return false;
  if (a.mode === "zones") return zoneSettingsKey(a) === zoneSettingsKey(b);
  return (a.mode === "hard" ? a.tolerance_m === b.tolerance_m : a.clearance_m === b.clearance_m) &&
    unorderedPairsKey(a.model_pairs) === unorderedPairsKey(b.model_pairs) &&
    unorderedPairsKey(a.ignore_rules.map(({ a_class, b_class }) => [a_class, b_class])) ===
      unorderedPairsKey(b.ignore_rules.map(({ a_class, b_class }) => [a_class, b_class]));
}

function Comparison({ run, runs }: { run: ClashRun; runs: readonly ClashRun[] }) {
  const { t } = useT();
  const q = useClashCompare(run.id);
  if (!q.data) return null;
  const id = q.data.against_run_id;
  if (id == null) return <span data-testid="clash-compare">{t("First run: {new} clashes, all first seen", { new: q.data.new })}</span>;
  const previous = runs.find((candidate) => candidate.id === id);
  if (!previous || !previous.model_pairs.length || !run.model_pairs.length)
    return <span data-testid="clash-compare">{t("Comparison unavailable: settings for run #{id} could not be verified.", { id })}</span>;
  if (!sameRunSettings(run, previous))
    return <span data-testid="clash-compare">{t("Comparison unavailable: run #{id} used different settings.", { id })}</span>;
  return (
    <span data-testid="clash-compare">
      {t("Since run #{id}: {new} new, {active} still active, {resolved} resolved", {
        id,
        new: q.data.new,
        active: q.data.active,
        resolved: q.data.resolved,
      })}
    </span>
  );
}

function Skipped({ run }: { run: ClashRun }) {
  const { t } = useT();
  if (run.skipped_count === 0) return null;
  return (
    <details className="text-xs text-muted" data-testid="clash-skipped">
      <summary className="cursor-pointer">{t("{n} elements skipped: no usable shape", { n: run.skipped_count })}</summary>
      <ul className="mt-1 space-y-0.5">
        {run.skipped.map((s) => (
          <li key={`${s.revision_id}:${s.global_id}`}>
            <span className="font-mono">{s.global_id}</span> · {s.ifc_class} · {s.reason}
          </li>
        ))}
      </ul>
    </details>
  );
}

function RunRules({ run }: { run: ClashRun }) {
  const { t } = useT();
  const rules = run.ignore_rules.map((r) => `${r.a_class} × ${r.b_class === "*" ? t("any class") : r.b_class}`).join(", ");
  return <span data-testid="clash-run-rules">{t("Ignore rules of this run: {rules}", { rules: rules || t("none") })}</span>;
}

/** Triage of one finished run: group, drill down, approve (P20 C1b). */
export function Triage({ run, runs, canWrite, onOpenClash }: {
  run: ClashRun; runs: readonly ClashRun[]; canWrite: boolean; onOpenClash: OpenClash;
}) {
  const { t } = useT();
  const [view, setView] = useState<View>("none");
  const [group, setGroup] = useState<{ key: string; label: string }>();
  const [returnTo, setReturnTo] = useState<string>();
  const [status, setStatus] = useState<ClashStatus | "">("");
  const heading = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (group) heading.current?.focus();
  }, [group]);
  // the status filter is hidden in the group list, so it never silently carries into a drill-down
  const changeView = (v: View) => {
    setView(v);
    setGroup(undefined);
    setReturnTo(undefined);
    setStatus("");
  };
  const openGroup = (key: string, label: string) => {
    setStatus("");
    setGroup({ key, label });
  };
  const closeGroup = () => {
    setReturnTo(group?.key);
    setStatus("");
    setGroup(undefined);
  };
  const listing = view === "none" || group != null;
  const filter: ClashFilter = { status: status || undefined, ...(group && view !== "none" ? { group_by: view, group: group.key } : {}) };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
        <Comparison run={run} runs={runs} />
        {run.ignored_count > 0 && <span>{t("{n} hidden by ignore rules", { n: run.ignored_count })}</span>}
        <RunRules run={run} />
      </div>
      <Skipped run={run} />
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-xs text-muted">
          {t("Group by")}
          <select className={`${input} text-fg`} value={view} onChange={(e) => changeView(e.target.value as View)}>
            <option value="none">{t("Individual clashes")}</option>
            <option value="element">{t("Element")}</option>
            <option value="storey">{t("Storey")}</option>
            <option value="class_pair">{t("Class pair")}</option>
            <option value="system">{t("System")}</option>
          </select>
        </label>
        {listing && (
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Status")}
            <select className={`${input} text-fg`} value={status} onChange={(e) => setStatus(e.target.value as ClashStatus | "")}>
              <option value="">{t("All")}</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(STATUS_LABEL[s])}
                </option>
              ))}
            </select>
          </label>
        )}
        {group && (
          <button className={btn} onClick={closeGroup}>
            ← {t("All groups")}
          </button>
        )}
        {group && (
          <span ref={heading} tabIndex={-1} className="text-sm outline-none" data-testid="clash-group">
            {group.label}
          </span>
        )}
      </div>
      {listing ? (
        <Results key={JSON.stringify(filter)} run={run} filter={filter} canWrite={canWrite} onOpenClash={onOpenClash} />
      ) : (
        <Groups key={view} run={run} by={view} open={openGroup} returnTo={returnTo} />
      )}
    </div>
  );
}
