export type CoverageRow = { id: string; name: string; status: string; n: number; reason?: string };

const VERDICTS = ["pass", "fail", "warning"];
const NO_VERDICT = ["insufficient_data", "not_evaluated", "error"];

/** What this audit checked, what it did not and why. A rule with no recorded result counts as unchecked. */
export function coverageRows(
  rules: readonly Record<string, unknown>[],
  counts: Record<string, Partial<Record<string, number>>>,
  groups: readonly { rule_id: string; status: string; message: string }[],
) {
  const checked: CoverageRow[] = [];
  const unchecked: CoverageRow[] = [];
  const notApplicable: CoverageRow[] = [];
  for (const rule of rules) {
    const id = String(rule.id);
    const by = counts[id] ?? {};
    const row = (status: string, n: number): CoverageRow =>
      ({ id, name: String(rule.name ?? id), status, n, reason: groups.find((g) => g.rule_id === id && g.status === status)?.message });
    const verdicts = VERDICTS.reduce((n, s) => n + (by[s] ?? 0), 0);
    if (verdicts) checked.push(row("checked", verdicts));
    const open = NO_VERDICT.filter((s) => by[s]);
    unchecked.push(...open.map((s) => row(s, by[s]!)));
    if (by.not_applicable && !verdicts && !open.length) notApplicable.push(row("not_applicable", by.not_applicable));
    else if (!verdicts && !open.length) unchecked.push(row("no_result", 0));
  }
  return { checked, unchecked, notApplicable };
}
