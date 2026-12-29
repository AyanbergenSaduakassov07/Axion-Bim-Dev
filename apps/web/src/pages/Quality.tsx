import { CancelJob } from "./CancelJob";
import { Highlighter, TriangleAlert, X } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useParams, useSearchParams } from "react-router";
import type { AuditSummary, Dimension, Finding, Mhi, RuleMeta } from "../api/client";
import { useAuditSummary, useCan, useFindings, useGate, useIdsLibrary, useIssues, useReaudit, useRevision, useRevisionAudits } from "../api/queries";
import { tokenLabel, useT, type T } from "../i18n";
import { btn, Empty, ErrorState, fmt, Panel, Q, RevisionNav, SEVERITIES, Severity, Status, tokenColor } from "../ui";
import { ReportExport } from "./ComparisonView";
import { CoverageView } from "./CoverageView";
import { FixGuide } from "./FixGuide";
import { useFocus, Viewport, type FocusResult, type Viewer } from "../viewer/Viewport";
import { FindingsTable } from "./FindingsTable";
import { GateDecision } from "./Gate";
import { PrecheckCard } from "./PrecheckCard";
import { countCriticalFindings } from "./critical-findings";
import { reasonText } from "./gate-reasons";
import { packLine } from "./pack-line";
import { ruleSource } from "./rule-source";
import { BcfImport, BulkIssueBar, IssueEditor } from "./IssueControls";

export function Quality() {
  const revisionId = Number(useParams().revisionId);
  const [params] = useSearchParams();
  const { hash, key } = useLocation();
  const rev = useRevision(revisionId);
  const requestedAudit = Number(params.get("audit")) || undefined;
  const latestAudit = rev.data?.latest_audit_id;
  const historical = requestedAudit != null && rev.data != null && requestedAudit !== latestAudit;
  const archived = useRevisionAudits(revisionId, historical);
  const auditId = historical ? archived.data?.find((audit) => audit.id === requestedAudit)?.id : latestAudit;
  const summary = useAuditSummary(auditId);
  const modelId = rev.data?.model_id;
  const issueList = useIssues(modelId);
  const issues = useMemo(() => new Map((issueList.data ?? []).map((i) => [i.identity_key, i])), [issueList.data]);
  const linked = params.get("finding"); // deep link: fetch just that finding
  const [picked, setPicked] = useState<Finding | null>(null);
  const [unpicked, setUnpicked] = useState(false);
  const linkedFinding = useFindings(auditId, { identity_key: linked ?? undefined }, { size: 1, enabled: linked != null });
  const finding = picked ?? (unpicked ? undefined : linkedFinding.data?.[0]);
  const selected = finding?.identity_key ?? null;
  const setSelected = (f: Finding | null) => (setPicked(f), setUnpicked(f == null));
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const focus = useFocus(viewer, finding?.global_id);
  const { t } = useT();
  useEffect(() => {
    if (hash === "#findings" && summary.data) document.getElementById("findings")?.scrollIntoView();
  }, [hash, key, summary.data]);

  if (historical && archived.isError) return <ErrorState error={archived.error} retry={() => archived.refetch()} />;
  const missing = historical && archived.data && auditId == null
    ? t("Audit unavailable for this revision.")
    : rev.data && latestAudit == null && !historical ? t("This revision has not been audited yet.") : null;
  if (missing) return <div className="space-y-3"><RevisionNav revisionId={revisionId} title={t("Quality Center")} /><Empty>{missing}</Empty></div>;
  return (
    <div className="flex h-[var(--page-h,calc(100dvh-4.5rem))] flex-col gap-3 overflow-y-auto">
      <RevisionNav revisionId={revisionId} title={t("Quality Center")} actions={auditId != null && <ReportExport auditId={auditId} />} />
      <Q q={summary} rows={4}>
        {(s: AuditSummary) => (
          <>
            {auditId != null && <GateDecision auditId={auditId} revisionId={revisionId} />}
            {auditId != null && <PrecheckCard auditId={auditId} />}
            <div role="status" className="rounded border border-line bg-panel px-3 py-2 text-sm" data-testid="check-completeness">
              {s.completeness == null
                ? t("Legacy audit — rerun required")
                : s.completeness.complete
                  ? t("Required checks complete")
                  : t("Unresolved rules: {rules}", { rules: s.completeness.unresolved_rule_ids.join(", ") })}
              {s.evidence_manifest_sha256 && <div className="mt-1 break-all font-mono text-xs text-muted">{t("Evidence manifest SHA-256")}: {s.evidence_manifest_sha256}</div>}
            </div>
            {auditId != null && <CoverageView auditId={auditId} summary={s} />}
            {auditId != null && <HealthHeader mhi={s.mhi} auditId={auditId} />}
            <IdsUsed projectId={rev.data?.project_id} revisionId={revisionId} hash={s.reproducibility.ids_hash as string | null} packs={s.packs ?? []} />
          </>
        )}
      </Q>
      <div className="grid min-h-[28rem] flex-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,400px)]">
        <section id="findings" className="flex min-h-0 min-w-0 flex-col rounded border border-line bg-panel">
          {auditId != null && (
            <FindingsTable key={auditId} auditId={auditId} selected={selected} onSelect={setSelected} issues={issues}
              toolbar={(rows) => (
                <>
                  <HighlightAll viewer={viewer} rows={rows} />
                  {modelId != null && <BulkIssueBar modelId={modelId} rows={rows} />}
                  {modelId != null && <BcfImport modelId={modelId} />}
                </>
              )}
            />
          )}
        </section>
        <div className="flex min-h-0 flex-col gap-3">
          {rev.data && (
            <Viewport
              className="h-64 shrink-0"
              fileUrl={`/api/v1/revisions/${revisionId}/file`}
              sha={rev.data.file_sha256}
              onViewer={setViewer}
              overlay={finding && <FocusNote result={focus} modelLevel={finding.global_id == null} />}
            />
          )}
          {finding && (
            <FindingDetail f={finding} rule={summary.data?.rules.find((r) => r.id === finding.rule_id)} onClose={() => setSelected(null)}>
              <FixGuide finding={finding} modelId={modelId} />
              {modelId != null && <IssueEditor key={finding.identity_key} modelId={modelId} identityKey={finding.identity_key} issue={issues.get(finding.identity_key)} />}
            </FindingDetail>
          )}
        </div>
      </div>
    </div>
  );
}

