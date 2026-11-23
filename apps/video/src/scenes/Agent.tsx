import { PER_FLOOR, phase } from "@landing/floorplan";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Headline } from "../lib/Headline";
import { PlanSvg } from "../lib/PlanSvg";
import { C, EASE_OUT, MONO } from "../lib/theme";
import { BimView, planFit } from "../lib/views";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const smooth = (v: number) => { const x = Math.min(1, Math.max(0, v)); return x * x * (3 - 2 * x); };
const STAGE = { x: 900, y: 90, W: 940, H: 900 };
const PROMPT = "Rebuild plan_L01.dwg as a 5 storey office. Check it, fix it, sign it.";

// Same tool names the landing's agent demo shows (apps/landing/index.html, section 01).
type Tool = { at: number; name: string; args: string; result: (frame: number) => string; tone?: "bad" | "ok" };

// 8–18 s. An agent drives Axiom over MCP: the sheet is converted, fixed, then rebuilt as five storeys.
export const Agent = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [5.6 * fps, 9.6 * fps], [0.44, 1], clamp);
  const s = phase(p), built = s.floors.filter((v) => v > 0.5).length, roof = s.roof > 0.5 ? 1 : 0;
  const elements = PER_FLOOR.reduce((a, [c, n]) => a + n * built + (c === "IfcSlab" ? roof : 0), 0);
  const tools: Tool[] = [
    { at: 3.0, name: "convert_cad", args: "file: plan_L01.dwg", result: () => "24.0 × 13.5 m · 13 walls · 4 findings", tone: "bad" },
    { at: 4.4, name: "fix", args: "findings: all", result: () => "4 resolved · 0 new · revision 23", tone: "ok" },
    { at: 5.6, name: "generate_model", args: "storeys: 5, schema: IFC4", result: () => `${built} storeys · ${elements.toLocaleString("en")} elements` },
  ];
  const marks = [0, 1, 2, 3].map((i) => interpolate(frame, [(3.5 + i * 0.12) * fps, (3.95 + i * 0.12) * fps], [0, 1], clamp));
  const typed = Math.floor(interpolate(frame, [0.8 * fps, 2.6 * fps], [0, PROMPT.length], clamp));
  const fit = planFit(STAGE.W, STAGE.H);
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <Headline text="Now your agent builds the model." at={0} size={64} style={{ position: "absolute", left: 100, top: 96, width: 760 }} />
      <div style={{
        position: "absolute", left: 100, top: 300, width: 760, height: 600, borderRadius: 16, border: `1px solid ${C.line}`,
        backgroundColor: "#141716", padding: "28px 32px", fontFamily: MONO, fontSize: 21, lineHeight: 1.55, color: C.paper,
        opacity: interpolate(frame, [0.2 * fps, 0.8 * fps], [0, 1], clamp),
        translate: `0 ${interpolate(frame, [0.2 * fps, 0.9 * fps], [30, 0], { ...clamp, easing: Easing.bezier(...EASE_OUT) })}px`,
      }}>
        <div style={{ color: C.dim, fontSize: 16, letterSpacing: "0.08em", marginBottom: 22 }}>AGENT · MCP: AXIOM</div>
        <div><span style={{ color: C.dim }}>› </span>{PROMPT.slice(0, typed)}<Caret on={typed < PROMPT.length || frame < 3 * fps} /></div>
        {tools.map((t) => {
          const k = interpolate(frame, [t.at * fps, (t.at + 0.3) * fps], [0, 1], clamp);
          const r = interpolate(frame, [(t.at + 0.45) * fps, (t.at + 0.7) * fps], [0, 1], clamp);
          if (k === 0) return null;
          const tone = t.tone === "bad" ? C.hv : t.tone === "ok" ? C.ok : C.paper;
          return (
            <div key={t.name} style={{ marginTop: 20, opacity: k, translate: `0 ${(1 - k) * 12}px` }}>
              <div><span style={{ color: tone }}>⏺ </span><b style={{ fontWeight: 500 }}>axiom · {t.name}</b><span style={{ color: C.dim }}> ({t.args})</span></div>
              <div style={{ color: tone === C.paper ? C.dim : tone, opacity: r, paddingLeft: 26 }}>⎿ {t.result(frame)}</div>
            </div>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: STAGE.x, top: STAGE.y, width: STAGE.W, height: STAGE.H }}>
        <div style={{ position: "absolute", inset: 0, opacity: smooth((p - 0.44) / 0.06) }}>
          <BimView p={p} W={STAGE.W} H={STAGE.H} />
        </div>
        <div style={{
          position: "absolute", left: fit.left, top: fit.top, width: 400 * fit.k, height: 260 * fit.k,
          opacity: interpolate(frame, [0.6 * fps, 1.4 * fps], [0, 1], clamp) * (1 - smooth((p - 0.47) / 0.05)),
        }}>
          <PlanSvg draw={1} marks={marks} fixed={frame > 4.9 * fps} style={{ width: "100%", height: "100%" }} />
        </div>
      </div>
      <div style={{ position: "absolute", left: 100, bottom: 70, fontFamily: MONO, fontSize: 20, letterSpacing: "0.06em", color: C.dim,
        opacity: interpolate(frame, [1.2 * fps, 1.8 * fps], [0, 1], clamp) }}>
        CLAUDE CODE · CODEX · CURSOR · ANY MCP CLIENT
      </div>
    </AbsoluteFill>
  );
};

const Caret = ({ on }: { readonly on: boolean }) => {
  const frame = useCurrentFrame();
  return <span style={{ opacity: on && Math.floor(frame / 15) % 2 === 0 ? 1 : 0, color: C.paper }}>▍</span>;
};
