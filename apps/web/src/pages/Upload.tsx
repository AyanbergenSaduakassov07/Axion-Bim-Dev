import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, FileUp, LoaderCircle } from "lucide-react";
import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { postForm } from "../api/client";
import { addIds, useIdsLibrary, useJob, useModel, useProjects } from "../api/queries";
import type { paths } from "../api/schema";
import { useT } from "../i18n";
import { disciplineMismatch } from "./discipline";
import { btn, btnPrimary, ErrorState, input, PageHeader, Panel } from "../ui";

const NONE = "";
const NEW = "new";
type UploadStage =
  paths["/api/v1/models/{model_id}/revisions"]["post"]["requestBody"]["content"]["multipart/form-data"]["stage"];

/** idsChoice: a library ids_hash, NONE, or NEW (then the file is added to the project library first). */
async function upload(
  projectId: number, modelId: number, form: FormData, idsChoice: string, idsFile: File | null,
) {
  const idsHash = idsChoice === NEW ? idsFile && (await addIds(projectId, idsFile)).ids_hash : idsChoice;
  if (idsHash) form.append("ids_hash", idsHash);
  return (await postForm<{ job_id: number }>(`/models/${modelId}/revisions`, form)).job_id;
}

export function Upload() {
  const modelId = Number(useParams().modelId);
  const [ifc, setIfc] = useState<File | null>(null);
  const [stage, setStage] = useState<UploadStage | "">("");
  const [ids, setIds] = useState<File | null>(null);
  const [picked, setPicked] = useState<string | null>(null); // null = untouched: use the project default
  const [geometry, setGeometry] = useState(true);
  const [over, setOver] = useState(false);
  const model = useModel(modelId).data;
  const project = useProjects().data?.find((p) => p.id === model?.project_id);
  const library = useIdsLibrary(model?.project_id).data ?? [];
  const idsChoice = picked ?? library.find((e) => e.is_default)?.ids_hash ?? NONE;
  const idsName = idsChoice === NEW ? ids?.name : library.find((e) => e.ids_hash === idsChoice)?.name;
  const mismatch = model && idsName ? disciplineMismatch(model.name, idsName) : null;
  const m = useMutation({
    mutationFn: (form: FormData) => upload(model!.project_id, modelId, form, idsChoice, ids),
  });
  const { t } = useT();

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f) setIfc(f);
  };
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!ifc || !model || !stage) return;
    const form = new FormData(e.currentTarget);
    form.set("file", ifc);
    form.set("stage", stage);
    form.set("geometry", String(geometry));
    m.mutate(form);
  };

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title={model ? t("Upload revision to {model}", { model: model.name }) : t("Upload revision")}
        items={model ? [
          { label: project?.name ?? t("Project {id}", { id: model.project_id }), to: `/projects/${model.project_id}` },
          { label: model.name, to: `/projects/${model.project_id}?model=${model.id}` },
        ] : [{ label: t("Projects"), to: "/" }]} />
      <form onSubmit={submit} className="space-y-4">
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded border-2 border-dashed px-4 py-10 text-sm ${over ? "border-accent bg-raised" : "border-line bg-panel"}`}
        >
          <FileUp size={24} className="text-muted" aria-hidden />
          <span>{ifc ? `${ifc.name} (${(ifc.size / 1e6).toFixed(2)} MB)` : t("Drop an .ifc file here, or click to choose")}</span>
          <input type="file" accept=".ifc" className="sr-only" aria-label={t("IFC file")} onChange={(e) => setIfc(e.target.files?.[0] ?? null)} />
        </label>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="block text-xs text-muted">
            <span className="block">{t("Stage")}</span>
            <select required className={`${input} w-full text-fg`} value={stage}
              onChange={(e) => setStage(e.target.value as UploadStage)}>
              <option value="" disabled>{t("Select a stage")}</option>
              <option value="concept">{t("Concept")}</option>
              <option value="design">{t("Design")}</option>
              <option value="construction">{t("Construction")}</option>
              <option value="handover">{t("Handover")}</option>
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
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1 text-sm">
            <label className="block text-xs text-muted">
              <span className="block">{t("IDS requirements (optional)")}</span>
              <select className={`${input} w-full text-fg`} value={idsChoice} onChange={(e) => setPicked(e.target.value)}>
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
            {idsChoice === NEW && (
              <label className={`${btn} max-w-full`}>
                <span className="truncate">{ids ? ids.name : t("Choose .ids file")}</span>
                <input type="file" accept=".ids,.xml" aria-label={t("IDS file")} className="sr-only" onChange={(e) => setIds(e.target.files?.[0] ?? null)} />
              </label>
            )}
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={geometry} onChange={(e) => setGeometry(e.target.checked)} />
            {t("Compute geometry volumes (slower)")}
          </label>
        </div>
        <button className={btnPrimary} disabled={!ifc || !model || !stage || (idsChoice === NEW && !ids) || m.isPending || m.isSuccess}>
          {m.isPending ? t("Uploading…") : t("Upload and audit")}
        </button>
      </form>
      {m.isError && <ErrorState error={m.error} />}
      {m.data != null && <JobStatus jobId={m.data} modelId={modelId} />}
    </div>
  );
}

export function JobStatus({ jobId, modelId }: { jobId: number; modelId: number }) {
  const q = useJob(jobId);
  const qc = useQueryClient();
  const job = q.data;
  const result = job?.result as { revision_id?: number; created?: boolean; comparison_id?: number | null } | null | undefined;
  const { t } = useT();
  useEffect(() => {
    if (job?.status !== "done") return;
    qc.invalidateQueries({ queryKey: ["revisions"] });
    qc.invalidateQueries({ queryKey: ["revision", result?.revision_id] });
    qc.invalidateQueries({ queryKey: ["ids"] }); // an IDS uploaded with this revision joined the library
  }, [job?.status, qc, result?.revision_id]);

  return (
    <Panel title={t("Job {id}", { id: jobId })}>
      <div aria-live="polite" className="space-y-2 text-sm">
        {q.isError && <ErrorState error={q.error} retry={() => q.refetch()} />}
        {(!job || job.status === "queued" || job.status === "running") && !q.isError && (
          <p className="flex items-center gap-2">
            <LoaderCircle size={16} className="animate-spin text-accent" aria-hidden />
            {job?.status === "running" ? t("Extracting, auditing and comparing…") : t("Queued…")}
          </p>
        )}
        {job?.status === "error" && <ErrorState error={new Error(job.error_message ?? t("Processing failed."))} />}
        {job?.status === "done" && result?.revision_id != null && (
          <div className="space-y-2">
            <p className="flex items-center gap-2">
              <CircleCheck size={16} className="text-ok" aria-hidden />
              {result.created === false ? t("Done — identical file, existing revision reused.") : t("Done.")}
            </p>
            <div className="flex flex-wrap gap-2">
              <Link className={btnPrimary} to={`/revisions/${result.revision_id}/quality`}>
                {t("Open Quality Center")}
              </Link>
              {result.comparison_id != null && (
                <Link className={btn} to={`/models/${modelId}/revisions?head=${result.revision_id}`}>
                  {t("See changes since the previous revision")}
                </Link>
              )}
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
}
