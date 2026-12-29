import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, FileUp, LoaderCircle } from "lucide-react";
import { Link } from "react-router";
import { unzip } from "three/addons/libs/fflate.module.js";
import { postForm, type IdsEntry, type Model } from "../api/client";
import { addIds, useEvents, useGate, useIdsLibrary, useJob, useRevisions } from "../api/queries";
import { useT, type T } from "../i18n";
import { btn, btnPrimary, bytes, ErrorState, input, Panel } from "../ui";
import { CancelJob } from "./CancelJob";
import { disciplineMismatch } from "./discipline";
import { revisionOutcome } from "./fix-loop";
import { decisionLabel, stageLabel, STAGES, TONE } from "./Gate";

const NONE = "";
const NEW = "new";
// Bound browser allocations to the server's default IFC upload limit.
const MAX_IFCZIP_BYTES = 500 * 1024 * 1024;

export async function prepareIfcFile(file: File, t: T): Promise<File> {
  if (/\.ifc$/i.test(file.name)) return file;
  if (!/\.ifczip$/i.test(file.name)) throw new Error(t("Choose an .ifc or .ifczip file."));
  if (file.size > MAX_IFCZIP_BYTES) throw new Error(t("The IFCZIP or its IFC exceeds 500 MiB."));

  const data = new Uint8Array(await file.arrayBuffer().catch(() => {
    throw new Error(t("Could not read the IFCZIP file."));
  }));
  const archive = await new Promise<{ files: Record<string, Uint8Array>; matches: number; exceedsLimit: boolean }>((resolve, reject) => {
    let matches = 0;
    let exceedsLimit = false;
    unzip(data, {
      filter: ({ name, size, originalSize }) => {
        if (!/\.ifc$/i.test(name)) return false;
        if (++matches !== 1) return false;
        // Bound both stored and deflated entries before allocating their output.
        exceedsLimit = Math.max(size, originalSize) > MAX_IFCZIP_BYTES;
        return !exceedsLimit;
      },
    }, (error, files) => {
      if (error) reject(error);
      else resolve({ files, matches, exceedsLimit });
    });
  }).catch(() => {
    throw new Error(t("Could not read the IFCZIP file."));
  });
  if (archive.matches !== 1) throw new Error(t("The IFCZIP must contain exactly one .ifc file."));
  if (archive.exceedsLimit) throw new Error(t("The IFCZIP or its IFC exceeds 500 MiB."));
  const entry = Object.entries(archive.files)[0];
  if (!entry) throw new Error(t("Could not read the IFCZIP file."));
  const [name, content] = entry;
  return new File([content as Uint8Array<ArrayBuffer>], name.split(/[/\\]/).pop() ?? name);
}

type UploadCardProps = {
  model: Model;
  firstRevisionOnly?: boolean;
};

export function UploadCard({ model, firstRevisionOnly = false }: UploadCardProps) {
  const { t } = useT();
  const revisions = useRevisions(model.id);
  const empty = revisions.data?.length === 0;
  const [ifc, setIfc] = useState<File | null>(null);
  const [stage, setStage] = useState("");
  const [ids, setIds] = useState<File | null>(null);
  const [picked, setPicked] = useState<string | null>(null); // null uses the project default
  const library = useIdsLibrary(model.project_id).data ?? [];
  const idsChoice = picked ?? library.find((entry) => entry.is_default)?.ids_hash ?? NONE;
  const upload = useMutation({
    mutationFn: async ({ file, form }: { file: File; form: FormData }) => {
      const prepared = await prepareIfcFile(file, t);
      const idsHash = idsChoice === NEW ? ids && (await addIds(model.project_id, ids)).ids_hash : idsChoice;
      if (idsHash) form.set("ids_hash", idsHash);
      form.set("file", prepared);
      return (await postForm<{ job_id: number }>(`/models/${model.id}/revisions`, form)).job_id;
    },
  });
  const busy = upload.isPending || upload.isSuccess;
  const canSubmit = ifc && stage && (idsChoice !== NEW || ids);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSubmit || busy) return;
    const form = new FormData(event.currentTarget);
    form.set("geometry", String(form.has("geometry")));
    upload.mutate({ file: ifc, form });
  };

  // The revisions cache is refreshed on completion. Keep this upload's result visible.
  if (firstRevisionOnly && !empty && !busy) return null;
  return (
    <div className="space-y-4">
      {empty && !busy && <p className="text-sm text-muted">{t("Export your model to IFC using IFC4 Reference View in Revit or the IFC4 Reference View translator in Archicad, then drop the file here.")}</p>}
      <form onSubmit={submit}>
        <fieldset disabled={busy} className="space-y-4">
          <IfcPicker file={ifc} onPick={setIfc} disabled={busy} />
          <RevisionFields stage={stage} onStage={setStage} />
          <div className="grid gap-3 sm:grid-cols-2">
            <IdsPicker model={model} library={library} choice={idsChoice} file={ids} onChoose={setPicked} onPick={setIds} />
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" name="geometry" defaultChecked />
              {t("Compute geometry volumes (slower)")}
            </label>
          </div>
          <button className={btnPrimary} disabled={!canSubmit}>
            {upload.isPending ? t("Uploading…") : t("Upload and audit")}
          </button>
        </fieldset>
      </form>
      {upload.isPending && (
        <div role="status" className="space-y-1 text-sm text-muted">
          <progress aria-label={t("Uploading…")} className="w-full" />
          <p>{t("Uploading the file. Keep this tab open; processing can take a few minutes.")}</p>
        </div>
      )}
      {upload.isError && <ErrorState error={upload.error} />}
      {upload.data != null && <JobStatus jobId={upload.data} modelId={model.id} showAudit onRetry={upload.reset} />}
    </div>
  );
}

