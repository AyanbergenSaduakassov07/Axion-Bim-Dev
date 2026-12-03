import assert from "node:assert/strict";
import { test } from "node:test";
import { wheelClassifier, wheelIntent } from "./trackpad.ts";

const base = { ctrlKey: false, deltaX: 0, deltaY: 0, deltaMode: 0 };

test("trackpad pinch walks, even with a mouse-like delta", () => {
  assert.equal(wheelIntent({ ...base, ctrlKey: true, deltaY: -3.5 }), "pinch");
});

test("two-finger trackpad scroll pans", () => {
  assert.equal(wheelIntent({ ...base, deltaY: 12, wheelDeltaY: -36 }), "pan"); // Chrome/Safari on a Mac
  assert.equal(wheelIntent({ ...base, deltaX: -4, deltaY: 1 }), "pan");
  assert.equal(wheelIntent({ ...base, deltaY: 4.5, wheelDeltaY: -13 }), "pan"); // browser zoom ≠ 100 %
  assert.equal(wheelIntent({ ...base, deltaY: 7, wheelDeltaY: -8 }), "pan"); // Windows precision touchpad
  assert.equal(wheelIntent({ ...base, deltaY: 6 }), "pan"); // Firefox: no wheelDeltaY
});

test("a mouse wheel notch dollies", () => {
  assert.equal(wheelIntent({ ...base, deltaY: 100, wheelDeltaY: -120 }), "dolly");
  assert.equal(wheelIntent({ ...base, deltaY: 200, wheelDeltaY: -240 }), "dolly"); // fast spin, two notches
  assert.equal(wheelIntent({ ...base, deltaY: 3, deltaMode: 1 }), "dolly"); // Firefox line mode
  assert.equal(wheelIntent({ ...base, deltaY: 100 }), "dolly");
});

test("one gesture keeps one device: a vertical trackpad stream never flips to dolly", () => {
  const classify = wheelClassifier(200);
  // Starts sideways, then a large whole-pixel event that alone would look like a mouse notch.
  assert.equal(classify({ ...base, deltaX: 2, deltaY: 3 }, 0), "pan");
  assert.equal(classify({ ...base, deltaY: 40, wheelDeltaY: -120 }, 16), "pan");
  assert.equal(classify({ ...base, deltaY: 50 }, 32), "pan");
});

test("a mouse stream stays a dolly, and a pause starts a new gesture", () => {
  const classify = wheelClassifier(200);
  assert.equal(classify({ ...base, deltaY: 100, wheelDeltaY: -120 }, 0), "dolly");
  assert.equal(classify({ ...base, deltaY: 100, wheelDeltaY: -120 }, 50), "dolly");
  assert.equal(classify({ ...base, deltaY: 6, wheelDeltaY: -18 }, 1000), "pan"); // trackpad after a pause
  assert.equal(classify({ ...base, deltaY: 100, wheelDeltaY: -120 }, 2000), "dolly"); // mouse again
});

test("pinch is honoured inside any gesture", () => {
  const classify = wheelClassifier(200);
  assert.equal(classify({ ...base, deltaY: 6, wheelDeltaY: -18 }, 0), "pan");
  assert.equal(classify({ ...base, ctrlKey: true, deltaY: -2 }, 10), "pinch");
});
