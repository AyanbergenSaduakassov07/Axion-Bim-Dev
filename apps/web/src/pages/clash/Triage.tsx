import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import type { ClashGroupBy, ClashResult, ClashRun, ClashStatus } from "../../api/client";
import { useClashCompare, useClashGroups, useClashResults, useSetClashStatus, type ClashFilter } from "../../api/queries";
import { useT } from "../../i18n";
import { btn, ErrorState, fmt, input, num, row, table as tableClass, thead } from "../../ui";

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
function ElementLink({ revisionId, model, globalId }: { revisionId: number; model: string; globalId: string }) {
  return (
    <Link className="inline-flex min-h-8 items-center font-mono text-xs text-muted hover:text-accent hover:underline" to={`/revisions/${revisionId}/explorer?focus=${encodeURIComponent(globalId)}`}>
      {model} · {globalId}
    </Link>
  );
}

// "New" alone already means the revision-diff column in ru, so clash statuses get their own keys
const STATUS_LABEL: Record<ClashStatus, string> = { new: "First seen", active: "Still active", approved: "Approved clash" };
const NO_STOREY = "(no storey)"; // API group key, shown translated

function StatusBadge({ value }: { value: ClashStatus }) {
  const { t } = useT();
  return <span className={`rounded-md border bg-panel px-1.5 py-0.5 text-xs ${STATUS_CLS[value]}`}>{t(STATUS_LABEL[value])}</span>;
}

const groupLabel = (t: (s: string) => string, label: string) => (label === NO_STOREY ? t("No storey") : label);

function Pager({ offset, total, setOffset }: { offset: number; total: number; setOffset: (n: number) => void }) {
  const { t } = useT();
  if (total <= PAGE) return null;
  return (
    <div className="flex items-center gap-2 text-xs text-muted">
      <button className={btn} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
        {t("Previous")}
      </button>
      <span className="font-mono tabular-nums">{t("{from}–{to} of {total}", { from: offset + 1, to: Math.min(offset + PAGE, total), total })}</span>
      <button className={btn} disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
        {t("Next")}
      </button>
    </div>
  );
}

function ResultRow({ r, mode, projectId, canWrite, onOpenClash }: {
  r: ClashResult; mode: Mode; projectId: number; canWrite: boolean; onOpenClash: OpenClash;
}) {
  const { t } = useT();
  const set = useSetClashStatus(projectId);
  const approved = r.status === "approved";
  return (
    <tr className={`${row} align-top`}>
      <td className="py-1 pr-3">
        {r.a_ifc_class} × {r.b_ifc_class}
      </td>
      <td className={`${num} py-1 pr-3`}>{mode === "clearance" ? fmt((r.distance_m ?? 0) * 1000, 1) : fmt(r.depth_m * 1000, 0)}</td>
      <td className="space-y-0.5 py-1 pr-3">
        <div>
          <ElementLink revisionId={r.a_revision_id} model={r.a_model} globalId={r.a_global_id} />
        </div>
        <div>
          <ElementLink revisionId={r.b_revision_id} model={r.b_model} globalId={r.b_global_id} />
        </div>
        <button type="button" className={btn} onClick={() => onOpenClash(r)} aria-label={`${t("View clash in 3D")}: ${r.a_global_id} / ${r.b_global_id}`}>{t("View clash in 3D")}</button>
      </td>
      <td className="py-1">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge value={r.status} />
          {canWrite && (
          <button
            className={btn}
            disabled={set.isPending}
            onClick={() => set.mutate({ clash_key: r.clash_key, status: approved ? null : "approved" })}
          >
            {approved ? t("Clear approval") : t("Approve")}
          </button>
          )}
        </div>
        {set.isError && <ErrorState error={set.error} />}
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
    if (filter.status || filter.group) return <p className="text-muted">{t("No clashes match.")}</p>;
    return (
      <p className="text-muted">
        {run.mode === "clearance" ? t("No elements closer than the clearance.") : t("No hard clashes deeper than the tolerance.")}
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <table className={`${tableClass} [&_td:first-child]:pl-2 [&_th:first-child]:pl-2`} data-testid="clash-results">
        <thead className={thead}>
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Classes")}</th>
            <th className={`${num} py-1.5 pr-3 font-medium`}>{run.mode === "clearance" ? t("Gap, mm") : t("Depth, mm")}</th>
            <th className="py-1 pr-3 font-normal">{t("Elements")}</th>
            <th className="py-1 font-normal">{t("Status")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((r) => (
            <ResultRow key={r.id} r={r} mode={run.mode} projectId={run.project_id} canWrite={canWrite} onOpenClash={onOpenClash} />
          ))}
        </tbody>
      </table>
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
      <table ref={table} className={`${tableClass} [&_td:first-child]:pl-2 [&_th:first-child]:pl-2`} data-testid="clash-groups">
        <thead className={thead}>
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Group")}</th>
            <th className={`${num} py-1.5 pr-3 font-medium`}>{t("Clashes")}</th>
            <th className={`${num} py-1.5 pr-3 font-medium`}>{t("Max depth, mm")}</th>
            <th className={`${num} py-1.5 pr-2 font-medium`}>{t("New / active / approved")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((g) => (
            <tr key={g.key} className={row}>
              <td className="py-1 pr-3">
                <button className="min-h-8 cursor-pointer text-left text-accent hover:underline" data-key={g.key} onClick={() => open(g.key, groupLabel(t, g.label))}>
                  {groupLabel(t, g.label)}
                </button>
              </td>
              <td className={`${num} py-1 pr-3`}>{g.count}</td>
              <td className={`${num} py-1 pr-3`}>{fmt(g.max_depth_m * 1000, 0)}</td>
              <td className={`${num} py-1 pr-2`}>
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
  return a.mode === b.mode && a.engine === b.engine &&
    (a.mode === "hard" ? a.tolerance_m === b.tolerance_m : a.clearance_m === b.clearance_m) &&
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
    <details className="rounded-md border border-line bg-raised px-2 text-xs text-muted" data-testid="clash-skipped">
      <summary className="min-h-8 cursor-pointer py-2 font-mono tabular-nums">{t("{n} elements skipped: no usable shape", { n: run.skipped_count })}</summary>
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
      <div className="flex flex-wrap items-center gap-3 font-mono text-xs tabular-nums text-muted">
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
          <span ref={heading} tabIndex={-1} className="font-mono text-sm text-muted" data-testid="clash-group">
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
