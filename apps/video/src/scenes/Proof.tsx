import { AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { clamp, FilmHeading, useFilmLayout } from "../lib/film";
import { C, MONO } from "../lib/theme";

const SOURCE = { width: 1440, height: 900, rate: 0.4 };
const frameStyle = { backgroundColor: "#141716", border: `1px solid ${C.line}`, borderRadius: 12, overflow: "hidden" };

function EvidenceInset({ comparing, width, trimBefore }: {
  readonly comparing: boolean;
  readonly width: number;
  readonly trimBefore: number;
}) {
  const scale = width / 550;
  const x = comparing ? 160 : 10;
  const y = comparing ? 348 : 729;
  return (
    <div style={{ ...frameStyle, width, height: Math.round(134 * scale), position: "relative" }}>
      <OffthreadVideo src={staticFile("captures/axiom-fixture.mp4")} muted trimBefore={trimBefore} playbackRate={SOURCE.rate}
        style={{ position: "absolute", left: -x * scale, top: -y * scale, width: SOURCE.width * scale, height: SOURCE.height * scale }} />
    </div>
  );
}

export const Proof = () => {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { portrait, margin } = useFilmLayout();
  const comparing = seconds >= 5.7;
  // Jump past the recording's loading state when the heading switches to revisions.
  const trimBefore = comparing ? 90 : 16;
  const scale = interpolate(seconds, [0, 11], [1, 1.025], clamp);
  const preview = portrait ? { width: 940, height: 588, top: 374 } : { width: 1120, height: 700, top: 200 };
  const inset = portrait ? { left: margin, top: 1006, width: 940 } : { left: 1284, top: 424, width: 540 };
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <FilmHeading label="AXIOM BIM / FIXTURE RECORDING" title={comparing ? "Trace the revision." : "Open the evidence."} />
      <div style={{ ...frameStyle, position: "absolute", left: margin, ...preview }}>
        <OffthreadVideo src={staticFile("captures/axiom-fixture.mp4")} muted trimBefore={trimBefore} playbackRate={SOURCE.rate}
          style={{ width: "100%", height: "100%", objectFit: "contain", scale }} />
      </div>
      <div style={{ position: "absolute", ...inset, fontFamily: MONO, color: C.paper }}>
        <div style={{ color: C.dim, fontSize: portrait ? 27 : 22, marginBottom: 13, letterSpacing: ".07em" }}>EVIDENCE DETAIL</div>
        <EvidenceInset comparing={comparing} width={inset.width} trimBefore={trimBefore} />
        <div style={{ color: C.dim, fontSize: portrait ? 26 : 20, marginTop: 18, letterSpacing: ".08em" }}>
          SYNTHETIC IFC FIXTURE
        </div>
      </div>
    </AbsoluteFill>
  );
};
