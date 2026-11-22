import { useState } from "react";
import { Link } from "react-router";
import type { ClashGroupBy, ClashResult, ClashRun, ClashStatus } from "../../api/client";
import { useClashCompare, useClashGroups, useClashResults, useSetClashStatus, type ClashFilter } from "../../api/queries";
import { useT } from "../../i18n";
import { btn, ErrorState, fmt, input } from "../../ui";

const PAGE = 200;
const STATUSES: ClashStatus[] = ["new", "active", "approved"];
const STATUS_CLS: Record<ClashStatus, string> = {
  new: "border-sev-high text-sev-high",
  active: "border-line text-fg",
  approved: "border-ok text-ok",
};

type Mode = ClashRun["mode"];
type View = "none" | ClashGroupBy;

/** Each element links to its own model's viewer, focused on it: the viewer shows one model at a time. */
function ElementLink({ revisionId, model, globalId }: { revisionId: number; model: string; globalId: string }) {
  return (
    <Link className="font-mono text-xs hover:underline" to={`/revisions/${revisionId}/explorer?focus=${encodeURIComponent(globalId)}`}>
      {model} · {globalId}
    </Link>
  );
}

function StatusBadge({ value }: { value: ClashStatus }) {
  const { t } = useT();
  return <span className={`rounded border px-1.5 py-0.5 text-xs ${STATUS_CLS[value]}`}>{t(value === "new" ? "New" : value === "active" ? "Active" : "Approved")}</span>;
}

function ResultRow({ r, mode, projectId }: { r: ClashResult; mode: Mode; projectId: number }) {
  const { t } = useT();
  const set = useSetClashStatus(projectId);
  const approved = r.status === "approved";
  return (
    <tr className="border-t border-line align-top">
      <td className="py-1 pr-3">
        {r.a_ifc_class} × {r.b_ifc_class}
      </td>
      <td className="py-1 pr-3 text-right tabular-nums">{mode === "clearance" ? fmt((r.distance_m ?? 0) * 1000, 1) : fmt(r.depth_m * 1000, 0)}</td>
      <td className="space-y-0.5 py-1 pr-3">
        <div>
          <ElementLink revisionId={r.a_revision_id} model={r.a_model} globalId={r.a_global_id} />
        </div>
        <div>
          <ElementLink revisionId={r.b_revision_id} model={r.b_model} globalId={r.b_global_id} />
        </div>
      </td>
      <td className="py-1">
        <div className="flex items-center gap-2">
          <StatusBadge value={r.status} />
          <button
            className="text-xs text-muted hover:text-fg hover:underline disabled:opacity-50"
            disabled={set.isPending}
            onClick={() => set.mutate({ clash_key: r.clash_key, status: approved ? null : "approved" })}
          >
            {approved ? t("Clear approval") : t("Approve")}
          </button>
        </div>
        {set.isError && <ErrorState error={set.error} />}
      </td>
    </tr>
  );
}

function Results({ run, filter }: { run: ClashRun; filter: ClashFilter }) {
  const { t } = useT();
  const [limit, setLimit] = useState(PAGE);
  const q = useClashResults(run.id, limit, filter);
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
      <table className="w-full text-left" data-testid="clash-results">
        <thead className="text-xs text-muted">
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Classes")}</th>
            <th className="py-1 pr-3 text-right font-normal">{run.mode === "clearance" ? t("Gap, mm") : t("Depth, mm")}</th>
            <th className="py-1 pr-3 font-normal">{t("Elements")}</th>
            <th className="py-1 font-normal">{t("Status")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((r) => (
            <ResultRow key={r.id} r={r} mode={run.mode} projectId={run.project_id} />
          ))}
        </tbody>
      </table>
      {q.data.items.length < q.data.total && (
        <button className={btn} onClick={() => setLimit((l) => l + PAGE)}>
          {t("Show more ({shown} of {total})", { shown: q.data.items.length, total: q.data.total })}
        </button>
      )}
    </div>
  );
}

function Groups({ run, by, open }: { run: ClashRun; by: ClashGroupBy; open: (key: string, label: string) => void }) {
  const { t } = useT();
  const [limit, setLimit] = useState(PAGE);
  const q = useClashGroups(run.id, by, limit);
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return null;
  if (q.data.total_groups === 0) return <p className="text-muted">{t("No clashes match.")}</p>;
  return (
    <div className="space-y-2">
      <table className="w-full text-left" data-testid="clash-groups">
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
                <button className="text-left hover:underline" onClick={() => open(g.key, g.label)}>
                  {g.label}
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
      {q.data.items.length < q.data.total_groups && (
        <button className={btn} onClick={() => setLimit((l) => l + PAGE)}>
          {t("Show more ({shown} of {total})", { shown: q.data.items.length, total: q.data.total_groups })}
        </button>
      )}
    </div>
  );
}

function Comparison({ runId }: { runId: number }) {
  const { t } = useT();
  const q = useClashCompare(runId);
  if (!q.data) return null;
  if (q.data.against_run_id == null) return <span>{t("First run: every clash is new.")}</span>;
  return (
    <span data-testid="clash-compare">
      {t("Since run #{id}: {new} new, {active} still active, {resolved} resolved", {
        id: q.data.against_run_id,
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

/** Triage of one finished run: group, drill down, approve (P20 C1b). */
export function Triage({ run }: { run: ClashRun }) {
  const { t } = useT();
  const [view, setView] = useState<View>("none");
  const [group, setGroup] = useState<{ key: string; label: string }>();
  const [status, setStatus] = useState<ClashStatus | "">("");
  const changeView = (v: View) => {
    setView(v);
    setGroup(undefined);
  };
  const listing = view === "none" || group != null;
  const filter: ClashFilter = { status: status || undefined, ...(group && view !== "none" ? { group_by: view, group: group.key } : {}) };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
        <Comparison runId={run.id} />
        {run.ignored_count > 0 && <span>{t("{n} hidden by ignore rules", { n: run.ignored_count })}</span>}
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
                  {t(s === "new" ? "New" : s === "active" ? "Active" : "Approved")}
                </option>
              ))}
            </select>
          </label>
        )}
        {group && (
          <button className={btn} onClick={() => setGroup(undefined)}>
            ← {t("All groups")}
          </button>
        )}
        {group && <span className="text-sm" data-testid="clash-group">{group.label}</span>}
      </div>
      {listing ? <Results run={run} filter={filter} /> : <Groups run={run} by={view} open={(key, label) => setGroup({ key, label })} />}
    </div>
  );
}
