import { PER_FLOOR, phase } from "@landing/floorplan";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { PlanDetails } from "../lib/CadSheet";
import { clamp, FilmHeading, useFilmLayout } from "../lib/film";
import { PlanSvg } from "../lib/PlanSvg";
import { C, MONO } from "../lib/theme";
import { BimView, planFit } from "../lib/views";

import { TOOL_TIMES } from "../timeline";

const PROMPT = "Rebuild plan_L01.dwg as a five-storey office. Check it and record the revision.";

function AgentTerminal({ built, elements }: { readonly built: number; readonly elements: number }) {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { portrait, margin } = useFilmLayout();
  const typed = Math.floor(interpolate(seconds, [0.48, 1.14, 1.29, 2.37], [0, 31, 31, PROMPT.length], clamp));
  const tools = [
    { name: "convert_cad", input: "file=plan_L01.dwg", result: "24 000 × 13 500 mm  /  4 findings", tone: C.hv },
    { name: "fix", input: "scope=reviewed_findings", result: "4 resolved  /  revision 23 staged", tone: C.ok },
    { name: "generate_model", input: "storeys=5  schema=IFC4", result: `${built}/5 storeys  /  ${elements} elements`, tone: C.ok },
  ];
  return (
    <div style={{
      position: "absolute", left: margin, top: portrait ? 340 : 240, width: portrait ? 940 : 790,
      boxSizing: "border-box", height: portrait ? 620 : 599, border: `1px solid ${C.line}`, borderRadius: 12,
      color: C.paper, background: "#131715", fontFamily: MONO, fontSize: portrait ? 30 : 26, lineHeight: 1.44, overflow: "hidden",
    }}>
      <div style={{ padding: "16px 26px", display: "flex", justifyContent: "space-between", borderBottom: `1px solid ${C.line}`, color: C.dim, fontSize: portrait ? 24 : 22 }}>
        <span>AXIOM WORKBENCH</span><span>SIMULATED SESSION</span>
      </div>
      <div style={{ padding: "20px 26px" }}>
        <div style={{ color: C.dim, fontSize: ".75em", marginBottom: 10 }}>./office-study &nbsp;·&nbsp; MCP CONNECTED</div>
        <div style={{ minHeight: "2.9em" }}>
          <span style={{ color: C.ok, marginRight: 12 }}>›</span>{PROMPT.slice(0, typed)}
          {typed < PROMPT.length && <span style={{ color: C.ok, opacity: Math.floor(seconds * 4) % 2 === 0 ? 1 : 0 }}>▎</span>}
        </div>
        {tools.map((tool, index) => (
          <div key={tool.name} style={{
            opacity: interpolate(seconds, [TOOL_TIMES[index], TOOL_TIMES[index] + 0.28], [0, 1], clamp),
            marginTop: 12, borderLeft: `2px solid ${C.line}`, paddingLeft: 15,
          }}>
            <div>mcp.axiom.{tool.name} <span style={{ color: C.dim, fontSize: ".77em" }}>{tool.input}</span></div>
            <div style={{ color: tool.tone, fontSize: ".88em", opacity: interpolate(seconds, [TOOL_TIMES[index] + 0.34, TOOL_TIMES[index] + 0.57], [0, 1], clamp) }}>↳ {tool.result}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export const Agent = () => {
  const seconds = useCurrentFrame() / useVideoConfig().fps;
  const { portrait } = useFilmLayout();
  const stage = portrait ? { x: 80, y: 944, w: 920, h: 630 } : { x: 895, y: 161, w: 970, h: 706 };
  const p = interpolate(seconds, [6.15, 10.2], [0.44, 1], clamp);
  const { floors, roof } = phase(p);
  const built = floors.filter((v) => v > 0.5).length;
  const elements = Math.round(PER_FLOOR.reduce((sum, [kind, count]) =>
    sum + count * floors.reduce((total, floor) => total + floor, 0) + (kind === "IfcSlab" ? roof : 0), 0));
  const fit = planFit(stage.w, stage.h);
  const marks = [0, 1, 2, 3].map((i) => interpolate(seconds, [3.5 + i * 0.12, 3.95 + i * 0.12], [0, 1], clamp));
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <FilmHeading label="CAD → IFC4" title="Build it from a prompt." />
      <AgentTerminal built={built} elements={elements} />
      <div style={{ position: "absolute", left: stage.x, top: stage.y, width: stage.w, height: stage.h,
        scale: interpolate(seconds, [0, 11], [0.97, 1.025], clamp) }}>
        <AbsoluteFill style={{ opacity: interpolate(p, [0.44, 0.50], [0, 1], clamp) }}>
          <BimView p={p} W={stage.w} H={stage.h} />
        </AbsoluteFill>
        <div style={{
          position: "absolute", left: fit.left, top: fit.top, width: 400 * fit.k, height: 260 * fit.k,
          opacity: 1 - interpolate(p, [0.46, 0.515], [0, 1], clamp),
        }}>
          <PlanSvg draw={1} marks={marks} fixed={seconds > 5.1} style={{ width: "100%", height: "100%" }}>
            <PlanDetails draw={1} />
          </PlanSvg>
        </div>
      </div>
    </AbsoluteFill>
  );
};
