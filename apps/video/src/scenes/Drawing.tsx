import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CadSheet } from "../lib/CadSheet";
import { clamp, FilmHeading, useFilmLayout } from "../lib/film";
import { C, EASE_OUT, MONO } from "../lib/theme";

import { FINDING_TIMES } from "../timeline";

function DrawingPlate({ audit }: { readonly audit: boolean }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { portrait, margin } = useFilmLayout();
  const easing = { ...clamp, easing: Easing.bezier(...EASE_OUT) };
  const draw = audit ? 1 : interpolate(frame, [0.15 * fps, 2.6 * fps], [0, 1], clamp);
  const scale = audit
    ? interpolate(frame, [0, 8.8 * fps], [1, 1.032], clamp)
    : interpolate(frame, [0.15 * fps, 2.7 * fps], [1.9, 1], easing);
  const scan = interpolate(frame, [0.22 * fps, 2.7 * fps], [0, 1], clamp);
  const marks = audit ? FINDING_TIMES.map((t) => interpolate(frame, [t * fps, (t + 0.4) * fps], [0, 1], easing)) : [];
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <div style={{
        position: "absolute", left: margin, right: margin, top: portrait ? 390 : 220, height: portrait ? 990 : 670,
        transformOrigin: "42% 31%", scale,
      }}>
        <CadSheet compact={portrait} draw={draw} marks={marks} scan={audit && scan < 1 ? scan : null} />
      </div>
      <FilmHeading label={audit ? "DRAWING AUDIT / DEMO" : "A-101 / SOURCE DRAWING"} title={audit ? "What’s wrong." : "Start with the drawing."} />
      {audit && (
        <div style={{
          position: "absolute", right: margin, top: portrait ? 343 : 122, color: C.hv, fontFamily: MONO,
          fontSize: portrait ? 28 : 26, letterSpacing: ".08em",
        }}>
          {String(marks.filter((mark) => mark > 0.5).length).padStart(2, "0")} / 04 FINDINGS
        </div>
      )}
      {audit && <AbsoluteFill style={{ backgroundColor: C.paper, opacity: interpolate(frame, [6, 8, 13], [0, 0.16, 0], clamp) }} />}
    </AbsoluteFill>
  );
}

export const Hook = () => <DrawingPlate audit={false} />;
export const Audit = () => <DrawingPlate audit />;
