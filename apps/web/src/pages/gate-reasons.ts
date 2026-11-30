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
