import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "./Headline";
import { C, MONO } from "./theme";

export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export function useFilmLayout() {
  const { width, height } = useVideoConfig();
  const portrait = height > width;
  return { width, height, portrait, margin: portrait ? 70 : 96, top: portrait ? 172 : 72 };
}

export function FilmHeading({ label, title }: { readonly label: string; readonly title: string }) {
  const { margin, top, portrait } = useFilmLayout();
  return (
    <div style={{ position: "absolute", zIndex: 1, left: margin, right: margin, top }}>
      <div style={{ fontFamily: MONO, fontSize: portrait ? 25 : 22, letterSpacing: ".1em", color: C.dim, marginBottom: 15 }}>{label}</div>
      <Headline text={title} at={0} size={portrait ? 84 : 76} />
    </div>
  );
}

export function FilmTexture() {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 44%, transparent 49%, #0F11108C 100%)" }} />
      <Img src={staticFile("grain.svg")} style={{
        position: "absolute", width: 2208, height: 2208, left: -(frame % 5) * 37,
        top: -(frame % 7) * 23, opacity: 0.045, mixBlendMode: "screen",
      }} />
    </AbsoluteFill>
  );
}

export function ScanEdge({ progress, scan }: { readonly progress: number; readonly scan: boolean }) {
  const opacity = interpolate(progress, [0, 0.12, 0.86, 1], [0, 0.82, 0.82, 0], clamp);
  return (
    <div style={{
      position: "absolute", top: 0, bottom: 0, width: scan ? 3 : 1,
      left: `${progress * 100}%`, background: C.paper, opacity,
      boxShadow: scan ? `0 0 30px 5px ${C.ok}` : `0 0 12px 2px ${C.paper}`,
    }} />
  );
}
