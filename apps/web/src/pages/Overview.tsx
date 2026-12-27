import { Upload } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import type { FindingGroup, Model, Revision, RevisionSummary } from "../api/client";
import { useAuditSummary, useFindingGroups, useModels, useProjects, useRequiredSections, useRevision, useRevisions } from "../api/queries";
import {
  btn, btnPrimary, bytes, ConceptBadge, date, fmt, PageHeader, Panel, Q, RevisionCodes, Severity, SEVERITIES,
} from "../ui";
import { ConceptForm } from "./ConceptForm";
import { CopilotPanel } from "../copilot/CopilotPanel";
import { NameForm } from "./Projects";
import { ModelSectionForm, RequiredSectionsPanel } from "./SectionSettings";
import { Dashboard } from "./Dashboard";
import { ClashPanel } from "./Clash";
import { CoordinationPanel } from "./Coordination";
import { DeliveryPlanCheck } from "./DeliveryPlanCheck";
import { DecisionBadge, GatePolicyPanel } from "./Gate";
import { IdsLibrary } from "./IdsLibrary";
import { UploadCard } from "./UploadCard";
import { useT } from "../i18n";

export function Overview() {
  const projectId = Number(useParams().projectId);
  const [params, setParams] = useSearchParams();
  const project = useProjects().data?.find((p) => p.id === projectId);
  const models = useModels(projectId);
  const sections = useRequiredSections(projectId);
  const modelId = Number(params.get("model")) || models.data?.[0]?.id;
  const model = models.data?.find((m) => m.id === modelId);
  const canWrite = project?.role === "owner" || project?.role === "editor";
  const { t } = useT();

  return (
    <div className="mx-auto max-w-6xl space-y-5 py-2">
      <PageHeader title={project?.name ?? t("Project {id}", { id: projectId })} items={[{ label: t("Projects"), to: "/" }]}
        actions={<Link className={btn} to={`/projects/${projectId}/members`}>{t("Members")}</Link>} />
      <Dashboard projectId={projectId} />
      <Panel
        title={t("Models")}
        actions={canWrite && (
          <NameForm
            key={projectId}
            label={t("Model name")}
            placeholder={t("New model name, e.g. Architecture")}
            submit={t("Create model")}
            path={`/projects/${projectId}/models`}
            invalidate={[["models", projectId], ["gate", "coordination", projectId]]}
            sectionCodes={sections.data?.available_sections ?? []}
            onCreated={(id) => setParams({ model: String(id) })}
          />
        )}
      >
        <Q q={models} empty={(d) => d.length === 0 && t("No models yet. A model holds the revisions of one discipline file, e.g. Architecture or Structure.")}>
          {(ms: Model[]) => (
            <div role="tablist" aria-label={t("Models")} className="flex flex-wrap gap-2">
              {ms.map((m) => (
                <button
                  key={m.id}
                  role="tab"
                  aria-selected={m.id === modelId}
                  className={m.id === modelId ? btnPrimary : btn}
                  onClick={() => setParams({ model: String(m.id) })}
                >
                  {m.name} {m.section && <span className="font-mono text-xs">{m.section}</span>} {m.concept && <ConceptBadge />}
                </button>
              ))}
            </div>
          )}
        </Q>
      </Panel>
      {canWrite && model && <UploadCard key={`upload-${model.id}`} model={model} firstRevisionOnly />}
      {canWrite && model && sections.data && (
        <Panel title={t("Model settings")}>
          <div className="px-3 py-2">
            <ModelSectionForm key={model.id} model={model} codes={sections.data.available_sections} />
          </div>
        </Panel>
      )}
      {modelId != null && <ModelOverview modelId={modelId} />}
      <Q q={sections}>
        {(settings) => <RequiredSectionsPanel key={projectId} projectId={projectId} settings={settings} canWrite={canWrite} />}
      </Q>
      <CoordinationPanel projectId={projectId} />
      <DeliveryPlanCheck key={`plan-${projectId}`} projectId={projectId} />
      <ClashPanel projectId={projectId} canWrite={project?.role !== "viewer"} />
      <IdsLibrary projectId={projectId} canWrite={canWrite} />
      <GatePolicyPanel projectId={projectId} />
      {project != null && project.role !== "viewer" && (
        <Panel title={t("New concept model")}>
          <ConceptForm projectId={projectId} onCreated={(id) => setParams({ model: String(id) })} />
        </Panel>
      )}
      {modelId != null && <CopilotPanel projectId={projectId} />}
    </div>
  );
}

function ModelOverview({ modelId }: { modelId: number }) {
  const revisions = useRevisions(modelId);
  const latest = revisions.data?.at(-1);
  const { t } = useT();
  return (
    <>
      <div className="flex justify-end gap-2">
        <Link className={btnPrimary} to={`/models/${modelId}/upload`}>
          <Upload size={14} aria-hidden /> {t("Upload revision")}
        </Link>
        <Link className={btn} to={`/models/${modelId}/revisions`}>
          {t("Compare revisions")}
        </Link>
      </div>
      <Q q={revisions} empty={(d) => d.length === 0 && t("No revisions yet. Upload an IFC file to start.")}>
        {(revs: Revision[]) => (
          <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
            {latest && <LatestRevision revisionId={latest.id} decision={latest.decision} />}
            <Panel title={t("Revision timeline")}>
              <ol className="space-y-1">
                {[...revs].reverse().map((r) => (
                  <TimelineRow key={r.id} r={r} />
                ))}
              </ol>
            </Panel>
          </div>
        )}
      </Q>
    </>
  );
}

