import assert from "node:assert/strict";
import { test } from "node:test";
import { coverageRows } from "./coverage.ts";

const rules = [{ id: "A", name: "Alpha" }, { id: "B", name: "Beta" }, { id: "C", name: "Gamma" }, { id: "D", name: "Delta" }, { id: "E", name: "Eps" }];
const counts = { A: { pass: 3, fail: 1 }, B: { insufficient_data: 2 }, C: { not_applicable: 1 }, D: { pass: 1, not_evaluated: 4 } };
const groups = [
  { rule_id: "B", status: "insufficient_data", message: "Pset missing" },
  { rule_id: "A", status: "fail", message: "bad" },
];

test("a rule without a verdict is never listed as checked", () => {
  const c = coverageRows(rules, counts, groups);
  assert.deepEqual(c.checked.map((r) => [r.id, r.n]), [["A", 4], ["D", 1]]);
  assert.deepEqual(c.unchecked.map((r) => [r.id, r.status, r.n]), [["B", "insufficient_data", 2], ["D", "not_evaluated", 4], ["E", "no_result", 0]]);
  assert.deepEqual(c.notApplicable.map((r) => r.id), ["C"]);
  assert.equal(c.unchecked[0].reason, "Pset missing");
  assert.equal(c.unchecked[1].reason, undefined);
});
