import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "../lib/Headline";
import { PlanSvg } from "../lib/PlanSvg";
import { C, EASE_OUT, MONO, SANS } from "../lib/theme";
import { BimView, TwinView } from "../lib/views";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = { ...clamp, easing: Easing.bezier(...EASE_OUT) };

// 45–53 s. Three match cuts, plan → model → twin, under the market line.
export const Montage = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const shot = frame < 2.6 * fps ? 0 : frame < 5.2 * fps ? 1 : 2;
  const local = frame - [0, 2.6, 5.2][shot] * fps;
  const push = 1 + local / fps * 0.03;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <AbsoluteFill style={{ scale: push }}>
        {shot === 0 && <PlanSvg draw={1} fill={0.15} style={{ position: "absolute", left: 360, top: 140, width: 1200, height: 780 }} />}
        {shot === 1 && <div style={{ position: "absolute", left: 360, top: 90, width: 1200, height: 900 }}><BimView p={1} W={1200} H={900} /></div>}
        {shot === 2 && <TwinView angle={1.4 + local / fps * 0.15} lift={40} floors={36} hour={18} scan={null} selected={-1} view={{ dist: 400, shiftX: 0, shiftY: -0.04, fov: 26 }} />}
      </AbsoluteFill>
      <AbsoluteFill style={{ background: `linear-gradient(0deg, ${C.bg} 8%, transparent 45%)` }} />
      <div style={{ position: "absolute", left: 120, bottom: 100, width: 1500 }}>
        <Headline text="Built for Kazakhstan." at={0.3 * fps} size={96} />
        <Headline text="Built for Order 114." at={2.6 * fps} size={96} accent={{ "114.": C.hv }} />
      </div>
      <div style={{ position: "absolute", right: 120, top: 90, fontFamily: MONO, fontSize: 22, letterSpacing: "0.08em", color: C.dim }}>
        KZ · ORDER 114 · IFC4 · IDS
      </div>
    </AbsoluteFill>
  );
};

// 53–60 s. The mark assembles (frame draws, blade slides in), wordmark, tagline, URL.
export const EndCard = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const draw = interpolate(frame, [0, 0.9 * fps], [0, 1], ease);
  const blade = interpolate(frame, [0.6 * fps, 1.3 * fps], [0, 1], ease);
  const word = interpolate(frame, [1.1 * fps, 1.8 * fps], [0, 1], ease);
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, alignItems: "center", justifyContent: "center", gap: 56 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 36 }}>
        <svg viewBox="0 0 64 64" width={170} height={170} style={{ overflow: "visible" }}>
          <path d="M26 8 L38 2 L60 54 L48 60 Z" fill={C.hv} opacity={blade} transform={`translate(${(1 - blade) * 30} ${(1 - blade) * -30})`} />
          <path d="M4 60 L26 8 L48 60 Z M17 60 L26 39 L35 60 Z" fillRule="evenodd" fill={C.paper} fillOpacity={interpolate(draw, [0.6, 1], [0, 1], clamp)}
            stroke={C.paper} strokeWidth={1.2} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
        </svg>
        <div style={{ fontFamily: SANS, fontSize: 150, fontWeight: 600, letterSpacing: "-0.05em", color: C.paper, opacity: word, translate: `${(1 - word) * -24}px 0` }}>
          axiom<span style={{ fontSize: 46, fontWeight: 500, letterSpacing: "-0.01em", color: C.dim, marginLeft: 14 }}>Labs</span>
        </div>
      </div>
      <Headline text="Your agent builds it. Axiom proves it." at={2 * fps} size={64} accent={{ "proves": C.hv }} style={{ justifyContent: "center" }} />
      <div style={{ fontFamily: MONO, fontSize: 30, letterSpacing: "0.06em", color: C.dim, opacity: interpolate(frame, [3.6 * fps, 4.2 * fps], [0, 1], clamp) }}>
        axiomlabs.pages.dev
      </div>
    </AbsoluteFill>
  );
};
