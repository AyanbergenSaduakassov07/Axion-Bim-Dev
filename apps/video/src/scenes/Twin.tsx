import { FLOORS } from "@landing/tower";
import { gid, temp } from "@landing/twin";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "../lib/Headline";
import { C, EASE_OUT, MONO } from "../lib/theme";
import { TwinView } from "../lib/views";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const io = Easing.bezier(0.65, 0, 0.35, 1);
const VIEW = { dist: 470, shiftX: 0.16, shiftY: 0.06, fov: 26 };
const SELECTED = 13; // L14

// 33–45 s. The finished building as a live twin: orbit, scan, section cut down to L14, scrub the day.
export const Twin = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const floors = Math.round(interpolate(frame, [3.5 * fps, 5 * fps, 9.5 * fps, 11 * fps], [FLOORS, SELECTED + 1, SELECTED + 1, FLOORS], { ...clamp, easing: io }));
  const hour = interpolate(frame, [0, 12 * fps], [6, 20], clamp);
  const scanY = interpolate(frame, [0.5 * fps, 3.2 * fps], [0, 1], clamp);
  const card = interpolate(frame, [5 * fps, 5.6 * fps, 9.2 * fps, 9.6 * fps], [0, 1, 1, 0], { ...clamp, easing: Easing.bezier(...EASE_OUT) });
  const hh = Math.floor(hour), mm = Math.floor((hour - hh) * 60);
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <TwinView angle={0.6 + frame / fps * 0.12} lift={interpolate(frame, [0, 12 * fps], [-20, 60], clamp)} floors={floors}
        hour={hour} scan={frame < 3.2 * fps ? scanY : null} selected={card > 0.5 ? SELECTED : -1} view={VIEW} />
      <div style={{ position: "absolute", left: 120, top: 100, width: 760 }}>
        <Headline text="From the first line to the finished twin." at={0.3 * fps} out={6.5 * fps} size={84} />
        <Headline text="One chain of proof." at={7 * fps} size={84} style={{ position: "absolute", top: 0 }} />
      </div>
      <div style={{
        position: "absolute", right: 140, top: 360, width: 440, padding: 28, border: `1px solid ${C.line}`, backgroundColor: "#141716",
        fontFamily: MONO, fontSize: 22, lineHeight: 1.7, color: C.paper, opacity: card, translate: `${(1 - card) * 30}px 0`,
      }}>
        <div style={{ color: C.dim, fontSize: 16, letterSpacing: "0.08em" }}>IFCBUILDINGSTOREY · L{SELECTED + 1}</div>
        <div>GlobalId {gid(SELECTED).slice(0, 12)}…</div>
        <div>Temp {temp(SELECTED, hour).toFixed(1)} °C</div>
        <div style={{ color: C.ok }}>Findings 0 · Rev 23</div>
      </div>
      <div style={{ position: "absolute", left: 120, bottom: 100, fontFamily: MONO, fontSize: 26, letterSpacing: "0.06em", color: C.dim }}>
        {String(hh).padStart(2, "0")}:{String(mm).padStart(2, "0")} · {floors} / {FLOORS} STOREYS · DEMO DATA
      </div>
    </AbsoluteFill>
  );
};
