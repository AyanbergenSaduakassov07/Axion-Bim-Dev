import assert from "node:assert/strict";
import { test } from "node:test";
import { buildPairSettings } from "./clash/pairSettings.ts";

test("omits unchecked pairs, empty overrides, and whitespace-only responsibility", () => {
  assert.equal(buildPairSettings([[1, 2], [1, 3]], {
    "1-2": { toleranceMm: "", responsible: "  " },
    "1-3": { clearanceMm: "50" },
    "2-3": { toleranceMm: "10", responsible: "MEP", insulation: false },
  }, "hard", 0.01), undefined);
});

test("sends one hard override per unordered pair, including zero tolerance", () => {
  assert.deepEqual(buildPairSettings([[2, 1], [1, 2], [1, 3]], {
    "1-2": { toleranceMm: "0", clearanceMm: "50", responsible: " MEP " },
    "1-3": { toleranceMm: "12.5", insulation: true },
  }, "hard", 0.01), [
    { a_model_id: 1, b_model_id: 2, tolerance_m: 0, responsible: "MEP" },
    { a_model_id: 1, b_model_id: 3, tolerance_m: 0.0125 },
  ]);
});

test("sends an insulation opt-out by itself only in hard mode", () => {
  const overrides = { "1-2": { insulation: false } };
  assert.deepEqual(buildPairSettings([[2, 1], [1, 2]], overrides, "hard", 0.015), [
    { a_model_id: 1, b_model_id: 2, tolerance_m: 0.015, insulation: false },
  ]);
  assert.equal(buildPairSettings([[1, 2]], overrides, "clearance", 0.01), undefined);
});

test("converts clearance overrides and preserves run tolerance for responsibility-only pairs", () => {
  const overrides = {
    "1-2": { clearanceMm: "50.5", toleranceMm: "25", insulation: false },
    "1-3": { responsible: "Structure" },
  };
  assert.deepEqual(buildPairSettings([[1, 2], [1, 3]], overrides, "clearance", 0.01), [
    { a_model_id: 1, b_model_id: 2, tolerance_m: 0.01, clearance_m: 0.0505 },
    { a_model_id: 1, b_model_id: 3, tolerance_m: 0.01, responsible: "Structure" },
  ]);
  assert.deepEqual(buildPairSettings([[1, 3]], overrides, "hard", 0.025), [
    { a_model_id: 1, b_model_id: 3, tolerance_m: 0.025, responsible: "Structure" },
  ]);
});
