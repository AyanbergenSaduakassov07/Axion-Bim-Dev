import assert from "node:assert/strict";
import { test } from "node:test";
import { isLargeModel, LARGE_MODEL_ELEMENTS, LONG_TASK_MS, revealInChunks, storeyGroups, toChunks } from "./progressive.ts";

const tree = {
  category: "IFCPROJECT",
  children: [{ localId: 1, children: [{ category: "IFCBUILDINGSTOREY", children: [
    { localId: 10, children: [{ category: "IFCWALL", children: [{ localId: 11 }, { localId: 12 }, { localId: 13 }] }] },
    { localId: 20, children: [{ category: "IFCSLAB", children: [{ localId: 21 }] }] },
  ] }] }],
};

test("threshold is exclusive", () => {
  assert.equal(isLargeModel(LARGE_MODEL_ELEMENTS), false);
  assert.equal(isLargeModel(LARGE_MODEL_ELEMENTS + 1), true);
});

test("storeys come first in tree order, then elements outside any storey; non-geometry is dropped", () => {
  const geometry = new Set([11, 12, 21, 99]);
  assert.deepEqual(storeyGroups(tree, geometry), [[11, 12], [21], [99]]);
});

test("a model without storeys is one group of everything", () => {
  assert.deepEqual(storeyGroups({ category: "IFCPROJECT" }, new Set([5, 6])), [[5, 6]]);
});

test("chunks never exceed the cap and keep order", () => {
  assert.deepEqual(toChunks([[1, 2, 3], [4]], 2), [[1, 2], [3], [4]]);
});

test("reveal yields between chunks, reports progress, stops when cancelled, and stays under the long-task budget", async () => {
  const chunks = [[1, 2], [3, 4], [5]];
  const shownIds: number[] = [];
  const progress: number[] = [];
  let yields = 0;
  const total = await revealInChunks(chunks, async (ids) => void shownIds.push(...ids), async () => void yields++, (n) => progress.push(n));
  assert.equal(total, 5);
  assert.deepEqual(shownIds, [1, 2, 3, 4, 5]);
  assert.deepEqual(progress, [2, 4, 5]);
  assert.equal(yields, 3);
  const slowest = Math.max(...performance.getEntriesByType("measure").filter((m) => m.name.startsWith("reveal-")).map((m) => m.duration));
  assert.ok(slowest < LONG_TASK_MS);
  let calls = 0;
  assert.equal(await revealInChunks(chunks, async () => void calls++, async () => {}, () => {}, () => calls >= 1), 2);
});
