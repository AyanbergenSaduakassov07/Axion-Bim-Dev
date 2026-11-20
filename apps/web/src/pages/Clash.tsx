import { useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { download, type ClashResult } from "../api/client";
import { useClashResults, useClashRuns, useJob, useRunClash } from "../api/queries";
import { useT } from "../i18n";
import { btn, btnPrimary, date, ErrorState, fmt, input, Panel, Status } from "../ui";

const PAGE = 200;
const MAX_TOLERANCE_MM = 500; // backend limit 0.5 m

/** Each element links to its own model's viewer, focused on it: the viewer shows one model at a time. */
function ElementLink({ revisionId, model, globalId }: { revisionId: number; model: string; globalId: string }) {
  return (
    <Link className="font-mono text-xs hover:underline" to={`/revisions/${revisionId}/explorer?focus=${encodeURIComponent(globalId)}`}>
      {model} · {globalId}
    </Link>
  );
}

type Mode = "hard" | "clearance";

function ResultRow({ r, mode }: { r: ClashResult; mode: Mode }) {
  return (
    <tr className="border-t border-line align-top">
      <td className="py-1 pr-3">
        {r.a_ifc_class} × {r.b_ifc_class}
      </td>
      <td className="py-1 pr-3 text-right tabular-nums">{mode === "clearance" ? fmt((r.distance_m ?? 0) * 1000, 1) : fmt(r.depth_m * 1000, 0)}</td>
      <td className="space-y-0.5 py-1">
        <div>
          <ElementLink revisionId={r.a_revision_id} model={r.a_model} globalId={r.a_global_id} />
        </div>
        <div>
          <ElementLink revisionId={r.b_revision_id} model={r.b_model} globalId={r.b_global_id} />
        </div>
      </td>
    </tr>
  );
}

function Results({ runId, mode }: { runId: number; mode: Mode }) {
  const { t } = useT();
  const [limit, setLimit] = useState(PAGE);
  const q = useClashResults(runId, limit);
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return null;
  if (q.data.total === 0)
    return (
      <p className="text-muted">
        {mode === "clearance" ? t("No elements closer than the clearance.") : t("No hard clashes deeper than the tolerance.")}
      </p>
    );
  return (
    <div className="space-y-2">
      <table className="w-full text-left" data-testid="clash-results">
        <thead className="text-xs text-muted">
          <tr>
            <th className="py-1 pr-3 font-normal">{t("Classes")}</th>
            <th className="py-1 pr-3 text-right font-normal">{mode === "clearance" ? t("Gap, mm") : t("Depth, mm")}</th>
            <th className="py-1 font-normal">{t("Elements")}</th>
          </tr>
        </thead>
        <tbody>
          {q.data.items.map((r) => (
            <ResultRow key={r.id} r={r} mode={mode} />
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

/** Hard or clearance clashes between the latest revisions of the project's models (P18 R4). */
export function ClashPanel({ projectId }: { projectId: number }) {
  const { t } = useT();
  const qc = useQueryClient();
  const runs = useClashRuns(projectId);
  const start = useRunClash(projectId);
  const [mode, setMode] = useState<Mode>("hard");
  const [toleranceMm, setToleranceMm] = useState(10);
  const [clearanceMm, setClearanceMm] = useState(50);
  const [jobId, setJobId] = useState<number>();
  const [selected, setSelected] = useState<number>();
  const job = useJob(jobId).data;
  const runId = selected ?? runs.data?.[0]?.id;
  const run = runs.data?.find((r) => r.id === runId);

  useEffect(() => {
    if (job?.status !== "done" && job?.status !== "error") return;
    setJobId(undefined);
    const id = (job.result as { clash_run_id?: number } | null)?.clash_run_id;
    if (id != null) setSelected(id);
    qc.invalidateQueries({ queryKey: ["clash-runs", projectId] });
  }, [job, projectId, qc]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    // clearance runs omit the hidden hard-mode tolerance so the API default applies
    const body = mode === "clearance" ? { mode, clearance_m: clearanceMm / 1000 } : { tolerance_m: toleranceMm / 1000 };
    start.mutate(body, { onSuccess: (r) => setJobId(r.job_id) });
  };
  const busy = start.isPending || jobId != null;

  return (
    <Panel title={t("Clash detection")}>
      <div className="space-y-3 px-3 py-2 text-sm">
        <form className="flex flex-wrap items-end gap-2" onSubmit={submit}>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Check")}
            <select className={`${input} text-fg`} value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
              <option value="hard">{t("Hard clashes")}</option>
              <option value="clearance">{t("Clearance")}</option>
            </select>
          </label>
          {mode === "hard" ? (
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Tolerance, mm")}
              <input
                className={`${input} w-24 text-fg`}
                type="number"
                min={0}
                max={MAX_TOLERANCE_MM}
                step={1}
                required
                value={toleranceMm}
                onChange={(e) => setToleranceMm(Number(e.target.value))}
              />
            </label>
          ) : (
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Clearance, mm")}
              <input
                className={`${input} w-24 text-fg`}
                type="number"
                min={0.1}
                max={MAX_TOLERANCE_MM}
                step="any"
                required
                value={clearanceMm}
                onChange={(e) => setClearanceMm(Number(e.target.value))}
              />
            </label>
          )}
          <button className={btnPrimary} type="submit" disabled={busy}>
            {busy ? t("Checking clashes…") : t("Run clash check")}
          </button>
          {runs.data && runs.data.length > 0 && (
            <label className="ml-auto flex flex-col gap-1 text-xs text-muted">
              {t("Run")}
              <select className={`${input} text-fg`} value={runId} onChange={(e) => setSelected(Number(e.target.value))}>
                {runs.data.map((r) => (
                  <option key={r.id} value={r.id}>
                    #{r.id} · {date(r.created_at)} · {t("{n} clashes", { n: r.result_count })}
                  </option>
                ))}
              </select>
            </label>
          )}
          {run && (
            <button type="button" className={btn} onClick={() => download(`/clash-runs/${run.id}/bcf`)}>
              <Download size={14} aria-hidden /> {t("Download BCF")}
            </button>
          )}
        </form>
        {start.isError && <ErrorState error={start.error} />}
        {job?.status === "error" && <p className="text-sev-critical">{job.error_message ?? t("The clash check failed.")}</p>}
        {runs.isError && <ErrorState error={runs.error} retry={() => runs.refetch()} />}
        {run && (
          <div className="space-y-2">
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted" data-testid="clash-run">
              <Status value={run.status} />
              <span>
                {run.mode === "clearance"
                  ? t("Clearance {mm} mm", { mm: fmt((run.clearance_m ?? 0) * 1000, 0) })
                  : t("Tolerance {mm} mm", { mm: fmt(run.tolerance_m * 1000, 0) })}
              </span>
              <span>{fmt(run.duration_s, 2)} s</span>
              {run.reason && <span>{run.reason}</span>}
            </p>
            {run.status === "done" && <Results runId={run.id} mode={run.mode} />}
          </div>
        )}
        <p className="text-xs text-muted">
          {t("Checks the latest revision of every model against the other models. Elements of the same model are not compared.")}
        </p>
      </div>
    </Panel>
  );
}
