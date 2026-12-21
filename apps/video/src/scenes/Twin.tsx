import { FLOORS } from "@landing/tower";
import { gid, temp } from "@landing/twin";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { clamp, FilmHeading, useFilmLayout } from "../lib/film";
import { C, MONO } from "../lib/theme";
import { TwinView } from "../lib/views";

const ease = { ...clamp, easing: Easing.bezier(0.65, 0, 0.35, 1) };
const VIEW = { dist: 470, shiftX: 0, shiftY: 0.015, fov: 26 };
const SELECTED = 13;

export const Twin = () => {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { portrait, margin } = useFilmLayout();
  const floors = Math.round(interpolate(seconds, [3.5, 5, 9.5, 11], [FLOORS, SELECTED + 1, SELECTED + 1, FLOORS], ease));
  const hour = interpolate(seconds, [0, 12], [6, 20], clamp);
  const scan = interpolate(seconds, [0.5, 3.2], [0, 1], clamp);
  const card = interpolate(seconds, [4.7, 5.4, 9.25, 9.7], [0, 1, 1, 0], ease);
  const clock = [Math.floor(hour), Math.floor((hour % 1) * 60)].map((v) => String(v).padStart(2, "0")).join(":");
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <div style={{
        position: "absolute", left: portrait ? 70 : 438, top: portrait ? 405 : 140, width: portrait ? 940 : 850,
        height: portrait ? 870 : 740, filter: "brightness(2.15)",
      }}>
        <TwinView angle={0.6 + seconds * 0.12} lift={interpolate(seconds, [0, 12], [-20, 60], clamp)} floors={floors}
          hour={hour} scan={scan < 1 ? scan : null} selected={card > 0.5 ? SELECTED : -1} view={VIEW} />
      </div>
      <FilmHeading label="HANDOVER / SIMULATED TELEMETRY" title="A live digital twin." />
      <div style={{
        position: "absolute", right: margin, top: portrait ? 1280 : 370, width: portrait ? 485 : 455, boxSizing: "border-box", padding: 28,
        border: `1px solid ${C.line}`, backgroundColor: "#141716", fontFamily: MONO, fontSize: portrait ? 28 : 24,
        lineHeight: 1.7, color: C.paper, opacity: card, translate: `${(1 - card) * 25}px 0`,
      }}>
        <div style={{ color: C.dim, fontSize: ".72em", letterSpacing: "0.06em" }}>IFCBUILDINGSTOREY / L{SELECTED + 1}</div>
        <div>GlobalId {gid(SELECTED).slice(0, 11)}…</div>
        <div>{temp(SELECTED, hour).toFixed(1)} °C <span style={{ color: C.dim }}>·</span> revision 23</div>
      </div>
      <div style={{
        position: "absolute", left: margin, top: portrait ? 1290 : 724, width: portrait ? 355 : 385,
        fontFamily: MONO, fontSize: portrait ? 28 : 25, color: C.paper,
      }}>
        <div>{clock} <span style={{ color: C.dim }}>·</span> {floors}/{FLOORS} STOREYS</div>
        <div style={{ marginTop: 18, height: 3, background: C.line }}>
          <div style={{ height: 3, width: `${(hour - 6) / 14 * 100}%`, background: C.ok }} />
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 11, color: C.dim, fontSize: ".73em" }}>
          <span>06:00</span><span>20:00</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};
