import type React from "react";
import { mountBim } from "@landing/bim3d";
import { mountStory, type StoryState } from "@landing/story";
import { FLOORS, mountTower, type View } from "@landing/tower";
import { SCALES, ramp, temp } from "@landing/twin";
import { useScene } from "./useScene";

const fill: React.CSSProperties = { position: "absolute", inset: 0, width: "100%", height: "100%" };

// Plan-to-BIM rebuild (landing section 02). p uses the landing's schedule: .44 plan view → 1 five storeys + roof.
// The plan map frames the model exactly where PlanSvg draws the sheet, so the 2D → 3D handover has no jump.
export const planFit = (W: number, H: number, pad = 0.92) => {
  const k = Math.min(W / 400, H / 260) * pad;
  return { W, H, k, cx: W / 2, cy: (H - 260 * k) / 2 + 134 * k, left: (W - 400 * k) / 2, top: (H - 260 * k) / 2 };
};
export const BimView = ({ p, W, H }: { readonly p: number; readonly W: number; readonly H: number }) => {
  const ref = useScene((c) => mountBim(c, () => planFit(W, H)), (s) => s.update(p), [p, W, H]);
  return <canvas ref={ref} width={W} height={H} style={fill} />;
};

// Baiterek hero (landing story.ts): build 0–.47, findings .5–.58, fixes .64–.8.
export const StoryView = ({ p, spin = 0, onState }: { readonly p: number; readonly spin?: number; readonly onState: (s: StoryState) => void }) => {
  const ref = useScene((c) => mountStory(c, onState), (s) => s.render(p, spin), [p, spin]);
  return <canvas ref={ref} style={fill} />;
};

// Digital twin tower (landing tower.ts, x-ray look), tinted by the twin's synthetic temperature data.
type TwinProps = { readonly angle: number; readonly lift: number; readonly floors: number; readonly hour: number; readonly scan: number | null; readonly selected: number; readonly view: View };
export const TwinView = ({ angle, lift, floors, hour, scan, selected, view }: TwinProps) => {
  const ref = useScene((c) => mountTower(c, "xray", () => view), (t) => {
    t.setFloors(floors);
    for (let f = 0; f < FLOORS; f++) t.tint(f, f === selected ? 0xECEAE4 : ramp(SCALES.temp, (temp(f, hour) - 18) / 8));
    t.scan(scan);
    t.render(angle, lift);
  }, [angle, lift, floors, hour, scan, selected]);
  return <canvas ref={ref} style={fill} />;
};