function IfcPicker({ file, onPick, disabled }: { file: File | null; onPick: (file: File | null) => void; disabled: boolean }) {
  const { t } = useT();
  const [over, setOver] = useState(false);
  return (
    <label
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!disabled && e.dataTransfer.files[0]) onPick(e.dataTransfer.files[0]);
      }}
      className={`flex cursor-pointer flex-col items-center gap-2 rounded border-2 border-dashed px-4 py-10 text-sm focus-within:border-accent ${over ? "border-accent bg-raised" : "border-line bg-panel"}`}
    >
      <FileUp size={24} className="text-muted" aria-hidden />
      <span>{file ? `${file.name} (${bytes(file.size)})` : t("Drop an .ifc or .ifczip file here, or click to choose")}</span>
      <input type="file" accept=".ifc,.ifczip" className="sr-only" aria-label={t("IFC file")} onChange={(e) => onPick(e.target.files?.[0] ?? null)} />
    </label>
  );
}

function RevisionFields({ stage, onStage }: { stage: string; onStage: (stage: string) => void }) {
  const { t } = useT();
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <label className="block text-xs text-muted">
        <span className="block">{t("Stage")}</span>
        <select required name="stage" className={`${input} w-full text-fg`} value={stage} onChange={(e) => onStage(e.target.value)}>
          <option value="" disabled>{t("Select a stage")}</option>
          {STAGES.map((s) => <option key={s} value={s}>{stageLabel(t, s)}</option>)}
          <option value="unknown">{t("Unknown (strict)")}</option>
        </select>
      </label>
      <label className="block text-xs text-muted">
        <span className="block">{t("Suitability code")} ({t("optional")})</span>
        <input className={`${input} w-full text-fg`} name="suitability" maxLength={64} />
      </label>
      <label className="block text-xs text-muted">
        <span className="block">{t("Revision code")} ({t("optional")})</span>
        <input className={`${input} w-full text-fg`} name="revision_code" maxLength={64} />
      </label>
    </div>
  );
}

type IdsPickerProps = {
  model: Model;
  library: IdsEntry[];
  choice: string;
  file: File | null;
  onChoose: (choice: string) => void;
  onPick: (file: File | null) => void;
};

function IdsPicker({ model, library, choice, file, onChoose, onPick }: IdsPickerProps) {
  const { t } = useT();
  const idsName = choice === NEW ? file?.name : library.find((entry) => entry.ids_hash === choice)?.name;
  const mismatch = idsName && disciplineMismatch(model.name, idsName);
  return (
    <div className="space-y-1 text-sm">
      <label className="block text-xs text-muted">
        <span className="block">{t("IDS requirements (optional)")}</span>
        <select className={`${input} w-full text-fg`} value={choice} onChange={(e) => onChoose(e.target.value)}>
          <option value={NONE}>{t("None")}</option>
          {library.map((e) => (
            <option key={e.id} value={e.ids_hash}>{e.is_default ? `${e.name} ★` : e.name}</option>
          ))}
          <option value={NEW}>{t("Upload a new file…")}</option>
        </select>
      </label>
      {mismatch && (
        <p role="status" className="text-xs text-sev-high">
          {t("This IDS looks {ids}, but the model looks {model}: check you picked the right requirements.", { ids: t(mismatch[1]), model: t(mismatch[0]) })}
        </p>
      )}
      {choice === NEW && (
        <label className={`${btn} max-w-full focus-within:outline-2 focus-within:outline-accent`}>
          <span className="truncate">{file ? file.name : t("Choose .ids file")}</span>
          <input type="file" accept=".ids,.xml" aria-label={t("IDS file")} className="sr-only" onChange={(e) => onPick(e.target.files?.[0] ?? null)} />
        </label>
      )}
    </div>
  );
}

type JobStatusProps = {
  jobId: number;
  modelId: number;
  showAudit?: boolean;
  onRetry?: () => void;
};

type JobResult = { revision_id?: number; audit_run_id?: number; created?: boolean; comparison_id?: number | null };

