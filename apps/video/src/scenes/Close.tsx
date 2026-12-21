import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CadSheet } from "../lib/CadSheet";
import { clamp, FilmHeading, useFilmLayout } from "../lib/film";
import { Headline } from "../lib/Headline";
import { C, EASE_OUT, MONO, SANS } from "../lib/theme";
import { BimView, TwinView } from "../lib/views";

const ease = { ...clamp, easing: Easing.bezier(...EASE_OUT) };

export const Montage = () => {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { portrait, margin, width } = useFilmLayout();
  const shot = seconds < 2 ? 0 : seconds < 4 ? 1 : 2;
  const local = seconds - shot * 2;
  const w = width - margin * 2;
  const h = portrait ? 1040 : 697;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <div style={{ position: "absolute", left: margin, top: portrait ? 370 : 216, width: w, height: h, scale: 1 + local * 0.022 }}>
        {shot === 0 && <CadSheet compact={portrait} draw={1} fill={0.15} />}
        {shot === 1 && <BimView p={1} W={w} H={h} />}
        {shot === 2 && <AbsoluteFill style={{ filter: "brightness(2)" }}>
          <TwinView angle={1.4 + local * 0.22} lift={30} floors={36} hour={18} scan={null} selected={-1} view={{ dist: 446, shiftX: 0, shiftY: 0, fov: 26 }} />
        </AbsoluteFill>}
      </div>
      <FilmHeading label="KAZAKHSTAN / ORDER 114" title="Built for Kazakhstan." />
    </AbsoluteFill>
  );
};

export const EndCard = () => {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { fps } = useVideoConfig();
  const { portrait, margin } = useFilmLayout();
  const draw = interpolate(seconds, [0, 0.9], [0, 1], ease);
  const blade = interpolate(seconds, [0.6, 1.3], [0, 1], ease);
  const word = interpolate(seconds, [1, 1.65], [0, 1], ease);
  const titleSize = portrait ? 70 : 72;
  return (
    <AbsoluteFill style={{
      backgroundColor: C.bg, alignItems: "center", justifyContent: "center", gap: portrait ? 55 : 43,
      padding: `0 ${margin}px`, paddingBottom: portrait ? 188 : 87, boxSizing: "border-box",
    }}>
      <div style={{ display: "flex", alignItems: "center", gap: 29, scale: 1 + seconds * 0.006 }}>
        <svg viewBox="0 0 64 64" width={portrait ? 154 : 165} height={portrait ? 154 : 165} style={{ overflow: "visible" }}>
          <path d="M26 8 L38 2 L60 54 L48 60 Z" fill={C.dim} opacity={blade} transform={`translate(${(1 - blade) * 30} ${(1 - blade) * -30})`} />
          <path d="M4 60 L26 8 L48 60 Z M17 60 L26 39 L35 60 Z" fillRule="evenodd" fill={C.paper}
            fillOpacity={interpolate(draw, [0.6, 1], [0, 1], clamp)} stroke={C.paper} strokeWidth={1.2}
            pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
        </svg>
        <div style={{ fontFamily: SANS, fontSize: portrait ? 131 : 148, fontWeight: 600, letterSpacing: "-0.06em", color: C.paper, opacity: word }}>
          axiom<span style={{ fontSize: 46, fontWeight: 500, color: C.dim, marginLeft: 14 }}>Labs</span>
        </div>
      </div>
      <div style={{ width: "100%", textAlign: "center" }}>
        <Headline text="Your agent builds it." at={1.1 * fps} size={titleSize} style={{ justifyContent: "center" }} />
        <Headline text="Axiom proves it." at={2.22 * fps} size={titleSize} style={{ justifyContent: "center" }} />
      </div>
      <div style={{ fontFamily: MONO, fontSize: portrait ? 36 : 33, color: C.hv,
        letterSpacing: "0.04em", opacity: interpolate(seconds, [2.9, 3.5], [0, 1], clamp) }}>
        axiomlabs.pages.dev
      </div>
    </AbsoluteFill>
  );
};
