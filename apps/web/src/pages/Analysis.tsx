import { CancelJob } from "./CancelJob";
import { useQueryClient } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { download, type AnalysisRun, type AnalysisRunIn } from "../api/client";
import { useAnalysisRuns, useCan, useJob, useRevision, useRunAnalysis } from "../api/queries";
import { ratioText, selfWeightBlock } from "../beam";
import { useT } from "../i18n";
import { btn, btnPrimary, date, ErrorState, fmt, input, Panel, RoleNote } from "../ui";

/** An empty field leaves the value for the worker to resolve. */
const num = (s: string, scale: number) => (s.trim() === "" ? undefined : Number(s) * scale);

type LoadIn = NonNullable<AnalysisRunIn["loads"]>[number];
type InputSource = AnalysisRun["input_sources"][string];

function NumberField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      {label}
      <input className={`${input} w-full text-fg`} type="number" min={0} step="any" value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function SourceLabel({ source }: { source: InputSource }) {
  const { t } = useT();
  return (
    <span className="block text-muted">
      {source.source === "ifc" ? t("From IFC") : t("Entered by user")}
      {source.evidence && ` · ${source.evidence}`}
      {source.note === "fillets_ignored" && ` · ${t("I-section fillets are ignored.")}`}
    </span>
  );
}

