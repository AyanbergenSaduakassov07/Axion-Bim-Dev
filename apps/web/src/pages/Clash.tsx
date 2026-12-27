import { CancelJob } from "./CancelJob";
import { useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";
import { download, type ClashIgnoreRule, type ClashResult, type ClashRun } from "../api/client";
import { useClashRuns, useCoordination, useJob, useRunClash } from "../api/queries";
import { locale, useT, type T } from "../i18n";
import { btn, btnPrimary, date, ErrorState, fmt, input, Panel, Status } from "../ui";
import { clashReasonText } from "./gate-reasons";
import { Triage } from "./clash/Triage";
import { clashScene, ClashViewer, type SceneRequest } from "./clash/ClashViewer";
import { PairPicker, type PairRow } from "./clash/PairPicker";
import { buildPairSettings, DEFAULT_TOLERANCE_MM, MAX_CLEARANCE_MM, MAX_TOLERANCE_MM, MIN_CLEARANCE_MM, pairKey, type Pair, type PairOverrides } from "./clash/pairSettings";
import { ZonePairPicker } from "./clash/ZonePairPicker";
import { buildZoneRun, splitPatterns, type ZoneElementGlobs } from "./clash/zonePairs";

// shortcut: mirrors the backend L4 defaults (services/clash.DEFAULT_IGNORE_RULES); expose them via the API if they start to change
const DEFAULT_IGNORE_RULES: ClashIgnoreRule[] = [
  { a_class: "IfcCovering", b_class: "*" },
  { a_class: "IfcFurnishingElement", b_class: "*" },
];

type Mode = ClashRun["mode"];
type Model = { id: number; name: string };

function modelRoleRunLabel(t: T, run: ClashRun) {
  if (run.mode === "openings") return t("Door and window approach");
  if (run.mode === "zones") {
    const label = t("Zones");
    return run.zone_names?.length ? `${label} · ${run.zone_names.join(", ")}` : label;
  }
}

function PairSettingsSummary({ run, models }: { run: ClashRun; models: Model[] }) {
  const { t } = useT();
  if (!run.pair_settings?.length) return null;
  const names = new Map(models.map(({ id, name }) => [id, name]));
  return (
    <ul className="space-y-1 text-xs text-muted">
      {run.pair_settings.map(({ a_model_id: a, b_model_id: b, tolerance_m, clearance_m, responsible, zone_names }) => {
        const threshold = run.mode === "clearance" ? clearance_m ?? run.clearance_m : tolerance_m;
        const mm = threshold == null ? "—" : (threshold * 1000).toLocaleString(locale(), { maximumSignificantDigits: 15 });
        const globs = zone_names ?? run.zone_names;
        const settings = run.mode === "zones" ? globs?.join(", ") ?? t("All spaces") : t("{mm} mm", { mm });
        return (
          <li key={`${a}:${b}`}>
            {names.get(a) ?? `#${a}`} × {names.get(b) ?? `#${b}`}: {settings}
            {responsible && ` · ${responsible}`}
          </li>
        );
      })}
    </ul>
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
    <fieldset className="space-y-1 text-xs text-muted" data-testid="clash-ignore">
      <legend>{t("Ignore rules")}</legend>
      <div className="flex flex-wrap items-center gap-2">
        {rules.length === 0 && <span>{t("None: every class pair is checked.")}</span>}
        {rules.map((r, i) => (
          <span key={`${r.a_class}|${r.b_class}|${i}`} className="inline-flex items-center gap-1 rounded border border-line px-1.5 py-0.5 text-fg">
            {r.a_class} × {r.b_class === "*" ? t("any class") : r.b_class}
            <button type="button" aria-label={t("Remove ignore rule")} className="text-muted hover:text-fg" onClick={() => setRules(rules.filter((_, j) => j !== i))}>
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
        <button type="button" className="text-muted hover:text-fg hover:underline" onClick={() => setRules(DEFAULT_IGNORE_RULES)}>
          {t("Restore defaults")}
        </button>
      </div>
    </fieldset>
  );
}

function ZoneModelSelect({ label, models, value, onChange }: {
  label: string; models: Model[]; value: number | undefined; onChange: (id: number) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      {label}
      <select className={`${input} text-fg`} value={value ?? ""} disabled={!models.length} onChange={(e) => onChange(Number(e.target.value))}>
        {models.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
      </select>
    </label>
  );
}

/** Clash checks across the latest revisions of the project's models. */
export function ClashPanel({ projectId, canWrite }: { projectId: number; canWrite: boolean }) {
  const { t } = useT();
  const formId = useId();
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
  const openProject = () => setScene({
    revisions: deliveries,
    georef, // "fail" never reaches here: the button is disabled
  });
  const [pairsOff, setPairsOff] = useState<Set<string>>(new Set());
  const [pairOverrides, setPairOverrides] = useState<PairOverrides>({});
  const [rules, setRules] = useState<ClashIgnoreRule[]>(DEFAULT_IGNORE_RULES);
  const start = useRunClash(projectId);
  const [mode, setMode] = useState<Mode>("hard");
  const [toleranceMm, setToleranceMm] = useState(DEFAULT_TOLERANCE_MM);
  const [clearanceMm, setClearanceMm] = useState(50);
  const [scope, setScope] = useState<number | "models">("models"); // a model id: clashes inside that model
  const [aClasses, setAClasses] = useState("");
  const [bClasses, setBClasses] = useState("");
  const [sourceModelId, setSourceModelId] = useState<number>();
  const [elementModelId, setElementModelId] = useState<number>();
  const [zoneNames, setZoneNames] = useState("");
  const [zoneElementGlobs, setZoneElementGlobs] = useState<ZoneElementGlobs>({});
  const sourceModel = models.find((m) => m.id === sourceModelId)?.id ?? models[0]?.id;
  const elementModel = models.find((m) => m.id === elementModelId)?.id ?? models[0]?.id;
  const zoneElements = models; // the zone model itself may hold the elements (one-file projects)
  const zoneRun = mode === "zones" ? buildZoneRun(sourceModel, zoneElements.map(({ id }) => id), zoneElementGlobs, zoneNames) : undefined;
  const [jobId, setJobId] = useState<number>();
  const [selected, setSelected] = useState<number>();
  const job = useJob(jobId).data;
  const runId = selected ?? runs.data?.[0]?.id;
  const run = runs.data?.find((r) => r.id === runId);
  const usesModelRoles = mode === "zones" || mode === "openings";
  const pairRows = allPairs(models);
  const checkedPairs = pairRows.flatMap(({ pair }) => pairsOff.has(pairKey(pair)) ? [] : [pair]);
  const openClash = (result: ClashResult) => {
    setScene(clashScene(run?.mode === "zones" ? result : { ...result, reason: null }, georef));
  };

  useEffect(() => {
    if (job?.status !== "done" && job?.status !== "error") return;
    if (job.status === "done") setJobId(undefined);
    const id = (job.result as { clash_run_id?: number } | null)?.clash_run_id;
    if (id != null) setSelected(id);
    qc.invalidateQueries({ queryKey: ["clash-runs", projectId] });
  }, [job, projectId, qc]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const onSuccess = (r: { job_id: number }) => setJobId(r.job_id);
    if (mode === "zones") {
      if (zoneRun) start.mutate(zoneRun, { onSuccess });
      return;
    }
    if (mode === "openings") {
      if (sourceModel == null || elementModel == null) return;
      start.mutate({ mode, model_pairs: [[sourceModel, elementModel]] }, { onSuccess });
      return;
    }
    // clearance runs omit the hidden hard-mode tolerance so the API default applies
    const base = mode === "clearance" ? { mode, clearance_m: clearanceMm / 1000 } : { tolerance_m: toleranceMm / 1000 };
      const pairs: Pair[] | null = scope !== "models" ? [[scope, scope]] : pairsOff.size ? checkedPairs : null;
      const pairSettings = scope === "models" ? buildPairSettings(
        checkedPairs, pairOverrides, mode, (mode === "hard" ? toleranceMm : DEFAULT_TOLERANCE_MM) / 1000,
      ) : undefined;
      const body = {
        ...base, model_pairs: pairs, ignore_rules: rules, a_classes: splitPatterns(aClasses), b_classes: splitPatterns(bClasses),
        ...(pairSettings && { pair_settings: pairSettings }),
      };
    start.mutate(body, { onSuccess });
  };
  const busy = start.isPending || (jobId != null && job?.status !== "error" && job?.status !== "cancelled");
  const pct = job?.status === "running" ? Math.round(job.progress * 100) : 0; // G-32: per model pair
  const checkingLabel = pct > 0 ? t("Checking clashes… {n}%", { n: pct }) : t("Checking clashes…");
  const noPairs = mode === "zones" ? !zoneRun
    : mode === "openings" ? sourceModel == null || elementModel == null
      : scope === "models" && pairsOff.size > 0 && checkedPairs.length === 0;

  return (
    <Panel title={t("Clash detection")} actions={
      <button type="button" className={btn} disabled={!deliveries.length || georeferencing === "fail"} onClick={openProject}>
        {t("Open project 3D")}
      </button>
    }>
      <div className="space-y-3 px-3 py-2 text-sm">
        {georeferencing === "fail" && (
          <p className="text-sev-high" role="status">{t("Project 3D is unavailable because the models have incompatible map conversions.")}</p>
        )}
        {scene && <ClashViewer scene={scene} close={closeScene} />}
        <form id={formId} className="flex flex-wrap items-end gap-2" onSubmit={submit}>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Check")}
            <select className={`${input} text-fg`} value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
              <option value="hard">{t("Hard clashes")}</option>
              <option value="clearance">{t("Clearance")}</option>
              <option value="zones">{t("Spaces as zones")}</option>
              <option value="openings">{t("Doors and windows")}</option>
            </select>
          </label>
          {mode === "hard" && (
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
          )}
          {mode === "clearance" && (
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Clearance, mm")}
              <input
                className={`${input} w-24 text-fg`}
                type="number"
                min={MIN_CLEARANCE_MM}
                max={MAX_CLEARANCE_MM}
                step="any"
                required
                value={clearanceMm}
                onChange={(e) => setClearanceMm(Number(e.target.value))}
              />
            </label>
          )}
          {usesModelRoles && (
            <>
              <ZoneModelSelect
                label={mode === "zones" ? t("Zones from") : t("Doors and windows from")}
                models={models} value={sourceModel} onChange={(id) => {
                  setSourceModelId(id);
                  setZoneElementGlobs({});
                }}
              />
              {mode === "zones" ? (
                <>
                  <label className="flex flex-col gap-1 text-xs text-muted">
                    {t("Zone name globs (comma or space separated, empty = all spaces)")}
                    <input className={`${input} text-fg`} value={zoneNames} onChange={(e) => setZoneNames(e.target.value)} />
                  </label>
                  <ZonePairPicker models={zoneElements} elementGlobs={zoneElementGlobs} runGlobs={zoneNames}
                    onChange={(id, globs) => setZoneElementGlobs((current) => ({ ...current, [id]: globs }))} />
                </>
              ) : (
                <ZoneModelSelect label={t("Elements from")} models={models} value={elementModel} onChange={setElementModelId} />
              )}
            </>
          )}
          <button className={btnPrimary} type="submit" disabled={busy || noPairs}>
            {busy ? checkingLabel : t("Run clash check")}
          </button>
          {runs.data && runs.data.length > 0 && (
            <label className="ml-auto flex flex-col gap-1 text-xs text-muted">
              {t("Run")}
              <select className={`${input} text-fg`} value={runId} onChange={(e) => setSelected(Number(e.target.value))}>
                {runs.data.map((r) => {
                  const label = modelRoleRunLabel(t, r);
                  return (
                    <option key={r.id} value={r.id}>
                      #{r.id} · {date(r.created_at)} · {t("{n} clashes", { n: r.result_count })}
                      {label && ` · ${label}`}
                    </option>
                  );
                })}
              </select>
            </label>
          )}
          {run && (
            <button type="button" className={btn} onClick={() => download(`/clash-runs/${run.id}/bcf`)}>
              <Download size={14} aria-hidden /> {t("Download BCF")}
            </button>
          )}
        </form>
        {!usesModelRoles && (
          <>
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Scope")}
              <select className={`${input} w-56 text-fg`} aria-label={t("Scope")} value={scope} onChange={(e) => setScope(e.target.value === "models" ? "models" : Number(e.target.value))}>
                <option value="models">{t("Between models")}</option>
                {models.map((m) => (
                  <option key={m.id} value={m.id}>{t("Inside {name}", { name: m.name })}</option>
                ))}
              </select>
            </label>
            {scope !== "models" ? (
              <div className="flex flex-wrap items-end gap-2 text-xs text-muted" data-testid="clash-classes">
                <label className="flex flex-col gap-1">
                  {t("Classes A (empty = all)")}
                  <input className={`${input} w-56 text-fg`} placeholder="IfcDuctSegment" value={aClasses} onChange={(e) => setAClasses(e.target.value)} />
                </label>
                <label className="flex flex-col gap-1">
                  {t("Classes B (empty = all)")}
                  <input className={`${input} w-56 text-fg`} placeholder="IfcBeam" value={bClasses} onChange={(e) => setBClasses(e.target.value)} />
                </label>
              </div>
            ) : (
              <PairPicker
                formId={formId} pairs={pairRows} off={pairsOff} setOff={setPairsOff}
                mode={mode} overrides={pairOverrides} setOverrides={setPairOverrides}
              />
            )}
            <IgnoreRules rules={rules} setRules={setRules} />
          </>
        )}
        {start.isError && <ErrorState error={start.error} />}
        <CancelJob job={job} />
        {job?.status === "error" && (
          <>
            <p className="text-sev-critical">{job.error_message ?? t("The clash check failed.")}</p>
            {job.error_code && <small className="text-xs text-muted font-mono">{job.error_code}</small>}
          </>
        )}
        {runs.isError && <ErrorState error={runs.error} retry={() => runs.refetch()} />}
        {run && (
          <div className="space-y-2">
            <div className="space-y-1" data-testid="clash-run">
              <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
                <Status value={run.status} />
                <span>
                  {modelRoleRunLabel(t, run) ?? (run.mode === "clearance"
                    ? t("Clearance {mm} mm", { mm: fmt((run.clearance_m ?? 0) * 1000, 0) })
                    : t("Tolerance {mm} mm", { mm: fmt(run.tolerance_m * 1000, 0) }))}
                </span>
                <span>{fmt(run.duration_s, 2)} s</span>
                <span>{t("Model pairs: {n}", { n: run.model_pairs.length })}</span>
                {run.reason?.split("\n").map((reason) => (
                  <span key={reason} className={reason.startsWith("site_far_apart") ? "text-sev-high" : ""} role={run.status === "done" ? "status" : undefined}>
                    {clashReasonText(t, reason)}
                  </span>
                ))}
              </p>
              <PairSettingsSummary run={run} models={models} />
            </div>
            {run.status === "done" && <Triage key={run.id} run={run} runs={runs.data ?? []} canWrite={canWrite} onOpenClash={openClash} />}
          </div>
        )}
        {!usesModelRoles && (
          <p className="text-xs text-muted">
            {t("Checks the latest revision of each selected model pair, or one model against itself by class. Parts of one aggregate are not compared.")}
          </p>
        )}
      </div>
    </Panel>
  );
}

function allPairs(models: Model[]): PairRow[] {
  return models.flatMap((m, i) => models.slice(i + 1).map((n) => ({ pair: [m.id, n.id] as Pair, label: `${m.name} × ${n.name}` })));
}
