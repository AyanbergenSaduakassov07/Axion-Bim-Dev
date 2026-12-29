import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Gate, GatePolicy } from "../api/client";
import { useAuthorName, useCan, useCertificates, useGate, useGatePolicy, useIssueCertificate, useRevision, useSetGatePolicy, useSetStage } from "../api/queries";
import { tokenLabel, useT, type T } from "../i18n";
import { btn, fmt, input, Panel, RoleNote } from "../ui";
import { advisoryKz, coverageTotals, decidableAfter, reasonText } from "./gate-reasons";

const BLOCK_SEVERITIES = ["critical", "high", "medium", "low"] as const;
export const TONE: Record<Gate["decision"], string> = {
  accepted: "border-ok text-ok",
  accepted_with_comments: "border-sev-medium text-sev-medium",
  rejected: "border-sev-critical text-sev-critical",
  undecided: "border-line text-muted",
};

export const STAGES = ["concept", "design", "working", "as_built"] as const;

export function stageLabel(t: T, s: string): string {
  return ({ concept: t("Concept"), design: t("Design"), working: t("Working documentation"), as_built: t("As-built") } as Record<string, string>)[s] ?? s;
}

export function decisionLabel(t: T, d: Gate["decision"]): string {
  if (d === "accepted") return t("No blocking findings");
  if (d === "accepted_with_comments") return t("Findings, none blocking");
  if (d === "rejected") return t("Blocking findings");
  return t("Not enough data to assess");
}

export function DecisionBadge({ decision, testId, size = "px-1.5 text-xs" }: {
  decision: Gate["decision"]; testId?: string; size?: string;
}) {
  const { t } = useT();
  return <span className="inline-flex flex-col items-start">
    <span className={`inline-block rounded border ${size} ${TONE[decision]}`} data-testid={testId}>
      {decisionLabel(t, decision)}
    </span>
    <small className="text-[11px] text-muted">{t("Automated check, not a decision")}</small>
  </span>;
}

