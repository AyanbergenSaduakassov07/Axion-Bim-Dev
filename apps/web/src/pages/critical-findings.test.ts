import assert from "node:assert/strict";
import { test } from "node:test";
import { countCriticalFindings } from "./critical-findings.ts";

test("counts only MHI findings outside the report-only gate keys", () => {
  assert.equal(countCriticalFindings(["critical", "schema"], ["schema", "other"]), 1);
});

test("counts zero critical findings when all MHI findings are report-only", () => {
  assert.equal(countCriticalFindings(["schema"], ["schema"]), 0);
});

test("counts all MHI findings while the gate is loading", () => {
  assert.equal(countCriticalFindings(["critical", "schema"]), 2);
});
