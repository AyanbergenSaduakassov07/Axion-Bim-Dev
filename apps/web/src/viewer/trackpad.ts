// Mac trackpad gestures arrive as wheel events; this decides what each one should do to the camera.
export type WheelIntent = "pinch" | "pan" | "dolly";
export type WheelLike = Pick<WheelEvent, "ctrlKey" | "deltaX" | "deltaY" | "deltaMode"> & {
  /** Non-standard (Chrome, Safari): ±120 per mouse-wheel notch, -3 × deltaY for a trackpad. */
  wheelDeltaY?: number;
};

/** pinch → walk toward the cursor, two-finger scroll → pan, mouse wheel → dolly toward the cursor. */
export function wheelIntent(e: WheelLike): WheelIntent {
  if (e.ctrlKey) return "pinch"; // macOS reports a trackpad pinch as ctrl + wheel
  if (e.deltaMode !== 0) return "dolly"; // line or page steps come from a mouse wheel
  if (e.deltaX !== 0) return "pan"; // mouse wheels do not scroll sideways without Shift
  if (e.wheelDeltaY) return e.wheelDeltaY === -3 * e.deltaY ? "pan" : "dolly";
  return "dolly";
}
