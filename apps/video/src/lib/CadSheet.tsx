import { AX_X, AX_Y, LIFT, MM, ROOMS, STAIR } from "@landing/floorplan";
import { PlanSvg, type PlanProps } from "./PlanSvg";
import { C, MONO } from "./theme";

const ROOMS_LABEL = ["OPEN OFFICE", "WORKROOM", "SERVICES", "WC", "MEETING"];
const LEVELS = Array.from({ length: 6 }, (_, i) => 142 - i * 14);
const sheetInk = "#A3AD9F";

function Dimensions({ draw }: { readonly draw: number }) {
  const shown = Math.max(0, Math.min(1, (draw - 0.4) / 0.6));
  return (
    <g fontFamily={MONO} fontSize={5.6} fill={sheetInk} stroke={sheetInk} strokeWidth={0.28} opacity={shown}>
      <path d="M40 24H360 M40 31H360 M24 44V224 M32 44V224" />
      {AX_X.map((x, i) => <g key={x}>
        <path d={`M${x} 18V42 M${x - 1.8} 33l3.6 -4`} />
        <circle cx={x} cy={12} r={4.5} fill="none" />
        <text x={x} y={14} textAnchor="middle" stroke="none">{i + 1}</text>
        {i > 0 && <text x={(x + AX_X[i - 1]) / 2} y={29} textAnchor="middle" stroke="none">{(x - AX_X[i - 1]) * MM}</text>}
      </g>)}
      {AX_Y.map((y, i) => <g key={y}>
        <path d={`M20 ${y}H39 M30 ${y + 2}l4 -4`} />
        <circle cx={12} cy={y} r={4.5} fill="none" />
        <text x={12} y={y + 2} textAnchor="middle" stroke="none">{"ABC"[i]}</text>
      </g>)}
      <text x={200} y={22} textAnchor="middle" stroke="none">24 000</text>
      <text x={22} y={134} textAnchor="middle" stroke="none" transform="rotate(-90 22 134)">13 500</text>
      <path d="M36 133H373" strokeDasharray="4 3" opacity=".6" />
      <text x={379} y={135} stroke="none">A</text>
      <path d="M43 249H82 M43 247v4 M56 247v4 M69 247v4 M82 247v4 M354 250v-14l-3 6m3-6 3 6" strokeWidth=".6" />
      <text x={43} y={245} stroke="none">0     3 m</text>
      <text x={354} y={234} stroke="none" textAnchor="middle">N</text>
    </g>
  );
}

export function PlanDetails({ draw }: { readonly draw: number }) {
  const shown = Math.max(0, Math.min(1, (draw - 0.48) / 0.52));
  return (
    <>
      <Dimensions draw={draw} />
      <g opacity={shown} stroke={sheetInk} strokeWidth=".38" fill="none">
        {ROOMS.map(([x, y, w, h, type], i) => <g key={i}>
          <text x={x + w / 2} y={y + h * 0.78} textAnchor="middle" fill={sheetInk} stroke="none" fontFamily={MONO} fontSize="4">{ROOMS_LABEL[type]}</text>
          <text x={x + w / 2} y={y + h * 0.86} textAnchor="middle" fill={C.dim} stroke="none" fontFamily={MONO} fontSize="3.8">{`L01-${String(i + 1).padStart(2, "0")}`}</text>
        </g>)}
        {[0, 1].map((flight) => <g key={flight} transform={`translate(${STAIR.x + flight * (STAIR.w + STAIR.gap)} ${STAIR.y})`}>
          <rect width={STAIR.w} height={STAIR.steps * STAIR.run} />
          {Array.from({ length: STAIR.steps }, (_, i) => <path key={i} d={`M0 ${i * STAIR.run}h${STAIR.w}`} />)}
          <path d="M12 56V8l-3 4m3-4 3 4" strokeWidth=".8" />
        </g>)}
        <rect x={LIFT[0]} y={LIFT[1]} width={LIFT[2]} height={LIFT[3]} />
        <path d={`M${LIFT[0]} ${LIFT[1]}l${LIFT[2]} ${LIFT[3]}m0 -${LIFT[3]}l-${LIFT[2]} ${LIFT[3]}`} />
      </g>
    </>
  );
}

function Elevation({ section }: { readonly section: boolean }) {
  return (
    <g stroke={sheetInk} fill="none" strokeWidth=".65" fontFamily={MONO}>
      <path d="M10 65H142V142H10Z M5 142H155 M76 65V142 M44 65V142 M110 65V142" />
      {LEVELS.map((y, i) => <g key={y}>
        <path d={`M5 ${y}H156`} strokeDasharray={section ? undefined : "3 1"} />
        {i < 5 && Array.from({ length: 6 }, (_, j) => section
          ? <path key={j} d={`M${16 + j * 20} ${y - 2}l8 -8`} />
          : <rect key={j} x={17 + j * 20} y={y - 11} width={11} height={8} />)}
        <text x={159} y={y + 2} stroke="none" fill={sheetInk} fontSize="4.6">{(3.2 * i).toFixed(2)}</text>
      </g>)}
      <text x={8} y={157} fill={C.paper} stroke="none" fontSize="6" letterSpacing=".7">{section ? "SECTION A—A" : "SOUTH ELEVATION"}</text>
    </g>
  );
}

export function CadSheet({ compact, ...plan }: PlanProps & { readonly compact: boolean }) {
  const detail = Math.max(0, Math.min(1, (plan.draw - 0.24) * 2));
  const width = compact ? 432 : 640;
  return (
    <svg viewBox={`0 0 ${width} ${compact ? 422 : 338}`} style={{ width: "100%", height: "100%" }}>
      <g opacity={detail} fontFamily={MONO}>
        <rect x="1" y="1" width={width - 2} height={compact ? 420 : 336} rx="1" fill="#161A17" stroke={C.line} />
        <path d={`M1 28H${width - 1} M1 ${compact ? 389 : 302}H${width - 1}`} stroke={C.line} />
        <text x="16" y="18" fontSize="7" letterSpacing="1.2" fill={C.paper}>AXIOM / OFFICE STUDY</text>
        <text x={width - 16} y="18" textAnchor="end" fontSize="6" fill={sheetInk}>CONCEPT SHEET · A-101</text>
        <text x="16" y={compact ? 407 : 321} fontSize="6.3" letterSpacing=".5" fill={C.paper}>LEVEL 01 · GENERAL ARRANGEMENT</text>
        <text x={width - 16} y={compact ? 407 : 321} textAnchor="end" fontSize="5.8" fill={C.dim}>DEMO GEOMETRY · DIMENSIONS IN mm</text>
        <g transform={compact ? "translate(36 252) scale(.86)" : "translate(444 -16)"}>
          <Elevation section={false} />
        </g>
        <g transform={compact ? "translate(224 252) scale(.86)" : "translate(444 126)"}>
          <Elevation section />
        </g>
      </g>
      <g transform="translate(16 33)">
        <PlanSvg {...plan} style={{ width: 400, height: 260 }}>
          <PlanDetails draw={plan.draw} />
        </PlanSvg>
      </g>
    </svg>
  );
}
