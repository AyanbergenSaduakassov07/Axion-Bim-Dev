import assert from "node:assert/strict";
import { test } from "node:test";
import { NEXT_STATUS, parseCalcParam, parseGlobalIds, resultValue } from "./calcForm.ts";

test("splits a pasted GlobalId list and drops duplicates", () => {
  assert.deepEqual(parseGlobalIds(" 2O2Fr$t4X7Zf8NOew3FLOH,\n0K$abc;0K$abc  3x "), ["2O2Fr$t4X7Zf8NOew3FLOH", "0K$abc", "3x"]);
  assert.deepEqual(parseGlobalIds("  "), []);
});

test("keeps numbers numeric and everything else as text", () => {
  assert.equal(resultValue("12.5"), 12.5);
  assert.equal(resultValue("0,82"), 0.82);
  assert.equal(resultValue(" OK "), "OK");
  assert.equal(resultValue(""), "");
});

test("status moves only forward", () => {
  assert.equal(NEXT_STATUS.draft, "checked");
  assert.equal(NEXT_STATUS.checked, "approved");
  assert.equal(NEXT_STATUS.approved, null);
});

test("the calc deep-link param is a positive integer or nothing", () => {
  assert.equal(parseCalcParam("12"), 12);
  for (const bad of [null, "", "0", "-3", "1.5", "12abc", "x"]) assert.equal(parseCalcParam(bad), null);
});