function RunResult({ run }: { run: AnalysisRun }) {
  const { t } = useT();
  const r = run.result_json;
  const span = run.geometry_json?.span_m;
  const outcome = { done: t("Calculated"), insufficient_data: t("Insufficient data"), rejected: t("Rejected") }[run.outcome];
  const sources = run.input_sources;
  const { e_pa, i_m4, a_m2 } = run.inputs_json;
  const rows: [string, string, InputSource?][] = [[t("Span, m"), fmt(span, 3), sources.span_m]];
  if (typeof e_pa === "number") rows.push([t("E, GPa"), fmt(e_pa / 1e9, 3), sources.e_pa]);
  if (typeof i_m4 === "number") rows.push([t("I, cm⁴"), fmt(i_m4 * 1e8, 3), sources.i_m4]);
  if (typeof a_m2 === "number") rows.push([t("Cross-sectional area, m²"), fmt(a_m2, 6), sources.a_m2]);
  if (r) {
    const mpa = (pa?: number | null) => (pa == null ? t("not computed") : fmt(pa / 1e6, 3));
    rows.push(
      [t("Factored load, kN/m"), fmt(r.w_n_per_m / 1e3, 3)],
      [t("Reaction at each support, kN"), fmt(r.reaction_start_n / 1e3, 3)],
      [t("Max moment, kN·m"), fmt(r.max_moment_nm / 1e3, 3)],
      [t("Max shear, kN"), fmt(r.max_shear_n == null ? null : r.max_shear_n / 1e3, 3)],
      [t("Bending stress σ = M/W, MPa"), mpa(r.bending_stress_pa)],
      [t("Shear stress τ, MPa"), mpa(r.shear_stress_pa)],
      [t("σ / f_y (no partial factors)"), r.bending_utilisation == null ? t("not computed") : ratioText(r.bending_utilisation)],
      [t("Max deflection, mm"), fmt(r.max_deflection_m * 1e3, 3)],
      [t("assumed L/250 (placeholder constant, pending_source; not a project setting)") + ", mm", fmt(r.deflection_limit_m == null ? null : r.deflection_limit_m * 1e3, 3)],
      [t("Limit source"), r.deflection_limit_source ?? "pending_source"],
      [t("Deflection / limit"), r.deflection_ratio == null ? t("not computed") : ratioText(r.deflection_ratio)],
    );
  }
  return (
    <div className="space-y-1 text-xs" data-testid="analysis-run">
      <div className="text-muted">
        #{run.id} · {date(run.created_at)} · {outcome}
      </div>
      {run.missing_json.length > 0 && <p>{t("Missing: {fields}", { fields: run.missing_json.join(", ") })}</p>}
      {run.reason && <p className="text-muted">{run.reason}</p>}
      <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-0.5">
        {rows.map(([k, v, source]) => (
          <div key={k} className="contents">
            <dt className="text-muted">
              {k}
              {source && <SourceLabel source={source} />}
            </dt>
            <dd className="text-right tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      {r && (
        <p className="text-sev-critical" data-testid="analysis-caution">
          {t("σ / f_y and deflection ratios: no lateral-torsional, local or shear buckling check; no partial safety factor γ_M.")}
        </p>
      )}
      {r && (r.assumptions ?? []).length > 0 && (
        <div>
          <div className="text-muted">{t("Assumptions")}</div>
          <ul className="list-disc pl-4" data-testid="analysis-assumptions">
            {(r.assumptions ?? []).map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </div>
      )}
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
  const { write } = useCan(useRevision(revisionId).data?.project_id);
  const [eGpa, setEGpa] = useState("");
  const [iCm4, setICm4] = useState("");
  const [udl, setUdl] = useState("");
  const [factor, setFactor] = useState("");
  const [slsFactor, setSlsFactor] = useState("");
  const [fyMpa, setFyMpa] = useState("");
  const [swFactor, setSwFactor] = useState("");
  const [swSls, setSwSls] = useState("");
  const [material, setMaterial] = useState<"" | "steel" | "other">("");
  const [confirmed, setConfirmed] = useState(false);
  const [selfWeightFor, setSelfWeightFor] = useState<string>();
  const [jobId, setJobId] = useState<number>();
  const job = useJob(jobId).data;
  const latest = runs.data?.find((r) => r.beam_global_id === globalId);
  const selfWeight = latest?.self_weight;
  const beamKey = `${revisionId}:${globalId}`;
  const includeSelfWeight = selfWeightFor === beamKey;
  const slsStated = num(slsFactor, 1) != null;
  const swBlock = selfWeightBlock({
    included: confirmed && includeSelfWeight && !!selfWeight,
    factor: num(swFactor, 1),
    slsStated,
    sls: num(swSls, 1),
  });

  useEffect(() => {
    if (job?.status !== "done" && job?.status !== "error") return;
    if (job.status === "done") setJobId(undefined);
    qc.invalidateQueries({ queryKey: ["analysis-runs", revisionId] });
  }, [job, revisionId, qc]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (swBlock) return;
    const manualLoad = { udl_n_per_m: num(udl, 1e3), factor: num(factor, 1), sls_factor: num(slsFactor, 1) };
    const loads: LoadIn[] = Object.values(manualLoad).every((v) => v == null) ? [] : [manualLoad];
    if (confirmed && includeSelfWeight && selfWeight) {
      loads.push({ udl_n_per_m: selfWeight.udl_n_per_m, factor: num(swFactor, 1), sls_factor: slsStated ? num(swSls, 1) : undefined });
    }
    const body = {
      beam_global_id: globalId,
      e_pa: num(eGpa, 1e9),
      i_m4: num(iCm4, 1e-8),
      fy_pa: num(fyMpa, 1e6),
      material_class: material || undefined,
      support_start: "pin" as const,
      support_end: "roller" as const,
      idealization_confirmed: confirmed || undefined,
      loads,
    };
    start.mutate(body, { onSuccess: (r) => setJobId(r.job_id) });
  };
  const busy = start.isPending || (jobId != null && job?.status !== "error" && job?.status !== "cancelled");

  return (
    <Panel>
      <div className="space-y-2 text-sm">
        <p role="note" className="rounded border-2 border-sev-critical px-2 py-1 text-xs font-semibold text-sev-critical">
          {t("Not for design — unverified analysis")}. {t("Engineering aid, not a code check")}.
        </p>
        <form className="space-y-2" onSubmit={submit}>
          <div className="grid grid-cols-2 gap-2">
            <NumberField label={t("E, GPa")} value={eGpa} onChange={setEGpa} />
            <NumberField label={t("I, cm⁴")} value={iCm4} onChange={setICm4} />
            <NumberField label={t("Uniform load, kN/m")} value={udl} onChange={setUdl} />
            <NumberField label={t("Load factor")} value={factor} onChange={setFactor} />
            <NumberField label={t("f_y, MPa")} value={fyMpa} onChange={setFyMpa} />
            <NumberField label={t("SLS factor (deflection)")} value={slsFactor} onChange={setSlsFactor} />
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Material")}
              <select className={`${input} w-full text-fg`} value={material} onChange={(e) => setMaterial(e.target.value as typeof material)}>
                <option value="">{t("Not stated")}</option>
                <option value="steel">{t("Steel")}</option>
                <option value="other">{t("Other (concrete, timber, ...)")}</option>
              </select>
            </label>
          </div>
          <p className="text-xs text-muted">{t("Leave E and I blank to use IFC values. I is taken about the horizontal bending axis derived from the beam placement; if that cannot be derived, enter it.")}</p>
          <p className="text-xs text-muted">{t("No load combinations are applied: enter the loads and factors you want checked. Without SLS factors, deflection uses the load factor.")}</p>
          <p className="text-xs text-muted">{t("Supports: pin at the start, roller at the end.")}</p>
          <label className="flex items-start gap-2 text-xs">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            {t("The axis endpoints in the IFC are the support centres.")}
          </label>
          {selfWeight ? (
            <label className="flex items-start gap-2 text-xs">
              <input
                type="checkbox"
                checked={confirmed && includeSelfWeight}
                disabled={!confirmed}
                onChange={(e) => setSelfWeightFor(e.target.checked ? beamKey : undefined)}
              />
              <span>
                {t("Add self-weight ({load} kN/m)", { load: fmt(selfWeight.udl_n_per_m / 1e3, 3) })}
                <SourceLabel source={selfWeight.source} />
              </span>
            </label>
          ) : !latest && (
            <p className="text-xs text-muted">{t("Run the beam check to look for IFC self-weight.")}</p>
          )}
          {confirmed && includeSelfWeight && selfWeight && (
            <div className="grid grid-cols-2 gap-2">
              <NumberField label={t("Self-weight factor")} value={swFactor} onChange={setSwFactor} />
              {slsStated && <NumberField label={t("Self-weight SLS factor")} value={swSls} onChange={setSwSls} />}
            </div>
          )}
          {swBlock && (
            <p role="alert" className="text-xs text-sev-critical">
              {swBlock === "factor" ? t("Enter the self-weight factor before running the check.") : t("Enter the self-weight SLS factor before running the check.")}
            </p>
          )}
          <button className={btnPrimary} type="submit" disabled={!write || busy || !!swBlock}>
            {busy ? t("Checking…") : t("Run beam check")}
          </button>
          {!write && <RoleNote />}
        </form>
        {start.isError && <ErrorState error={start.error} />}
        <CancelJob job={job} />
        {job?.status === "error" && (
          <>
            <p className="text-sev-critical">{job.error_message ?? t("The beam check failed.")}</p>
            {job.error_code && <small className="text-xs text-muted font-mono">{job.error_code}</small>}
          </>
        )}
        {runs.isError && <ErrorState error={runs.error} retry={() => runs.refetch()} />}
        {latest && <RunResult run={latest} />}
      </div>
    </Panel>
  );
}
