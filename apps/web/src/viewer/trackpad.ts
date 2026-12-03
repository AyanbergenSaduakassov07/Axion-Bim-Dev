// Trackpad gestures and mouse wheels both arrive as wheel events; this decides what each one should do to the camera.
export type WheelIntent = "pinch" | "pan" | "dolly";
export type WheelLike = Pick<WheelEvent, "ctrlKey" | "deltaX" | "deltaY" | "deltaMode"> & {
  /** Non-standard (Chrome, Safari, Edge): a multiple of ±120 per mouse-wheel notch; absent in Firefox. */
  wheelDeltaY?: number;
};
type Device = "mouse" | "trackpad";

/** Events closer together than this belong to one gesture (trackpad momentum included). */
export const GESTURE_GAP_MS = 200;
const NOTCH = 120;
/** Firefox has no wheelDeltaY: pixel steps this large and whole come from a mouse wheel. */
const MOUSE_PIXEL_STEP = 40;

function device(e: WheelLike): Device {
  if (e.deltaMode !== 0) return "mouse"; // line or page steps come from a mouse wheel
  if (e.deltaX !== 0) return "trackpad"; // mouse wheels do not scroll sideways without Shift
  if (!Number.isInteger(e.deltaY)) return "trackpad";
  if (e.wheelDeltaY) return e.wheelDeltaY % NOTCH === 0 ? "mouse" : "trackpad";
  return Math.abs(e.deltaY) >= MOUSE_PIXEL_STEP ? "mouse" : "trackpad";
}

/** pinch → walk toward the cursor, two-finger scroll → pan, mouse wheel → dolly toward the cursor (one event, no history). */
export function wheelIntent(e: WheelLike): WheelIntent {
  if (e.ctrlKey) return "pinch"; // macOS and Windows report a trackpad pinch as ctrl + wheel
  return device(e) === "trackpad" ? "pan" : "dolly";
}

/**
 * Classifies a stream of wheel events, keeping one device per gesture so a two-finger scroll never flips
 * between pan and dolly mid-gesture. Any trackpad sign within a gesture makes the rest of it a pan.
 */
export function wheelClassifier(gapMs = GESTURE_GAP_MS): (e: WheelLike, now: number) => WheelIntent {
  let last = -Infinity;
  let current: Device = "mouse";
  return (e, now) => {
    const fresh = now - last > gapMs;
    last = now;
    if (e.ctrlKey) return "pinch";
    const seen = device(e);
    if (fresh || seen === "trackpad") current = seen;
    return current === "trackpad" ? "pan" : "dolly";
  };
}
