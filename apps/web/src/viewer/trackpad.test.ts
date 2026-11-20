import assert from "node:assert/strict";
import { test } from "node:test";
import { wheelIntent } from "./trackpad.ts";

const base = { ctrlKey: false, deltaX: 0, deltaY: 0, deltaMode: 0 };

test("trackpad pinch walks, even with a mouse-like delta", () => {
  assert.equal(wheelIntent({ ...base, ctrlKey: true, deltaY: -3.5 }), "pinch");
});

test("two-finger trackpad scroll pans", () => {
  assert.equal(wheelIntent({ ...base, deltaY: 12, wheelDeltaY: -36 }), "pan");
  assert.equal(wheelIntent({ ...base, deltaX: -4, deltaY: 1 }), "pan");
});

test("a mouse wheel notch dollies", () => {
  assert.equal(wheelIntent({ ...base, deltaY: 100, wheelDeltaY: -120 }), "dolly");
  assert.equal(wheelIntent({ ...base, deltaY: 3, deltaMode: 1 }), "dolly");
  assert.equal(wheelIntent({ ...base, deltaY: 100 }), "dolly");
});