/** Delivery decision (D-36). Computed by the backend from findings, waivers and the project's gate policy. */
export function GateDecision({ auditId, revisionId }: { auditId: number; revisionId: number }) {
  const { t } = useT();
  const g = useGate(auditId).data;
  const setStage = useSetStage(revisionId);
  const { approve } = useCan(useRevision(revisionId).data?.project_id);
  if (!g) return null;
  return (
    <div className="rounded border border-line bg-panel px-4 py-3" data-testid="gate">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-muted">{t("Automated information check result (not an acceptance decision)")}</span>
        <DecisionBadge decision={g.decision} testId="gate-decision" size="px-2 py-0.5 text-sm font-semibold" />
        <span className="text-xs text-muted">
          {t("Policy: MHI ≥ {minimum}, blocking from {severity}", { minimum: fmt(g.policy.min_score, 0), severity: tokenLabel(t, g.policy.block_severity) })}
        </span>
        <label className="ml-auto flex items-center gap-1 text-xs text-muted">
          {t("Stage")}
          <select className={`${input} text-fg`} value={g.stage ?? ""} disabled={!approve || setStage.isPending} onChange={(e) => setStage.mutate(e.target.value || null)}>
            <option value="">{t("Not set (project default)")}</option>
            {STAGES.map((s) => (
              <option key={s} value={s}>
                {stageLabel(t, s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {g.reasons.length > 0 && (
        <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm">
          {g.reasons.map((r) => (
            <li key={String(r.code)}>
              {r.code === "schema_report_only"
                ? t("{n} IFC schema findings are reported without blocking acceptance.", { n: r.n as number })
                : reasonText(t, r, g.policy, fmt)}
              {decidableAfter(t, r).length > 0 && (
                <div data-testid="decidable-after">
                  {t("Decidable after")}:
                  <ul className="list-[circle] pl-5">
                    {decidableAfter(t, r).map((line) => <li key={line}>{line}</li>)}
                  </ul>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!g.stage && g.schema_blocks && <p className="mt-2 text-xs text-muted">{t("Exporter schema where-rule findings block until the stage is set; at concept or design they are reported only.")}</p>}
      {advisoryKz(g.coverage) > 0 && <p className="mt-2 text-xs text-muted" data-testid="kz-advisory">{t("{n} KZ-norm findings are advisory: they do not block acceptance but still appear as findings, and the norm register is not verified by a KZ specialist.", { n: advisoryKz(g.coverage) })}</p>}
      <Coverage coverage={g.coverage} title={t("Norm coverage")} testId="norm-coverage" />
      <Certificate auditId={auditId} approve={approve} />
    </div>
  );
}

/** How much of each norm went unchecked, from the register and this audit's counts. */
function Coverage({ coverage, title, testId }: { coverage: Gate["coverage"]; title: string; testId: string }) {
  const { t } = useT();
  const c = coverageTotals(coverage);
  if (!c.norms) return <div className="mt-2 text-xs text-muted" data-testid={testId}>{t("KZ norms not checked")}</div>;
  return (
    <details className="mt-2 text-xs text-muted" data-testid={testId}>
      <summary>
        {title}: {t("{n} checks run", { n: c.checks })} · {t("References (not evaluated)")} {c.references} · {t("Needs input")} {c.needsInput} · {t("Not covered")} {c.notCovered} · {t("Not run")} {c.notRun}
        {c.draft && ` · ${t("draft, not verified by a KZ specialist")}`}
      </summary>
      <table className="mt-1 w-full">
        <thead>
          <tr className="text-left">
            <th className="pr-2">{t("Norm")}</th>
            <th>{t("Checks run")}</th>
            <th>{t("Implemented")}</th>
            <th>{t("Not run")}</th>
            <th>{t("References (not evaluated)")}</th>
            <th>{t("Needs input")}</th>
            <th>{t("Not covered")}</th>
          </tr>
        </thead>
        <tbody>
          {coverage.map((n) => (
            <tr key={n.designation}>
              <td className="pr-2">{n.designation}</td>
              <td>{n.passed + n.failed + n.insufficient}</td>
              {n.clauses === 0 ? (
                <td colSpan={5}>{t("not catalogued")} ({n.status ?? "—"})</td>
              ) : (
                <>
                  <td>{n.implemented}/{n.clauses}</td>
                  <td>{n.not_run}</td>
                  <td>{n.references}</td>
                  <td>{n.needs_input}</td>
                  <td>{n.not_covered}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1">{t("Declared by the designer, not verified against geometry")}: {t("Checks marked Axiom_KzNorm rest on flags set by the model author.")}</p>
    </details>
  );
}

/** Freezes the decision with file, ruleset and IDS hashes (D-42); later policy or waiver edits do not change it. */
function Certificate({ auditId, approve }: { auditId: number; approve: boolean }) {
  const { t } = useT();
  const last = useCertificates(auditId).data?.at(-1);
  const issue = useIssueCertificate(auditId);
  const name = useAuthorName();
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted" data-testid="certificate">
      <button className={btn} disabled={!approve || !name || issue.isPending} title={!approve ? t("Your role in this project does not allow this.") : name ? undefined : t("Enter your name in an issue first")} onClick={() => issue.mutate(name)}>
        {t("Freeze check result")}
      </button>
      {last && (
        <span>
          {t("Recorded {date} by {name}: {decision}", { date: String(last.payload.issued_at).slice(0, 10), name: String(last.payload.issued_by), decision: decisionLabel(t, last.payload.decision as Gate["decision"]) })}{" "}
          · <code title={last.sha256}>sha256 {last.sha256.slice(0, 12)}</code>
          {!last.valid && <span className="font-medium text-sev-critical"> · {t("edited after recording")}</span>}
        </span>
      )}
      <span>{t("Result record")}. {t("Not an electronic digital signature (ЭЦП): this is only a SHA-256 checksum of the check result.")}</span>
      {issue.isError && <span role="alert" className="text-sev-critical">{t("Could not save")}</span>}
      {/* frozen with the record: later register changes do not alter it; records older than the field have none */}
      {Array.isArray(last?.payload.coverage) && (
        <div className="basis-full">
          <Coverage coverage={last.payload.coverage as Gate["coverage"]} title={t("Norm coverage in the recorded result")} testId="certificate-coverage" />
        </div>
      )}
    </div>
  );
}

/** Per-project acceptance thresholds; they belong in the BEP, so they are editable and printed in the report. */
export function GatePolicyPanel({ projectId }: { projectId: number }) {
  const { t } = useT();
  const queries = useQueryClient();
  const [stage, setStage] = useState("");
  const stored = useGatePolicy(projectId, stage).data;
  const save = useSetGatePolicy(projectId, stage);
  const { approve } = useCan(projectId);
  const [draft, setDraft] = useState<GatePolicy | null>(null);
  const p = draft ?? stored;
  if (!p) return null;
  const set = (patch: Partial<GatePolicy>) => setDraft({ ...p, ...patch });
  return (
    <Panel title={t("Acceptance gate")}>
      <form
        className="flex flex-wrap items-end gap-4 px-3 py-2 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(p, { onSuccess: () => {
            setDraft(null);
            void queries.invalidateQueries({ queryKey: ["revisions"] });
          } });
        }}
      >
        <label className="flex flex-col gap-1 text-xs text-muted">
          {t("Stage")}
          <select className={`${input} text-fg`} value={stage} onChange={(e) => (setStage(e.target.value), setDraft(null))}>
            <option value="">{t("Project default")}</option>
            {STAGES.map((s) => (
              <option key={s} value={s}>
                {stageLabel(t, s)}
              </option>
            ))}
          </select>
        </label>
        <fieldset disabled={!approve} className="contents">
        <label className="flex flex-col gap-1 text-xs text-muted">
          {t("Minimum MHI")}
          <input
            type="number"
            min={0}
            max={100}
            step={1}
            required
            className={`${input} w-24 text-fg`}
            value={p.min_score}
            onChange={(e) => set({ min_score: e.target.valueAsNumber })}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted">
          {t("Reject on open findings from severity")}
          <select className={`${input} text-fg`} value={p.block_severity} onChange={(e) => set({ block_severity: e.target.value as GatePolicy["block_severity"] })}>
            {BLOCK_SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {tokenLabel(t, s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex h-8 items-center gap-2">
          <input type="checkbox" checked={p.require_ids} onChange={(e) => set({ require_ids: e.target.checked })} />
          {t("Require a client requirements file (IDS)")}
        </label>
        <button className={btn} disabled={draft == null || save.isPending}>
          {t("Save")}
        </button>
        </fieldset>
        {!approve && <RoleNote />}
        {save.isError && <span className="text-xs text-sev-critical">{t("Could not save the gate policy.")}</span>}
      </form>
    </Panel>
  );
}
