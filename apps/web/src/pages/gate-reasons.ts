import type { Gate, GatePolicy } from "../api/client";
import type { T } from "../i18n";

export function reasonText(t: T, r: Gate["reasons"][number], policy: GatePolicy, fmt: (n: number, digits?: number) => string): string {
  const n = r.n as number;
  switch (r.code) {
    case "blocking_findings":
      return t("{n} open findings at severity {severity} or above block acceptance.", { n, severity: t(policy.block_severity) });
    case "score_below_minimum":
      return t("MHI {score} is below the project minimum of {minimum}.", { score: fmt(r.score as number), minimum: fmt(r.minimum as number, 0) });
    case "ids_not_evaluated":
      return t("No client requirement (IDS) was checked against this model, so the delivery cannot be accepted.");
    case "score_not_evaluated":
      return t("The MHI was not computed, so the delivery cannot be accepted.");
    case "coverage_below_minimum":
      return t("Only {coverage}% of checks reached a verdict (minimum {minimum}%), so the delivery cannot be accepted.", { coverage: fmt(r.coverage as number, 0), minimum: fmt(r.minimum as number, 0) });
    case "open_findings":
      return t("{n} findings remain open.", { n });
    case "waived":
      return t("{n} findings were accepted as they are by the reviewer.", { n });
    case "required_checks_incomplete":
      return t("{n} required checks are unresolved: {rules}.", { n, rules: (r.rule_ids as string[]).join(", ") });
    case "schema_report_only":
      return t("{n} IFC schema where-rule findings from the exporter are reported but do not block at this stage.", { n });
    case "stage_unset":
      return t("Delivery stage is unset.");
    case "rerun_required":
      return t("Legacy audit — rerun required");
    default:
      return String(r.code);
  }
}

type Missing = { rule_id: string; outcome: string; elements?: number; truncated_at?: number };

/** "Decidable after" lines: what each unresolved required rule still lacks. */
export function decidableAfter(t: T, r: Gate["reasons"][number]): string[] {
  return ((r.missing as Missing[] | undefined) ?? []).map((m) => {
    const rule = m.rule_id;
    if (m.truncated_at != null) return t("{rule}: evidence truncated at {n} violations", { rule, n: m.truncated_at });
    if (m.outcome === "insufficient_data") return t("{rule}: required input missing on {n} elements", { rule, n: m.elements ?? 0 });
    if (m.outcome === "error") return t("{rule}: the check failed to run", { rule });
    return t("{rule}: the check was not evaluated", { rule });
  });
}

/** Clash `not_evaluated` reason codes carry their own text; any other reason is already a sentence. */
export function clashReasonText(t: T, reason: string): string {
  const [code, classes] = reason.split(": ");
  if (code === "no_element_pairs") return t("No IfcElement with geometry in the selected models, so there is nothing to compare.");
  if (code === "site_far_apart") return t("IfcSite locations of these models are {km} km apart and no map conversion aligns them. Clashes assume the models share a local origin; check placement before trusting them.", { km: classes });
  if (code === "unsupported_classes") return t("Only classes the clash check does not compare were found: {classes}.", { classes });
  return reason;
}

/** Totals over the per-norm coverage the gate endpoint returns; the backend derives every count from the register. */
/** Findings of KZ norms only (СН РК / СП РК designations); another pack's entries are never advisory. */
export const advisoryKz = (coverage: Gate["coverage"]) =>
  (coverage ?? []).filter((c) => /(^|\s)РК(\s|$)/.test(c.designation)).reduce((n, c) => n + c.failed, 0);

export function coverageTotals(coverage: Gate["coverage"]) {
  const sum = (key: "passed" | "failed" | "insufficient" | "references" | "not_run" | "needs_input" | "not_covered") =>
    (coverage ?? []).reduce((n, c) => n + c[key], 0);
  return {
    norms: (coverage ?? []).length,
    checks: sum("passed") + sum("failed") + sum("insufficient"),
    references: sum("references"),
    notRun: sum("not_run"),
    needsInput: sum("needs_input"),
    notCovered: sum("not_covered"),
    draft: (coverage ?? []).some((c) => c.draft),
  };
}
