import type { AuditSummary } from "../api/client";
import { useFindingGroups } from "../api/queries";
import { tokenLabel, useT, type T } from "../i18n";
import { ErrorState } from "../ui";
import { coverageRows, type CoverageRow } from "./coverage";

const statusLabel = (t: T, status: string) => (status === "no_result" ? t("no result recorded") : tokenLabel(t, status));

/** Per rule: what this audit checked, what it did not and why. */
export function CoverageView({ auditId, summary }: { auditId: number; summary: AuditSummary }) {
  const { t } = useT();
  const groups = useFindingGroups(auditId);
  if (groups.isError) return <ErrorState error={groups.error} retry={() => groups.refetch()} />;
  if (!groups.data) return null;
  const c = coverageRows(summary.rules, summary.counts, groups.data);
  const list = (title: string, rows: CoverageRow[], testId: string) => rows.length > 0 && (
    <section className="mt-2" data-testid={testId}>
      <h3 className="font-semibold">{title} ({rows.length})</h3>
      <ul className="max-h-48 overflow-auto">
        {rows.map((r) => (
          <li key={`${r.id}:${r.status}`} className="border-t border-line/40 py-0.5">
            <code className="mr-2">{r.id}</code>{t(r.name)}
            {r.status !== "checked" && <span className="text-muted"> · {statusLabel(t, r.status)}{r.n > 0 && `: ${r.n}`}</span>}
            {r.status !== "checked" && r.reason && <span className="block text-muted">{r.reason}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
  return (
    <details className="rounded border border-line bg-panel px-3 py-2 text-xs" data-testid="coverage-view">
      <summary className="cursor-pointer text-sm">
        {t("What was checked")}: {t("checked {a}, not checked {b}, not applicable {c}", {
          a: c.checked.length, b: new Set(c.unchecked.map((r) => r.id)).size, c: c.notApplicable.length,
        })}
      </summary>
      {list(t("Not checked"), c.unchecked, "coverage-unchecked")}
      {list(t("Checked"), c.checked, "coverage-checked")}
      {list(t("Not applicable"), c.notApplicable, "coverage-not-applicable")}
    </details>
  );
}
