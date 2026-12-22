import assert from "node:assert/strict";
import { test } from "node:test";
import { advisoryKz, clashReasonText, coverageTotals, decidableAfter, reasonText } from "./gate-reasons.ts";
import { ru } from "../i18n-ru.ts";
import { kk } from "../i18n-kk.ts";

const t = (text: string, vars?: Record<string, string | number>) => text.replace(/\{(\w+)\}/g, (m, k) => String(vars?.[k] ?? m));
const policy = { min_score: 80, block_severity: "high", require_ids: true } as const;
const fmt = (n: number, digits = 1) => n.toFixed(digits);

test("incomplete gate explains the exact unresolved rules", () => {
  assert.equal(reasonText(t, { code: "required_checks_incomplete", n: 2, rule_ids: ["IFC-SCHEMA", "QTO-003"] }, policy, fmt),
    "2 required checks are unresolved: IFC-SCHEMA, QTO-003.");
});

test("legacy gate asks for a rerun and existing reasons still render", () => {
  assert.equal(reasonText(t, { code: "rerun_required" }, policy, fmt), "Legacy audit — rerun required");
  assert.equal(reasonText(t, { code: "score_below_minimum", score: 70, minimum: 80 }, policy, fmt), "MHI 70.0 is below the project minimum of 80.");
});

for (const [lang, dict] of [["ru", ru], ["kk", kk]] as const) {
  test(`${lang} translates incomplete and legacy gate reasons`, () => {
    const translate = (text: string, vars?: Record<string, string | number>) => {
      assert.ok(dict[text], `missing ${lang}: ${text}`);
      return t(dict[text], vars);
    };
    assert.match(reasonText(translate, { code: "required_checks_incomplete", n: 2, rule_ids: ["R1", "R2"] }, policy, fmt), /R1, R2/);
    assert.notEqual(reasonText(translate, { code: "rerun_required" }, policy, fmt), "Legacy audit — rerun required");
  });
}

test("decidable-after lines name the outcome and the amount", () => {
  const r = { code: "required_checks_incomplete", n: 3, rule_ids: ["IFC-SCHEMA", "QTO-002", "SPA-002"], missing: [
    { rule_id: "IFC-SCHEMA", outcome: "insufficient_data", elements: 0, truncated_at: 500 },
    { rule_id: "QTO-002", outcome: "insufficient_data", elements: 111 },
    { rule_id: "SPA-002", outcome: "not_evaluated", elements: 0 },
  ] };
  assert.deepEqual(decidableAfter(t, r), [
    "IFC-SCHEMA: evidence truncated at 500 violations",
    "QTO-002: required input missing on 111 elements",
    "SPA-002: the check was not evaluated",
  ]);
  assert.deepEqual(decidableAfter(t, { code: "rerun_required" }), []);
});

test("clash reasons: coded ones get text, plain sentences pass through", () => {
  assert.match(clashReasonText(t, "no_element_pairs"), /nothing to compare/);
  assert.match(clashReasonText(t, "site_far_apart: 6126"), /6126 km apart/);
  assert.match(clashReasonText(t, "unsupported_classes: IfcAlignment, IfcRoad"), /IfcAlignment, IfcRoad/);
  assert.equal(clashReasonText(t, "the models' georeferencing differs"), "the models' georeferencing differs");
});

for (const [lang, dict] of [["ru", ru], ["kk", kk]] as const) {
  test(`${lang} translates decidable-after and clash reason strings`, () => {
    const translate = (text: string, vars?: Record<string, string | number>) => {
      assert.ok(dict[text], `missing ${lang}: ${text}`);
      return t(dict[text], vars);
    };
    decidableAfter(translate, { code: "x", missing: [
      { rule_id: "A", outcome: "insufficient_data", truncated_at: 5 }, { rule_id: "B", outcome: "insufficient_data" },
      { rule_id: "C", outcome: "error" }, { rule_id: "D", outcome: "not_run" } ] });
    clashReasonText(translate, "no_element_pairs");
    clashReasonText(translate, "unsupported_classes: IfcRoad");
    translate("Decidable after");
  });
}

test("coverage totals are summed from the per-norm counts", () => {
  const row = { designation: "N", passed: 4, failed: 1, insufficient: 2, clauses: 9, implemented: 2, not_run: 1, references: 3, needs_input: 1, not_covered: 2, draft: true };
  assert.deepEqual(coverageTotals([row, { ...row, passed: 0, failed: 0, insufficient: 0, references: 0 }]),
    { norms: 2, checks: 7, references: 3, notRun: 2, needsInput: 2, notCovered: 4, draft: true });
  assert.equal(coverageTotals([]).norms, 0);
});

test("coverage card wording is translated", () => {
  for (const key of ["Norm coverage", "Not covered", "Norm", "Checks run", "Not run", "Implemented", "not catalogued", "KZ norms not checked", "draft, not verified by a KZ specialist"]) {
    assert.ok(ru[key], `ru: ${key}`);
    assert.ok(kk[key], `kk: ${key}`);
  }
});

test("the KZ advisory count ignores entries of other norm packs", () => {
  const row = { designation: "СП РК 3.02-109-2012", failed: 3 };
  const other = { designation: "Eurocode 2", failed: 5 };
  assert.equal(advisoryKz([row, other, { ...row, designation: "СН РК 2.02-01-2023", failed: 1 }] as never), 4);
  assert.equal(advisoryKz([]), 0);
});