export function JobStatus({ jobId, modelId, showAudit = false, onRetry }: JobStatusProps) {
  const q = useJob(jobId);
  const qc = useQueryClient();
  const job = q.data;
  const result = job?.result as JobResult | null | undefined;
  const revisionId = result?.revision_id;
  const { t } = useT();
  useEffect(() => {
    if (job?.status !== "done") return;
    qc.invalidateQueries({ queryKey: ["revisions"] });
    qc.invalidateQueries({ queryKey: ["revision", revisionId] });
    qc.invalidateQueries({ queryKey: ["ids"] }); // an IDS uploaded with this revision joined the library
  }, [job?.status, qc, revisionId]);

  return (
    <Panel title={t("Job {id}", { id: jobId })}>
      <div aria-live="polite" className="space-y-2 text-sm">
        {q.isError && <ErrorState error={q.error} retry={() => q.refetch()} />}
        {(!job || job.status === "queued" || job.status === "running") && !q.isError && (
          <div className="space-y-2">
            <p className="flex items-center gap-2">
              {!showAudit && <LoaderCircle size={16} className="animate-spin text-accent" aria-hidden />}
              {job?.status === "running" ? t("Extracting, auditing and comparing…") : t("Queued…")}
            </p>
            {showAudit && <progress aria-label={t("Audit progress")} max={1} value={job?.progress || undefined} />}
          </div>
        )}
        <CancelJob job={job} />
        {job?.status === "cancelled" && onRetry && <button type="button" className={btn} onClick={onRetry}>{t("Retry")}</button>}
        {job?.status === "error" && (
          <>
            <ErrorState error={Object.assign(new Error(job.error_message ?? t("Processing failed.")), { code: job.error_code ?? "" })} retry={onRetry} />
          </>
        )}
        {job?.status === "done" && result && revisionId != null && (
          <CompletedJob revisionId={revisionId} modelId={modelId} result={result} showAudit={showAudit} />
        )}
      </div>
    </Panel>
  );
}

function CompletedJob({ revisionId, modelId, result, showAudit }: {
  revisionId: number; modelId: number; result: JobResult; showAudit: boolean;
}) {
  const { t } = useT();
  return (
    <div className="space-y-2">
      <p className="flex items-center gap-2">
        <CircleCheck size={16} className="text-ok" aria-hidden />
        {result.created === false ? t("Done — identical file, existing revision reused.") : t("Done.")}
      </p>
      {showAudit && (result.audit_run_id != null
        ? <AuditVerdict auditId={result.audit_run_id} />
        : <p>{t("Audit verdict unavailable.")}</p>)}
      {result.comparison_id != null && <Outcome comparisonId={result.comparison_id} />}
      <div className="flex flex-wrap gap-2">
        <Link className={btnPrimary} to={`/revisions/${revisionId}/quality`}>
          {showAudit ? t("Open findings") : t("Open Quality Center")}
        </Link>
        {showAudit && <Link className={btn} to={`/revisions/${revisionId}/explorer`}>{t("Open in 3D")}</Link>}
        {result.comparison_id != null && (
          <Link className={btn} to={`/models/${modelId}/revisions?head=${revisionId}`}>
            {t("See changes since the previous revision")}
          </Link>
        )}
      </div>
    </div>
  );
}

/** Where the previous revision's findings went. Only a new verdict counts as resolved. */
function Outcome({ comparisonId }: { comparisonId: number }) {
  const { t } = useT();
  const events = useEvents(comparisonId);
  if (events.isError) return <ErrorState error={events.error} retry={() => events.refetch()} />;
  if (!events.data) return null;
  const o = revisionOutcome(events.data);
  return (
    <p data-testid="revision-outcome">
      {t("Since the previous revision: resolved {resolved}, still open {open}, new {added}.", { resolved: o.resolved, open: o.stillOpen, added: o.added })}
      {o.uncertain > 0 && ` ${t("Cannot tell whether fixed: {n}.", { n: o.uncertain })}`}
      {o.withdrawn > 0 && ` ${t("Element removed, not fixed: {n}.", { n: o.withdrawn })}`}
    </p>
  );
}

function AuditVerdict({ auditId }: { auditId: number }) {
  const { t } = useT();
  const gate = useGate(auditId);
  if (gate.isError) return <ErrorState error={gate.error} retry={() => gate.refetch()} />;
  if (gate.isPending) return <p>{t("Loading audit verdict…")}</p>;
  const { decision, reasons } = gate.data;
  const count = reasons.find((reason) => reason.code === "blocking_findings")?.n as number | undefined;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span>{t("Automated information check result (not an acceptance decision)")}</span>
      <span className={`rounded border px-2 py-0.5 font-semibold ${TONE[decision]}`}>{decisionLabel(t, decision)}</span>
      <span>{t("Blocking findings: {count}", { count: count ?? 0 })}</span>
    </div>
  );
}
