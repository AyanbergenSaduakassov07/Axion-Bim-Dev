import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "../lib/Headline";
import { PlanSvg } from "../lib/PlanSvg";
import { C, EASE_OUT, MONO } from "../lib/theme";
import { planFit } from "../lib/views";

// Shared sheet framing for the hook and the audit, so the cut between them is invisible.
export const SHEET = { x: 210, y: 40, ...planFit(1500, 780) };
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// 0–3 s. Hook: black frame, one wall draws itself in close-up, then the camera pulls back to the whole plan.
export const Hook = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  // first wall alone while close, the rest of the sheet as we pull back
  const draw = interpolate(frame, [0.2 * fps, 1.3 * fps, 3 * fps], [0, 0.3, 1], clamp);
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <div style={{
        position: "absolute", left: SHEET.x + SHEET.left, top: SHEET.y + SHEET.top, width: 400 * SHEET.k, height: 260 * SHEET.k,
        transformOrigin: `${50}% ${(44 / 260) * 100}%`,
        scale: interpolate(frame, [1.1 * fps, 2.8 * fps], [3.4, 1], { ...clamp, easing: Easing.bezier(0.65, 0, 0.35, 1) }),
      }}>
        <PlanSvg draw={draw} style={{ width: "100%", height: "100%" }} />
      </div>
      <Headline text="Every building starts as a drawing." at={0.3 * fps} style={{ position: "absolute", left: 120, bottom: 96, width: 1400 }} />
    </AbsoluteFill>
  );
};

// 3–8 s. The audit: a scan sweeps the sheet, rings snap onto four real-world drawing errors.
export const Audit = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scan = interpolate(frame, [0, 2 * fps], [0, 1], { ...clamp, easing: Easing.bezier(0.45, 0, 0.55, 1) });
  // a ring lands as the scan line passes its x
  const marks = [160, 104, 279, 360].map((x) => {
    const t = (x / 400) * 2 * fps;
    return interpolate(frame, [t, t + 0.45 * fps], [0, 1], { ...clamp, easing: Easing.bezier(...EASE_OUT) });
  });
  const open = marks.filter((m) => m > 0.5).length;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <div style={{
        position: "absolute", left: SHEET.x + SHEET.left, top: SHEET.y + SHEET.top, width: 400 * SHEET.k, height: 260 * SHEET.k,
        scale: interpolate(frame, [0, 5 * fps], [1, 1.06], clamp),
      }}>
        <PlanSvg draw={1} marks={marks} scan={frame < 2 * fps ? scan : null} style={{ width: "100%", height: "100%" }} />
      </div>
      <div style={{ position: "absolute", right: 120, top: 80, fontFamily: MONO, fontSize: 30, letterSpacing: "0.08em", color: open ? C.hv : C.dim }}>
        FINDINGS · {open}
      </div>
      <Headline text="And most drawings are wrong." at={1.9 * fps} accent={{ "wrong.": C.hv }} style={{ position: "absolute", left: 120, bottom: 96, width: 1400 }} />
    </AbsoluteFill>
  );
};
