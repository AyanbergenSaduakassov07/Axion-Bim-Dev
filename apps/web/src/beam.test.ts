import assert from "node:assert/strict";
import { test } from "node:test";
import { ratioText, selfWeightBlock } from "./beam.ts";

test("a ratio above 1 never displays as 1.000", () => {
  assert.equal(ratioText(1.0004), "1.001");
  assert.equal(ratioText(0.9996), "0.999");
  assert.equal(ratioText(0.043403), "0.043");
  assert.equal(ratioText(1), "1.000");
});

test("the self-weight factor is never defaulted", () => {
  assert.equal(selfWeightBlock({ included: false, slsStated: false }), "");
  assert.equal(selfWeightBlock({ included: true, slsStated: false }), "factor");
  assert.equal(selfWeightBlock({ included: true, factor: 1.35, slsStated: true }), "sls");
  assert.equal(selfWeightBlock({ included: true, factor: 1.35, slsStated: true, sls: 1 }), "");
  assert.equal(selfWeightBlock({ included: true, factor: 0, slsStated: false }), "");
});
