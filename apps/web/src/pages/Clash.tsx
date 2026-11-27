import { useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { download, type ClashIgnoreRule, type ClashResult } from "../api/client";
import { useClashRuns, useCoordination, useJob, useRunClash } from "../api/queries";
import { useT } from "../i18n";
import { btn, btnPrimary, date, ErrorState, fmt, input, num, Panel, Status } from "../ui";
import { Triage } from "./clash/Triage";
import { clashScene, ClashViewer, type SceneRequest } from "./clash/ClashViewer";

const MAX_TOLERANCE_MM = 500; // backend limit 0.5 m
// shortcut: mirrors the backend L4 defaults (services/clash.DEFAULT_IGNORE_RULES); expose them via the API if they start to change
const DEFAULT_IGNORE_RULES: ClashIgnoreRule[] = [
  { a_class: "IfcCovering", b_class: "*" },
  { a_class: "IfcFurnishingElement", b_class: "*" },
];

type Mode = "hard" | "clearance";
type Pair = [number, number];
type Model = { id: number; name: string };
const pairKey = ([a, b]: Pair) => `${a}-${b}`;

/** Every cross-model pair, checked by default; sends null (all pairs) while all stay checked. */
function PairPicker({ models, off, setOff }: { models: Model[]; off: Set<string>; setOff: (s: Set<string>) => void }) {
  const { t } = useT();
  const pairs = allPairs(models);
  if (pairs.length < 2) return null;
  const toggle = (k: string) => {
    const next = new Set(off);
    if (!next.delete(k)) next.add(k);
    setOff(next);
  };
  return (
    <fieldset className="space-y-1 rounded-md border border-line bg-raised px-2 pb-1 text-xs text-muted" data-testid="clash-pairs">
      <legend className="px-1 font-mono text-[11px] uppercase tracking-wide">{t("Model pairs")}</legend>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {pairs.map(({ pair, label }) => (
          <label key={pairKey(pair)} className="flex min-h-8 items-center gap-1.5 text-fg">
            <input type="checkbox" className="accent-accent" checked={!off.has(pairKey(pair))} onChange={() => toggle(pairKey(pair))} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function IgnoreRules({ rules, setRules }: { rules: ClashIgnoreRule[]; setRules: (r: ClashIgnoreRule[]) => void }) {
  const { t } = useT();
  const [a, setA] = useState("");
  const [b, setB] = useState("*");
  const add = () => {
    if (!a.trim() || !b.trim()) return;
    setRules([...rules, { a_class: a.trim(), b_class: b.trim() }]);
    setA("");
    setB("*");
  };
  return (
    <fieldset className="space-y-1 rounded-md border border-line bg-raised p-2 text-xs text-muted" data-testid="clash-ignore">
      <legend className="px-1 font-mono text-[11px] uppercase tracking-wide">{t("Ignore rules")}</legend>
      <div className="flex flex-wrap items-center gap-2">
        {rules.length === 0 && <span>{t("None: every class pair is checked.")}</span>}
        {rules.map((r, i) => (
          <span key={`${r.a_class}|${r.b_class}|${i}`} className="inline-flex items-center gap-1 rounded-md border border-line bg-panel pl-2 font-mono text-fg">
            {r.a_class} × {r.b_class === "*" ? t("any class") : r.b_class}
            <button type="button" aria-label={t("Remove ignore rule")} className="min-h-8 min-w-8 cursor-pointer rounded-r-md text-muted hover:bg-accent-soft hover:text-accent" onClick={() => setRules(rules.filter((_, j) => j !== i))}>
              ×
            </button>
          </span>
        ))}
        <input className={`${input} w-40 text-fg`} placeholder="IfcCovering" aria-label={t("Ignored class")} value={a} onChange={(e) => setA(e.target.value)} />
        <span>×</span>
        <input className={`${input} w-40 text-fg`} aria-label={t("Against class (* = any)")} value={b} onChange={(e) => setB(e.target.value)} />
        <button type="button" className={btn} onClick={add}>
          {t("Add rule")}
        </button>
        <button type="button" className={btn} onClick={() => setRules(DEFAULT_IGNORE_RULES)}>
          {t("Restore defaults")}
        </button>
      </div>
    </fieldset>
  );
}

/** Hard or clearance clashes between the latest revisions of the project's models (P18 R4). */
export function ClashPanel({ projectId, canWrite }: { projectId: number; canWrite: boolean }) {
  const { t } = useT();
  const qc = useQueryClient();
  const runs = useClashRuns(projectId);
  const coordination = useCoordination(projectId).data;
  // Only models with delivered revisions can be paired or rendered.
  const deliveries = (coordination?.models ?? []).flatMap(({ model_id, revision_id, name }) =>
    revision_id == null ? [] : [{ id: model_id, revisionId: revision_id, name }],
  );
  const models: Model[] = deliveries;
  const georeferencing = coordination?.checks.find((check) => check.check === "georeferencing")?.status;
  const [scene, setScene] = useState<SceneRequest>();
  const closeScene = () => setScene(undefined);
  const georef = georeferencing === "fail" || georeferencing === "warning" ? georeferencing : undefined;
  const openClash = (result: ClashResult) => setScene(clashScene(result, georef));
  const openProject = () => setScene({
    revisions: deliveries,
    georef, // "fail" never reaches here: the button is disabled
  });
  const [pairsOff, setPairsOff] = useState<Set<string>>(new Set());
  const [rules, setRules] = useState<ClashIgnoreRule[]>(DEFAULT_IGNORE_RULES);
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
    const base = mode === "clearance" ? { mode, clearance_m: clearanceMm / 1000 } : { tolerance_m: toleranceMm / 1000 };
    const body = { ...base, model_pairs: pairsOff.size ? selectedPairs(models, pairsOff) : null, ignore_rules: rules };
    start.mutate(body, { onSuccess: (r) => setJobId(r.job_id) });
  };
  const busy = start.isPending || jobId != null;
  const noPairs = pairsOff.size > 0 && selectedPairs(models, pairsOff).length === 0;

  return (
    <Panel title={t("Clash detection")} actions={
      <button type="button" className={btn} disabled={!deliveries.length || georeferencing === "fail"} onClick={openProject}>
        {t("Open project 3D")}
      </button>
    }>
      <div className="space-y-3 text-sm">
        {georeferencing === "fail" && (
          <p className="text-sev-high" role="status">{t("Project 3D is unavailable because the models have incompatible map conversions.")}</p>
        )}
        {scene && <ClashViewer scene={scene} close={closeScene} />}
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
                className={`${input} ${num} w-24 text-fg`}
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
                className={`${input} ${num} w-24 text-fg`}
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
          <button className={btnPrimary} type="submit" disabled={busy || noPairs}>
            {busy ? t("Checking clashes…") : t("Run clash check")}
          </button>
          {runs.data && runs.data.length > 0 && (
            <label className="ml-auto flex flex-col gap-1 text-xs text-muted">
              {t("Run")}
              <select className={`${input} max-w-full font-mono text-muted`} value={runId} onChange={(e) => setSelected(Number(e.target.value))}>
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
        <PairPicker models={models} off={pairsOff} setOff={setPairsOff} />
        <IgnoreRules rules={rules} setRules={setRules} />
        {start.isError && <ErrorState error={start.error} />}
        {job?.status === "error" && <p className="text-sev-critical">{job.error_message ?? t("The clash check failed.")}</p>}
        {runs.isError && <ErrorState error={runs.error} retry={() => runs.refetch()} />}
        {run && (
          <div className="space-y-2">
            <p className="flex flex-wrap items-center gap-2 rounded-md border border-line bg-raised px-2 py-1.5 text-xs text-muted" data-testid="clash-run">
              <Status value={run.status} />
              <span className="font-mono tabular-nums">
                {run.mode === "clearance"
                  ? t("Clearance {mm} mm", { mm: fmt((run.clearance_m ?? 0) * 1000, 0) })
                  : t("Tolerance {mm} mm", { mm: fmt(run.tolerance_m * 1000, 0) })}
              </span>
              <span className="font-mono tabular-nums">{fmt(run.duration_s, 2)} s</span>
              <span className="font-mono tabular-nums">{t("Model pairs: {n}", { n: run.model_pairs.length })}</span>
              {run.reason && <span>{run.reason}</span>}
            </p>
            {run.status === "done" && <Triage key={run.id} run={run} runs={runs.data ?? []} canWrite={canWrite} onOpenClash={openClash} />}
          </div>
        )}
        <p className="text-xs text-muted">
          {t("Checks the latest revision of each selected model pair. Elements of the same model are not compared.")}
        </p>
      </div>
    </Panel>
  );
}

function allPairs(models: Model[]): { pair: Pair; label: string }[] {
  return models.flatMap((m, i) => models.slice(i + 1).map((n) => ({ pair: [m.id, n.id] as Pair, label: `${m.name} × ${n.name}` })));
}

const selectedPairs = (models: Model[], off: Set<string>): Pair[] => allPairs(models).map((p) => p.pair).filter((p) => !off.has(pairKey(p)));
