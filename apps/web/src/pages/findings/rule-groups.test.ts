import assert from "node:assert/strict";
import { test } from "node:test";
import { splitRuleGroups, toggleRule, type FindingRule } from "./rule-groups.ts";

const severityOrder = ["critical", "high", "medium", "low", "info"];

function rule(rule_id: string, fields: Partial<FindingRule> = {}): FindingRule {
  return {
    rule_id, severity: "medium", blocking: false, n: 1, element_count: 1,
    title: rule_id, export_settings: false, ...fields,
  };
}

test("orders design rules by delivery blocking, severity, count, and rule id", () => {
  const groups = [
    rule("D-09", { n: 5, element_count: 5 }),
    rule("D-01", { n: 5, element_count: 5 }),
    rule("D-02", { n: 12, element_count: 12 }),
    rule("D-03", { severity: "critical" }),
    rule("D-04", { severity: "low", blocking: true }),
  ];
  const { design } = splitRuleGroups(groups, severityOrder);
  assert.deepEqual(design.map((r) => r.rule_id), ["D-04", "D-03", "D-02", "D-01", "D-09"]);
  assert.equal(groups[0].rule_id, "D-09");
});

test("keeps exporter rules together and totals findings independently of distinct elements", () => {
  const { design, exporter, exportCount } = splitRuleGroups([
    rule("bSI-01", { export_settings: true, n: 38000, element_count: 30000 }),
    rule("D-01"),
    rule("IFC-SCHEMA", { export_settings: true, blocking: true, severity: "critical", n: 4, element_count: 1 }),
  ], severityOrder);
  assert.deepEqual(design.map((r) => r.rule_id), ["D-01"]);
  assert.deepEqual(exporter.map((r) => r.rule_id), ["IFC-SCHEMA", "bSI-01"]);
  assert.equal(exportCount, 38004);
});

test("opening a rule beyond the page budget closes the oldest rule", () => {
  const opened = toggleRule(["A", "B", "C", "D"], "E", 4);
  assert.deepEqual(opened, ["B", "C", "D", "E"]);
  assert.deepEqual(toggleRule(opened, "C", 4), ["B", "D", "E"]);
});