const NOTE: Record<FocusResult, string | null> = {
  ok: null,
  no_geometry: "Element has no renderable geometry.",
  not_found: "Element not found in the 3D model.",
};

function FocusNote({ result, modelLevel }: { result: FocusResult | null; modelLevel: boolean }) {
  const { t } = useT();
  const note = result && NOTE[result];
  const text = modelLevel ? t("Model-level finding: no element to show.") : note && t(note);
  if (!text) return null;
  return (
    <div role="status" className="absolute inset-x-2 bottom-2 rounded border border-line bg-raised px-2 py-1 text-xs">
      {text}
    </div>
  );
}

/** Colour every element in the current filter by its worst severity; toggle off clears. */
function HighlightAll({ viewer, rows }: { viewer: Viewer | null; rows: Finding[] }) {
  const [on, setOn] = useState(false);
  const { t } = useT();
  const toggle = async () => {
    if (!viewer) return;
    const groups = new Map<string, string[]>();
    if (!on) {
      const worst = new Map<string, number>();
      for (const f of rows) {
        if (!f.global_id || f.status === "pass" || f.status === "not_applicable") continue;
        const rank = SEVERITIES.indexOf(f.severity as (typeof SEVERITIES)[number]);
        worst.set(f.global_id, Math.min(rank, worst.get(f.global_id) ?? rank));
      }
      for (const [gid, rank] of worst) {
        const color = tokenColor(`sev-${SEVERITIES[rank]}`);
        groups.set(color, [...(groups.get(color) ?? []), gid]);
      }
    }
    await viewer.highlight(groups);
    setOn(!on);
  };
  return (
    <button className={`${btn} mb-0.5`} onClick={toggle} disabled={!viewer} aria-pressed={on}>
      <Highlighter size={14} aria-hidden /> {on ? t("Clear highlight") : t("Color filtered findings in 3D")}
    </button>
  );
}

