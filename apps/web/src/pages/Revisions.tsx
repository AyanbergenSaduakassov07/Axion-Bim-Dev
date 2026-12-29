import { CancelJob } from "./CancelJob";
import { useQueries } from "@tanstack/react-query";
import { GitCompareArrows, LoaderCircle } from "lucide-react";
import { useParams, useSearchParams } from "react-router";
import { api, type Audit, type Revision } from "../api/client";
import { useCan, useComparisons, useModel, useRequestComparison, useRevision, useRevisions } from "../api/queries";
import { btnPrimary, Empty, fmt, fmtDate, input, PageHeader, Panel, Q, RevisionNav, RoleNote } from "../ui";
import { useT } from "../i18n";
import { ComparisonView } from "./ComparisonView";

/** Revision Intelligence: pick two revisions of a model and read what changed between them. */
export function Revisions() {
  const modelId = Number(useParams().modelId);
  const revisions = useRevisions(modelId);
  const { t } = useT();
  const latest = revisions.data?.at(-1)?.id;
  return (
    <div className="mx-auto max-w-7xl space-y-4">
      {latest != null ? <RevisionNav revisionId={latest} title={t("Revision Intelligence")} />
        : <PageHeader title={t("Revision Intelligence")} items={[{ label: t("Projects"), to: "/" }]} />}
      <Q q={revisions} empty={(d) => d.length < 2 && t("Upload at least two revisions of this model to compare them.")}>
        {(revs: Revision[]) => <Picker revs={revs} />}
      </Q>
    </div>
  );
}

function Picker({ revs }: { revs: Revision[] }) {
  const [params, setParams] = useSearchParams();
  const head = Number(params.get("head")) || revs.at(-1)!.id;
  const base = Number(params.get("base")) || revs.at(-2)!.id;
  const seq = (id: number) => revs.find((r) => r.id === id)?.seq ?? 0;
  const { t } = useT();
  const pick = (key: "base" | "head", id: string) => setParams({ base: String(base), head: String(head), [key]: id });
  const select = (key: "base" | "head", value: number, label: string) => (
    <label className="flex items-center gap-2 text-sm">
      {label}
      <select className={input} value={value} onChange={(e) => pick(key, e.target.value)}>
        {revs.map((r) => (
          <option key={r.id} value={r.id}>
            r{r.seq} · {fmtDate(r.created_at)}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <Panel title={t("Revisions")}>
        <div className="flex flex-wrap items-center gap-6">
          <Sparkline revs={revs} marks={[base, head]} />
          {select("base", base, t("Base (older)"))}
          {select("head", head, t("Head (newer)"))}
        </div>
      </Panel>
      {seq(base) >= seq(head) ? (
        <Empty>{t("Pick a base revision older than the head revision.")}</Empty>
      ) : (
        <Comparing base={base} head={head} seqs={[seq(base), seq(head)]} />
      )}
    </>
  );
}

const SPARK_W = 44; // px per revision
const SPARK_H = 40;

function Sparkline({ revs, marks }: { revs: Revision[]; marks: number[] }) {
  const audits = useQueries({
    queries: revs.map((r) => ({ queryKey: ["audits", r.id], queryFn: () => api<Audit[]>(`/revisions/${r.id}/audits`) })),
  });
  const scores = audits.map((a) => a.data?.[0]?.score ?? null);
  const y = (s: number) => SPARK_H - 4 - (s / 100) * (SPARK_H - 8);
  const pts = scores.map((s, i) => (s == null ? null : `${i * SPARK_W + 8},${y(s)}`)).filter(Boolean);
  const label = revs.map((r, i) => `r${r.seq} ${fmt(scores[i])}`).join(", ");
  const { t } = useT();
  return (
    <figure className="flex items-end gap-2">
      <svg width={(revs.length - 1) * SPARK_W + 16} height={SPARK_H + 14} role="img" aria-label={t("Health index by revision: {label}", { label })}>
        <polyline points={pts.join(" ")} fill="none" className="stroke-accent" strokeWidth={1.5} />
        {revs.map((r, i) => (
          <g key={r.id}>
            {scores[i] != null && (
              <circle cx={i * SPARK_W + 8} cy={y(scores[i]!)} r={marks.includes(r.id) ? 4 : 2.5} className={marks.includes(r.id) ? "fill-accent" : "fill-muted"} />
            )}
            <text x={i * SPARK_W + 8} y={SPARK_H + 12} textAnchor="middle" className="fill-muted text-[10px]">
              r{r.seq}
            </text>
          </g>
        ))}
      </svg>
      <figcaption className="text-xs text-muted">MHI</figcaption>
    </figure>
  );
}

function Comparing({ base, head, seqs }: { base: number; head: number; seqs: [number, number] }) {
  const modelId = Number(useParams().modelId);
  const projectId = useModel(modelId).data?.project_id;
  const { write: canWrite } = useCan(projectId);
  const comparisons = useComparisons(head);
  const headRev = useRevision(head);
  const found = comparisons.data?.filter((c) => c.base_revision_id === base && c.head_revision_id === head).at(-1);
  const { t } = useT();
  if (comparisons.isPending || headRev.isPending) return <Empty>{t("Loading comparison…")}</Empty>;
  if (!found) return <RequestComparison key={`${base}:${head}`} base={base} head={head} seqs={seqs} canWrite={canWrite} />;
  return <ComparisonView c={found} head={headRev.data!} seqs={seqs} canWrite={canWrite} />;
}

function RequestComparison({ base, head, seqs, canWrite }: { base: number; head: number; seqs: [number, number]; canWrite: boolean }) {
  const { start, busy, error, job } = useRequestComparison(base, head);
  const { t } = useT();
  return (
    <Panel>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span>{t("r{a} and r{b} have not been compared yet.", { a: seqs[0], b: seqs[1] })}</span>
        <button className={btnPrimary} disabled={!canWrite || busy} onClick={start}>
          {busy ? <LoaderCircle size={14} className="animate-spin" aria-hidden /> : <GitCompareArrows size={14} aria-hidden />}
          {t("Compare")} r{seqs[0]} → r{seqs[1]}
        </button>
        {!canWrite && <RoleNote />}
        <CancelJob job={job} />
        {error != null && (
          <span role="alert" className="text-sev-critical">
            {t("Comparison failed: {msg}", { msg: error || t("unknown error") })}
          </span>
        )}
      </div>
    </Panel>
  );
}
