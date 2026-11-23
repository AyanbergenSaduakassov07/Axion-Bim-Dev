import type React from "react";
import { AX_X, AX_Y, COLS, FURN, WALLS, rect, solids } from "@landing/floorplan";
import { C, MONO } from "./theme";

// The landing's floor plan (apps/landing/src/floorplan.ts) drawn as line work, in plan units (viewBox 400 x 260).
// Same findings as the landing's drawing audit (apps/landing/src/plan.ts MARKS).
export const MARKS: [x: number, y: number, label: string][] = [
  [160, 196, "REI 60 MISSING"],
  [104, 120, "UNIT ×10⁹ mm³"],
  [279, 144, "DOOR 760 < 800"],
  [360, 182, "GEOREF 290 KM"],
];

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const WALL_RECTS = WALLS.flatMap((w) => solids(w).map(([a, b]) => rect(w, a, b)));
const OPENINGS = WALLS.flatMap((w) => w[5].map(([at, len, kind]) => ({ r: rect(w, at, at + len), kind })));

export type PlanProps = {
  /** 0..1 line drawing progress, walls first in plan order */
  readonly draw: number;
  /** 0..1 solid fill of walls and columns */
  readonly fill?: number;
  /** per finding, 0..1 entrance (ring pops, label slides) */
  readonly marks?: number[];
  /** findings resolved: rings turn green */
  readonly fixed?: boolean;
  /** 0..1 audit scan bar position, null hides it */
  readonly scan?: number | null;
  readonly style?: React.CSSProperties;
  readonly children?: React.ReactNode;
};

export const PlanSvg = ({ draw, fill = 0, marks = [], fixed = false, scan = null, style, children }: PlanProps) => {
  const n = WALL_RECTS.length;
  const k = (i: number, of: number) => clamp01((draw - (i / of) * 0.7) / 0.3);
  return (
    <svg viewBox="0 0 400 260" style={{ overflow: "visible", ...style }}>
      <g stroke={C.line} strokeWidth={0.5} strokeDasharray="4 3" opacity={clamp01(draw * 2)}>
        {AX_X.map((x) => <path key={`x${x}`} d={`M${x} 21V236`} />)}
        {AX_Y.map((y) => <path key={`y${y}`} d={`M21 ${y}H372`} />)}
      </g>
      <g fill="none" stroke={C.dim} strokeWidth={0.5} opacity={clamp01((draw - 0.6) / 0.4)}>
        {FURN.map(([x, y, w, d], i) => <rect key={i} x={x} y={y} width={w} height={d} />)}
        {OPENINGS.map(({ r: [x, y, w, h], kind }, i) => kind === "w"
          ? <path key={i} d={w > h ? `M${x} ${y + h / 2}h${w}` : `M${x + w / 2} ${y}v${h}`} stroke={C.paper} />
          : <path key={i} d={`M${x} ${y}v${w}a${w} ${w} 0 0 0 ${w} -${w}`} />)}
      </g>
      {WALL_RECTS.map(([x, y, w, h], i) => (
        <rect key={i} x={x} y={y} width={w} height={h} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - k(i, n)}
          fill={C.paper} fillOpacity={fill} stroke={C.paper} strokeWidth={0.7} />
      ))}
      {COLS.map(([x, y], i) => (
        <rect key={i} x={x - 4} y={y - 4} width={8} height={8} pathLength={1} strokeDasharray={1}
          strokeDashoffset={1 - k(i, COLS.length)} fill={C.paper} fillOpacity={Math.max(fill, 0.25 * k(i, COLS.length))}
          stroke={C.paper} strokeWidth={0.7} />
      ))}
      {children}
      {draw > 0 && draw < 0.48 && (
        <g>
          <path d={`M40 44h${320 * clamp01(draw / 0.48)}`} stroke={C.paper} strokeWidth=".72" />
          <circle cx={40 + 320 * clamp01(draw / 0.48)} cy={44} r="2.1" fill={C.paper} />
        </g>
      )}
      {scan !== null && (
        <g>
          <rect x={0} y={0} width={400 * scan} height={260} fill={C.paper} opacity={0.04} />
          <path d={`M${400 * scan} 0V260`} stroke={C.paper} strokeWidth={0.8} opacity={0.8} />
        </g>
      )}
      {MARKS.map(([x, y, label], i) => {
        const m = marks[i] ?? 0;
        if (m <= 0) return null;
        const col = fixed ? C.ok : C.hv, text = fixed ? "RESOLVED" : label;
        const w = text.length * 5.2 + 10, lx = x > 300 ? x - 14 - w : x + 14;
        // back-out overshoot so the ring "snaps" onto the error
        const pop = 1 + 2.2 * (m - 1) ** 3 + 1.2 * (m - 1) ** 2;
        return (
          <g key={i} style={{ filter: fixed ? undefined : "drop-shadow(0 0 3px #FF5B1F65)" }}>
            <circle cx={x} cy={y} r={11 * pop} fill="none" stroke={col} strokeWidth={1.4} />
            <circle cx={x} cy={y} r={2} fill={col} />
            <g opacity={clamp01((m - 0.4) / 0.6)}>
              <path d={`M${x} ${y - 6}L${x > 300 ? lx + w : lx} ${y - 15}`} pathLength={1}
                stroke={col} strokeWidth=".8" strokeDasharray={1} strokeDashoffset={1 - m} />
              <rect x={lx} y={y - 22} width={w} height={13} fill={col} />
              <text x={lx + 5} y={y - 13} fontFamily={MONO} fontSize={7.4} fill={C.bg} fontWeight={500}>{text}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
};
