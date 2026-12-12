import assert from "node:assert/strict";
import { test } from "node:test";
import { RENDER_TAIL_MS, renderOnDemand } from "./demand.ts";

function fakeClock() {
  let t = 0;
  let queued: (() => void) | null = null;
  return {
    clock: { now: () => t, frame: (cb: () => void) => ((queued = cb), 1), cancel: () => (queued = null) },
    // advance one 16 ms frame; returns whether a frame was scheduled
    step() {
      t += 16;
      const cb = queued;
      queued = null;
      cb?.();
      return cb != null;
    },
  };
}

test("an idle viewer requests no frames", () => {
  const target = { needsUpdate: false };
  const { clock, step } = fakeClock();
  renderOnDemand(target, clock);
  assert.equal(step(), false);
  assert.equal(target.needsUpdate, false);
});

test("a change draws frames for the tail, then stops", () => {
  const target = { needsUpdate: false };
  const { clock, step } = fakeClock();
  renderOnDemand(target, clock).wake();
  assert.equal(target.needsUpdate, true);
  let frames = 0;
  while (step()) {
    frames++;
    target.needsUpdate = false; // the renderer consumes the flag
  }
  assert.ok(frames >= RENDER_TAIL_MS / 16 - 1 && frames <= RENDER_TAIL_MS / 16 + 1, `frames=${frames}`);
  assert.equal(step(), false);
});

test("stop cancels a pending tail", () => {
  const target = { needsUpdate: false };
  const { clock, step } = fakeClock();
  const demand = renderOnDemand(target, clock);
  demand.wake();
  demand.stop();
  assert.equal(step(), false);
});
