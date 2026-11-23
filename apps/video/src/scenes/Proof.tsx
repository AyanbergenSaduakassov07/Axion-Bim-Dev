import type { StoryState } from "@landing/story";
import { useState } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "../lib/Headline";
import { C, EASE_OUT, MONO } from "../lib/theme";
import { StoryView } from "../lib/views";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// 18–33 s. Baiterek builds element by element, Axiom flags it orange, fixes turn it green, the revision is signed.
export const Proof = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [s, setS] = useState<StoryState>({ findings: 0, mhi: null, elements: 0 });
  const p = interpolate(frame, [0, 12.5 * fps], [0, 0.85], clamp);
  const stamp = interpolate(frame, [12 * fps, 12.5 * fps], [0, 1], { ...clamp, easing: Easing.bezier(...EASE_OUT) });
  const row = (label: string, value: string, color: string = C.paper) => (
    <div style={{ display: "flex", justifyContent: "space-between", borderTop: `1px solid ${C.line}`, padding: "18px 0" }}>
      <span style={{ color: C.dim }}>{label}</span><span style={{ color }}>{value}</span>
    </div>
  );
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <StoryView p={p} onState={setS} />
      <div style={{ position: "absolute", left: 120, top: 100, width: 820 }}>
        <Headline text="Axiom checks every element." at={0.2 * fps} out={5.2 * fps} size={84} />
        <Headline text="Every finding shown." at={5.6 * fps} out={9.4 * fps} size={84} accent={{ "finding": C.hv }} style={{ position: "absolute", top: 0 }} />
        <Headline text="Every revision signed." at={9.8 * fps} size={84} accent={{ "signed.": C.ok }} style={{ position: "absolute", top: 0 }} />
      </div>
      <div style={{ position: "absolute", left: 120, bottom: 110, width: 520, fontFamily: MONO, fontSize: 26, letterSpacing: "0.04em",
        opacity: interpolate(frame, [0.8 * fps, 1.4 * fps], [0, 1], clamp) }}>
        {row("ELEMENTS", s.elements.toLocaleString("en"))}
        {row("FINDINGS", String(s.findings), s.findings ? C.hv : C.paper)}
        {row("MODEL HEALTH", s.mhi === null ? "—" : s.mhi.toFixed(1), s.mhi !== null && s.mhi > 95 ? C.ok : C.paper)}
      </div>
      <div style={{
        position: "absolute", right: 120, bottom: 110, fontFamily: MONO, fontSize: 30, letterSpacing: "0.1em", color: C.ok,
        border: `2px solid ${C.ok}`, padding: "16px 26px", opacity: stamp, scale: 1.4 - 0.4 * stamp, rotate: `${-4 * stamp}deg`,
      }}>
        REV 23 · SIGNED · SHA256 4C1E…07B2
      </div>
    </AbsoluteFill>
  );
};
