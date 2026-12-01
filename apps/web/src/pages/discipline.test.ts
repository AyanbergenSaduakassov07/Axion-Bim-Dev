import assert from "node:assert/strict";
import { test } from "node:test";
import { discipline, disciplineMismatch } from "./discipline.ts";

test("reads the discipline from common model names", () => {
  assert.equal(discipline("Architecture"), "architectural");
  assert.equal(discipline("XX_AR_B02"), "architectural");
  assert.equal(discipline("Structure"), "structural");
  assert.equal(discipline("Steel frame"), "structural");
  assert.equal(discipline("MEP"), "MEP");
  assert.equal(discipline("Plumbing"), "MEP");
  assert.equal(discipline("Hospital R8"), null);
});

test("flags a structural IDS on an architectural model", () => {
  assert.deepEqual(disciplineMismatch("Architecture", "Structural basic"), ["architectural", "structural"]);
});

test("stays quiet when the disciplines match or one is unknown", () => {
  assert.equal(disciplineMismatch("Structure", "Structural basic"), null);
  assert.equal(disciplineMismatch("Model A", "Structural basic"), null);
  assert.equal(disciplineMismatch("Architecture", "Client EIR"), null);
});