function HealthHeader({ mhi, auditId }: { mhi: Mhi; auditId: number }) {
  const dims = Object.entries(mhi.dimensions);
  const { t } = useT();
  const gate = useGate(auditId).data;
  const criticalCount = countCriticalFindings(mhi.blocking, gate?.report_only_keys);
  const hasCriticalFindings = criticalCount > 0;
  const reportOnly = gate?.reasons.find((r) => r.code === "schema_report_only");
  const reportOnlyNote = gate && reportOnly ? reasonText(t, reportOnly, gate.policy, fmt) : null;
  const badgeTone = hasCriticalFindings ? "border-sev-critical text-sev-critical" : "border-line text-muted";
  const skipped = dims.filter(([, d]) => d.score == null);
  const evaluatedWeight = dims.reduce((s, [, d]) => s + (d.score == null ? 0 : d.weight), 0);
  return (
    <div className="grid gap-3 lg:grid-cols-[220px_1fr]">
      <div className="rounded border border-line bg-panel px-4 py-3">
        <div className="text-xs text-muted">{t("Model Health Index")}</div>
        <div className="text-4xl font-semibold" data-testid="mhi-score">
          {fmt(mhi.score)}
        </div>
        {mhi.score != null && mhi.coverage != null && (
          <div className="text-xs text-muted" data-testid="mhi-headline">
            {t("Index {score} of 100 over {covered}% of checks run; {rest}% not checked", { score: fmt(mhi.score), covered: fmt(mhi.coverage, 0), rest: fmt(100 - mhi.coverage, 0) })}
          </div>
        )}
        {mhi.score_low != null && mhi.score_high != null && mhi.score_high - mhi.score_low >= 0.05 && (
          <div className="text-xs text-muted" data-testid="mhi-interval">
            {t("range {low}–{high} if unchecked items fail or pass", { low: fmt(mhi.score_low), high: fmt(mhi.score_high) })}
          </div>
        )}
        <div className="text-xs text-muted">{t("Advisory: the delivery decision comes from cited requirements")}</div>
        {mhi.label && (
          <div className="mt-1 inline-block rounded border border-line px-2 py-0.5 text-xs" data-testid="mhi-label">
            {mhi.label === "partial" ? t("Partial") : mhi.label}
          </div>
        )}
        <div className="mt-1 text-xs text-muted">
          {t("{n}% of checks ran", { n: fmt(mhi.coverage, 0) })} · {t("config {v}", { v: mhi.config_version })}
          {mhi.requirement_set && (
            <span
              data-testid="mhi-requirement-set"
              title={[mhi.requirement_set.ruleset, ...mhi.requirement_set.packs].join(" · ")}
            >
              {" · "}
              {t("requirement set {id}", { id: mhi.requirement_set.id })}
            </span>
          )}
        </div>
        {mhi.entity_coverage != null && (
          <div className="text-xs text-muted" data-testid="mhi-entity-coverage">
            {t("{n}% of elements reached", { n: fmt(mhi.entity_coverage, 0) })}
          </div>
        )}
        {(hasCriticalFindings || reportOnlyNote) && (
          <div className={`mt-2 inline-flex items-start gap-1 rounded border px-2 py-0.5 text-xs ${badgeTone}`}>
            {hasCriticalFindings && <TriangleAlert size={12} className="mt-0.5 shrink-0" aria-hidden />}
            <span>
              {hasCriticalFindings && t("Blocking findings: {n}", { n: criticalCount })}
              {reportOnlyNote && <span className="block">{reportOnlyNote}</span>}
            </span>
          </div>
        )}
        {skipped.length > 0 && <PartialScore t={t} weight={evaluatedWeight} names={skipped.map(([n]) => n)} />}
        {mhi.notes
          .filter((n) => !n.endsWith("nothing evaluated, weight redistributed"))
          .map((n) => (
            <p key={n} className="mt-1 text-xs text-muted">
              {n}
            </p>
          ))}
      </div>
      <Panel title={t("Dimensions")}>
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted">
            <tr>
              {[t("Dimension"), t("Weight"), t("Score"), "", t("Pass"), t("Fail"), t("Warn"), t("Not checked"), t("Unavailable input"), t("Execution error"), t("Contribution")].map((h, i) => (
                <th key={i} className={`py-0.5 font-medium ${i > 3 ? "text-right" : ""}`}>
                  {h || <span className="sr-only">{t("Score")}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dims.map(([name, d]) => (
              <DimensionRow key={name} name={name} d={d} />
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}

function DimensionRow({ name, d }: { name: string; d: Dimension }) {
  const ne = d.score == null;
  const { t } = useT();
  return (
    <tr className="border-t border-line">
      <td className="py-1 pr-2">{tokenLabel(t, name)}</td>
      <td className="py-1 text-muted">{fmt(d.weight * 100, 0)}%</td>
      <td className="py-1">{ne ? <Status value="not_evaluated" /> : fmt(d.score)}</td>
      <td className="w-1/4 py-1 pr-2">
        <ScoreBar d={d} />
      </td>
      <Num n={d.passed} />
      <Num n={d.failed} cls={d.failed ? "text-sev-critical" : ""} />
      <Num n={d.warnings} />
      <Num n={d.not_evaluated} cls="text-ne" />
      <td className="py-1 text-right text-sev-info">{d.insufficient_data ?? "—"}</td>
      <Num n={d.errors} />
      <td className="py-1 text-right">{ne ? "—" : fmt(d.contribution)}</td>
    </tr>
  );
}

/** Pass share in ok, fail share in red; a dimension with nothing evaluated is hatched, never red. */
function ScoreBar({ d }: { d: Dimension }) {
  const { t } = useT();
  const label = d.score == null ? t("not evaluated") : t("{n} of 100", { n: fmt(d.score) });
  return (
    <div role="img" aria-label={label} title={label} className={`flex h-2 overflow-hidden rounded-sm bg-raised ${d.score == null ? "hatch" : ""}`}>
      {d.score != null && (
        <>
          <div className="bg-ok" style={{ width: `${d.score}%` }} />
          <div className="bg-sev-critical" style={{ width: `${100 - d.score}%` }} />
        </>
      )}
    </div>
  );
}

const Num = ({ n, cls = "" }: { n: number; cls?: string }) => <td className={`py-1 text-right ${n ? cls : "text-muted"}`}>{n}</td>;

function FindingDetail({ f, rule, onClose, children }: { f: Finding; rule?: RuleMeta; onClose: () => void; children?: ReactNode }) {
  const { t } = useT();
  return (
    <section aria-label={t("Finding detail")} className="min-h-0 flex-1 overflow-auto rounded border border-line bg-panel">
      <header className="flex items-center justify-between border-b border-line px-3 py-2">
        <h2 className="text-sm font-semibold">
          {f.rule_id} <span className="font-normal text-muted">v{f.rule_version}</span>
        </h2>
        <button className={btn} onClick={onClose} aria-label={t("Close finding detail")}>
          <X size={14} aria-hidden />
        </button>
      </header>
      <div className="space-y-3 p-3 text-sm">
        {rule && (
          <div>
            <div className="font-medium">{rule.name}</div>
            <p className="text-muted">{rule.description}</p>
          </div>
        )}
        {children}
        {f.status === "insufficient_data" && (
          <div className="rounded border border-line p-2" role="note">
            <div className="font-medium">{t("Missing inputs")}</div>
            <ul className="list-disc pl-5">{(f.evidence.missing_inputs as string[] ?? []).map((name) => <li key={name}>{name}</li>)}</ul>
          </div>
        )}
        <dl className="grid grid-cols-[96px_1fr] gap-x-2 gap-y-1">
          <dt className="text-muted">{t("Status")}</dt>
          <dd><Status value={f.status} /></dd>
          <dt className="text-muted">{t("Rule source")}</dt>
          <dd>{rule?.source?.kind === "ids" && f.source ? f.source.label : ruleSource(t, rule)}</dd>
          {rule?.required_inputs && <>
            <dt className="text-muted">{t("Required inputs")}</dt>
            <dd>{rule.required_inputs.join(", ") || "—"}</dd>
          </>}
          <dt className="text-muted">{t("Severity")}</dt>
          <dd><Severity value={f.severity} /></dd>
          <dt className="text-muted">{t("Element")}</dt>
          <dd>{f.ifc_class ? `${f.ifc_class} ${f.element_name ?? ""}` : t("model-level")}</dd>
          <dt className="text-muted">GlobalId</dt>
          <dd className="font-mono text-xs">{f.global_id ?? "—"}</dd>
          <dt className="text-muted">{t("Expected")}</dt>
          <dd>{f.expected ?? "—"}</dd>
          <dt className="text-muted">{t("Actual")}</dt>
          <dd>{f.actual ?? "—"}</dd>
          <dt className="text-muted">{t("Issue key")}</dt>
          <dd className="font-mono text-xs">{f.issue_key}</dd>
        </dl>
        <div>
          <div className="mb-1 text-xs text-muted">{t("Evidence")}</div>
          <pre className="overflow-auto rounded bg-bg p-2 font-mono text-xs">{JSON.stringify(f.evidence, null, 2)}</pre>
        </div>
      </div>
    </section>
  );
}

/** Every requirement set this audit evaluated: the IDS (library name, or file hash if removed) and the packs
 *  as recorded in the audit. A pack file that changed since offers a re-audit. */
function IdsUsed({ projectId, revisionId, hash, packs }: { projectId: number | undefined; revisionId: number; hash: string | null; packs: NonNullable<AuditSummary["packs"]> }) {
  const name = useIdsLibrary(projectId).data?.find((e) => e.ids_hash === hash)?.name;
  const reaudit = useReaudit(revisionId);
  const { write } = useCan(projectId);
  const { t } = useT();
  const lines = packs.map((p) => ({ id: p.id, ...packLine(t, p) }));
  return (
    <div className="text-xs text-muted" data-testid="requirements-checked">
      <p title={hash ?? undefined}>
        {hash ? t("Requirements checked: {name}", { name: name ?? `IDS ${hash.slice(0, 12)}` }) : t("No requirements file (IDS) was used in this audit.")}
      </p>
      {lines.map((l) => <p key={l.id}>{t("Standards pack: {name}", { name: l.text })}</p>)}
      {lines.some((l) => l.outdated) && (
        <div>
          <button className={btn} onClick={reaudit.start} disabled={!write || reaudit.busy}>{reaudit.busy ? t("Re-auditing…") : t("Re-audit")}</button>
          <CancelJob job={reaudit.job} />
          {reaudit.error && <span role="alert" className="ml-2 text-sev-high">{reaudit.error}</span>}
        </div>
      )}
    </div>
  );
}

/** A score computed on part of the weight reads better than it is; say so next to the number. */
function PartialScore({ t, weight, names }: { t: T; weight: number; names: string[] }) {
  return (
    <div role="note" className="mt-2 flex gap-1.5 rounded border border-sev-medium px-2 py-1 text-xs">
      <TriangleAlert size={14} className="mt-0.5 shrink-0 text-sev-medium" aria-hidden />
      <span>
        {t("Score covers {n}% of the weight. Not evaluated: {dims}.", {
          n: fmt(weight * 100, 0),
          dims: names.map((n) => tokenLabel(t, n)).join(", "),
        })}
        {names.includes("ids_compliance") && " " + t("Upload an IDS file to check project requirements.")}
      </span>
    </div>
  );
}
