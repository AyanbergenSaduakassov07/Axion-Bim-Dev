import type { components } from "../../api/schema";

export type FindingRule = components["schemas"]["FindingRuleGroupOut"];

export function splitRuleGroups(groups: readonly FindingRule[], severityOrder: readonly string[]) {
  const rank = new Map(severityOrder.map((severity, index) => [severity, index]));
  const order = (severity: string) => rank.get(severity) ?? rank.size;
  const sorted = [...groups].sort((a, b) =>
    Number(b.blocking) - Number(a.blocking)
    || order(a.severity) - order(b.severity)
    || b.element_count - a.element_count
    || a.rule_id.localeCompare(b.rule_id),
  );
  const design = sorted.filter((rule) => !rule.export_settings);
  const exporter = sorted.filter((rule) => rule.export_settings);
  const exportCount = exporter.reduce((sum, rule) => sum + rule.n, 0);
  return { design, exporter, exportCount };
}

export function toggleRule(open: readonly string[], ruleId: string, maxOpen: number): string[] {
  return open.includes(ruleId) ? open.filter((id) => id !== ruleId) : [...open, ruleId].slice(-maxOpen);
}