function TimelineRow({ r }: { r: Revision }) {
  const { t } = useT();
  return (
    <li className="flex items-center gap-3 border-t border-line py-1.5 text-sm first:border-0">
      <span className="w-8 font-semibold">r{r.seq}</span>
      <span className="min-w-0 flex-1 text-muted">
        {date(r.created_at)}
        <RevisionCodes suitability={r.suitability} revision_code={r.revision_code} />
      </span>
      <span className="w-14 text-right" title={t("Model Health Index")}>
        {fmt(r.score)}
      </span>
      {r.decision && <DecisionBadge decision={r.decision} testId="timeline-decision" />}
      <Link className="text-accent hover:underline" to={`/revisions/${r.id}/quality`}>
        {t("Quality")}
      </Link>
    </li>
  );
}

function LatestRevision({ revisionId, decision }: { revisionId: number; decision: Revision["decision"] }) {
  const rev = useRevision(revisionId);
  const { t } = useT();
  return (
    <Panel title={t("Latest revision")}>
      <Q q={rev} rows={6}>
        {(r: RevisionSummary) => <RevisionStats r={r} decision={decision} />}
      </Q>
    </Panel>
  );
}

function RevisionStats({ r, decision }: { r: RevisionSummary; decision: Revision["decision"] }) {
  const summary = useAuditSummary(r.latest_audit_id);
  const findings = useFindingGroups(r.latest_audit_id);
  const counts = Object.entries(r.class_counts as Record<string, number>).sort((a, b) => b[1] - a[1]);
  const elements = counts.reduce((s, [, n]) => s + n, 0);
  const mhi = summary.data?.mhi;
  const { t } = useT();
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label={t("Revision")} value={`r${r.seq}`} sub={`${r.schema_name} · ${bytes(r.file_size)}`} />
        <Stat label={t("Elements")} value={String(elements)} sub={t("{n} classes", { n: counts.length })} />
        <Stat label={t("Health index")} value={fmt(mhi?.score)} sub={<>
          {mhi?.score != null && mhi.coverage != null
            ? t("Index {score} of 100 over {covered}% of checks run; {rest}% not checked", { score: fmt(mhi.score), covered: fmt(mhi.coverage, 0), rest: fmt(100 - mhi.coverage, 0) })
            : t("{n}% of checks ran", { n: fmt(mhi?.coverage, 0) })}
          {decision && <div className="mt-1"><DecisionBadge decision={decision} /></div>}
        </>} />
        <Stat label={t("Findings")} value={findings.data ? String(findings.data.reduce((s, g) => s + g.n, 0)) : "—"} sub={t("reported")} />
      </dl>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <h3 className="mb-1 text-xs font-medium text-muted">{t("Findings by severity")}</h3>
          <Q q={findings} empty={(d) => d.length === 0 && (r.latest_audit_id == null ? t("Not audited.") : t("No findings."))}>
            {(gs: FindingGroup[]) => <SeverityCounts groups={gs} />}
          </Q>
        </div>
        <div>
          <h3 className="mb-1 text-xs font-medium text-muted">{t("Elements by class")}</h3>
          <table className="w-full text-sm">
            <tbody>
              {counts.map(([cls, n]) => (
                <tr key={cls} className="border-t border-line first:border-0">
                  <td className="py-1">{cls}</td>
                  <td className="py-1 text-right">{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {r.latest_audit_id != null && (
          <Link className={btn} to={`/revisions/${r.id}/quality`}>
            {t("Open Quality Center")}
          </Link>
        )}
        <Link className={btn} to={`/revisions/${r.id}/explorer`}>
          {t("Open 3D model")}
        </Link>
        <Link className={btn} to={`/revisions/${r.id}/quantities`}>
          {t("Quantities")}
        </Link>
        <Link className={btn} to={`/revisions/${r.id}/rooms`}>
          {t("Room programme")}
        </Link>
        <Link className={btn} to={`/revisions/${r.id}/query`}>
          {t("Query")}
        </Link>
      </div>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub: ReactNode }) {
  return (
    <div className="rounded border border-line bg-raised px-3 py-2.5">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="text-2xl font-light tracking-tight tabular-nums">{value}</dd>
      <dd className="text-xs text-muted">{sub}</dd>
    </div>
  );
}

function SeverityCounts({ groups }: { groups: FindingGroup[] }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {SEVERITIES.map((s) => (
          <tr key={s} className="border-t border-line first:border-0">
            <td className="py-1">
              <Severity value={s} />
            </td>
            <td className="py-1 text-right">{groups.filter((g) => g.severity === s).reduce((n, g) => n + g.n, 0)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
