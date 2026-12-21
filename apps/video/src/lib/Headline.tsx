import type React from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { C, EASE_OUT, SANS } from "./theme";

type Props = {
  readonly text: string;
  /** frame (scene-local) the first word starts */
  readonly at: number;
  /** frame the whole line leaves; omit to keep it */
  readonly out?: number;
  readonly size?: number;
  readonly color?: string;
  /** words drawn in this colour, e.g. the one word that carries the finding */
  readonly accent?: Record<string, string>;
  readonly style?: React.CSSProperties;
};

// One voice-over line as kinetic type: words rise out of a mask one by one, the line leaves as a block.
// Stagger follows speech pace (~150 wpm = one word every ~12 frames at 30 fps, tightened for on-screen reading).
export const Headline = ({ text, at, out, size = 96, color = C.paper, accent = {}, style }: Props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = text.split(" ");
  const leave = out === undefined ? 0 : interpolate(frame, [out, out + 0.35 * fps], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.7, 0, 0.84, 0),
  });
  return (
    <div style={{
      fontFamily: SANS, fontSize: size, fontWeight: 500, letterSpacing: "-0.035em", lineHeight: 1.04,
      color, display: "flex", flexWrap: "wrap", columnGap: "0.24em", opacity: 1 - leave,
      translate: `0 ${-leave * 24}px`, ...style,
    }}>
      {words.map((w, i) => {
        const t0 = at + i * 0.22 * fps;
        const k = interpolate(frame, [t0, t0 + 0.6 * fps], [0, 1], {
          extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(...EASE_OUT),
        });
        return (
          <span key={i} style={{ overflow: "hidden", display: "inline-block", paddingBottom: "0.08em" }}>
            <span style={{ display: "inline-block", translate: `0 ${(1 - k) * 105}%`, color: accent[w] ?? color }}>{w}</span>
          </span>
        );
      })}
    </div>
  );
};
