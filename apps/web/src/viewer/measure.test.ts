import assert from "node:assert/strict";
import test from "node:test";
import { measure } from "./measure.ts";

test("distance splits into horizontal (scene X/Z) and vertical (scene Y) parts", () => {
  const m = measure([1, 2, 3], [4, 6, 7]);
  assert.equal(m.horizontal, 5); // dx 3, dz 4
  assert.equal(m.vertical, 4);
  assert.ok(Math.abs(m.distance - Math.sqrt(41)) < 1e-12);
});

test("measurement is symmetric and zero for the same point", () => {
  assert.deepEqual(measure([0, 5, 0], [0, 2, 0]), measure([0, 2, 0], [0, 5, 0]));
  assert.deepEqual(measure([1, 1, 1], [1, 1, 1]), { distance: 0, horizontal: 0, vertical: 0 });
});
