import { useQueryClient } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { download, type AnalysisRun } from "../api/client";
import { useAnalysisRuns, useJob, useRunAnalysis } from "../api/queries";
import { useT } from "../i18n";
import { btn, btnPrimary, date, ErrorState, fmt, input, Panel } from "../ui";

const DEFLECTION_LIMIT = 250; // L/250, shown as information only (L22)

/** Optional number from a text box: empty stays absent so the run records it as missing (L20). */
const num = (s: string, scale: number) => (s.trim() === "" ? undefined : Number(s) * scale);

function NumberField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      {label}
      <input className={`${input} w-full text-fg`} type="number" min={0} step="any" value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function RunResult({ run }: { run: AnalysisRun }) {
  const { t } = useT();
  const r = run.result_json;
  const span = run.geometry_json?.span_m;
  const outcome = { done: t("Calculated"), insufficient_data: t("Insufficient data"), rejected: t("Rejected") }[run.outcome];
  const rows: [string, string][] = [[t("Span, m"), span == null ? "—" : fmt(span, 3)]];
  if (r)
    rows.push(
      [t("Factored load, kN/m"), fmt(r.w_n_per_m / 1e3, 3)],
      [t("Reaction at each support, kN"), fmt(r.reaction_start_n / 1e3, 3)],
      [t("Max moment, kN·m"), fmt(r.max_moment_nm / 1e3, 3)],
      [t("Max deflection, mm"), fmt(r.max_deflection_m * 1e3, 3)],
      [t("Deflection limit L/250, mm"), fmt((r.span_m / DEFLECTION_LIMIT) * 1e3, 3)],
    );
  return (
    <div className="space-y-1 text-xs" data-testid="analysis-run">
      <div className="text-muted">
        #{run.id} · {date(run.created_at)} · {outcome}
      </div>
      {run.missing_json.length > 0 && <p>{t("Missing: {fields}", { fields: run.missing_json.join(", ") })}</p>}
      {run.reason && <p className="text-muted">{run.reason}</p>}
      <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-0.5">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd className="text-right tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      <button type="button" className={btn} onClick={() => download(`/analysis-runs/${run.id}/report`, undefined, true)}>
        <FileText size={14} aria-hidden /> {t("Open report")}
      </button>
    </div>
  );
}

/** Simply supported beam check under uniform load on one IfcBeam (P19/R6). Unverified: never for design. */
export function AnalysisPanel({ revisionId, globalId }: { revisionId: number; globalId: string }) {
  const { t } = useT();
  const qc = useQueryClient();
  const runs = useAnalysisRuns(revisionId);
  const start = useRunAnalysis(revisionId);
  const [eGpa, setEGpa] = useState("");
  const [iCm4, setICm4] = useState("");
  const [udl, setUdl] = useState("");
  const [factor, setFactor] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [jobId, setJobId] = useState<number>();
  const job = useJob(jobId).data;
  const latest = runs.data?.find((r) => r.beam_global_id === globalId);

  useEffect(() => {
    if (job?.status !== "done" && job?.status !== "error") return;
    setJobId(undefined);
    qc.invalidateQueries({ queryKey: ["analysis-runs", revisionId] });
  }, [job, revisionId, qc]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = {
      beam_global_id: globalId,
      e_pa: num(eGpa, 1e9),
      i_m4: num(iCm4, 1e-8),
      support_start: "pin" as const,
      support_end: "roller" as const,
      idealization_confirmed: confirmed || undefined,
      loads: [{ udl_n_per_m: num(udl, 1e3), factor: num(factor, 1) }],
    };
    start.mutate(body, { onSuccess: (r) => setJobId(r.job_id) });
  };
  const busy = start.isPending || jobId != null;

  return (
    <Panel title={t("Beam check")}>
      <div className="space-y-2 text-sm">
        <p role="note" className="rounded border-2 border-sev-critical px-2 py-1 text-xs font-semibold text-sev-critical">
          {t("Not for design — unverified analysis")}
        </p>
        <form className="space-y-2" onSubmit={submit}>
          <div className="grid grid-cols-2 gap-2">
            <NumberField label={t("E, GPa")} value={eGpa} onChange={setEGpa} />
            <NumberField label={t("I, cm⁴")} value={iCm4} onChange={setICm4} />
            <NumberField label={t("Uniform load, kN/m")} value={udl} onChange={setUdl} />
            <NumberField label={t("Load factor")} value={factor} onChange={setFactor} />
          </div>
          <p className="text-xs text-muted">{t("Supports: pin at the start, roller at the end.")}</p>
          <label className="flex items-start gap-2 text-xs">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            {t("The axis endpoints in the IFC are the support centres.")}
          </label>
          <button className={btnPrimary} type="submit" disabled={busy}>
            {busy ? t("Checking…") : t("Run beam check")}
          </button>
        </form>
        {start.isError && <ErrorState error={start.error} />}
        {job?.status === "error" && <p className="text-sev-critical">{job.error_message ?? t("The beam check failed.")}</p>}
        {runs.isError && <ErrorState error={runs.error} retry={() => runs.refetch()} />}
        {latest && <RunResult run={latest} />}
      </div>
    </Panel>
  );
}
