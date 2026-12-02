import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  Maximize,
  Move3d,
  RotateCcw,
  RotateCw,
  ZoomIn,
  ZoomOut,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { useT } from "../i18n";
import { MeasureControls } from "./MeasureControls";
import { SectionControls } from "./SectionControls";
import type { Extent } from "./scene";
import type { Viewer } from "./viewer";

const ORBIT_STEP = 15; // degrees per click
const TILT_STEP = 10;
const ZOOM_STEP = 1.25;
const PAN_STEP = 0.15; // fraction of the camera distance
const WALK = 1; // walk steps per press

type Action = { label: string; key: string; icon: LucideIcon; run: (v: Viewer) => Promise<void> };

const ZOOM: Action[] = [
  { label: "Zoom in", key: "+", icon: ZoomIn, run: (v) => v.zoom(ZOOM_STEP) },
  { label: "Zoom out", key: "-", icon: ZoomOut, run: (v) => v.zoom(1 / ZOOM_STEP) },
  { label: "Fit model", key: "F", icon: Maximize, run: (v) => v.fitAll() },
];
const ORBIT: Action[] = [
  { label: "Tilt up", key: "↑", icon: ChevronUp, run: (v) => v.orbit(0, -TILT_STEP) },
  { label: "Rotate left", key: "←", icon: RotateCcw, run: (v) => v.orbit(ORBIT_STEP, 0) },
  { label: "Rotate right", key: "→", icon: RotateCw, run: (v) => v.orbit(-ORBIT_STEP, 0) },
  { label: "Tilt down", key: "↓", icon: ChevronDown, run: (v) => v.orbit(0, TILT_STEP) },
];
const PAN: Action[] = [
  { label: "Pan up", key: "Shift+↑", icon: ArrowUp, run: (v) => v.pan(0, PAN_STEP) },
  { label: "Pan left", key: "Shift+←", icon: ArrowLeft, run: (v) => v.pan(-PAN_STEP, 0) },
  { label: "Pan right", key: "Shift+→", icon: ArrowRight, run: (v) => v.pan(PAN_STEP, 0) },
  { label: "Pan down", key: "Shift+↓", icon: ArrowDown, run: (v) => v.pan(0, -PAN_STEP) },
];
const WALK_PAD: Action[] = [
  { label: "Walk forward", key: "W", icon: ArrowUp, run: (v) => v.walk(WALK, 0, 0) },
  { label: "Walk left", key: "A", icon: ArrowLeft, run: (v) => v.walk(0, -WALK, 0) },
  { label: "Walk right", key: "D", icon: ArrowRight, run: (v) => v.walk(0, WALK, 0) },
  { label: "Walk back", key: "S", icon: ArrowDown, run: (v) => v.walk(-WALK, 0, 0) },
];
const RISE: Action[] = [
  { label: "Move up", key: "E", icon: ChevronUp, run: (v) => v.walk(0, 0, WALK) },
  { label: "Move down", key: "Q", icon: ChevronDown, run: (v) => v.walk(0, 0, -WALK) },
];

const MOVEMENT = [
  { name: "Orbit", actions: ORBIT },
  { name: "Pan", actions: PAN },
  { name: "Walk", actions: [...WALK_PAD, ...RISE] },
];

const KEYS: Record<string, Action> = {
  "+": ZOOM[0], "=": ZOOM[0], "-": ZOOM[1], f: ZOOM[2], F: ZOOM[2],
  ArrowUp: ORBIT[0], ArrowLeft: ORBIT[1], ArrowRight: ORBIT[2], ArrowDown: ORBIT[3],
  w: WALK_PAD[0], a: WALK_PAD[1], d: WALK_PAD[2], s: WALK_PAD[3], e: RISE[0], q: RISE[1],
  "Shift+ArrowUp": PAN[0], "Shift+ArrowLeft": PAN[1], "Shift+ArrowRight": PAN[2], "Shift+ArrowDown": PAN[3],
}; // prettier-ignore

/** Keyboard navigation for the focused viewport; returns true when the key was handled. */
export function handleViewKey(v: Viewer, e: { key: string; shiftKey: boolean }): boolean {
  const a = KEYS[e.shiftKey && e.key.startsWith("Arrow") ? `Shift+${e.key}` : e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (!a) return false;
  a.run(v).catch((err: Error) => console.warn("[viewer] navigation failed", err));
  return true;
}

function Button({ a, v }: { a: Action; v: Viewer }) {
  const Icon = a.icon;
  const { t } = useT();
  return (
    <button
      type="button"
      title={`${t(a.label)} (${a.key})`}
      aria-label={t(a.label)}
      onClick={() => a.run(v).catch((err: Error) => console.warn("[viewer] navigation failed", err))}
      className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-md text-muted transition-colors hover:bg-panel hover:text-fg"
    >
      <Icon size={16} aria-hidden />
    </button>
  );
}

/** Mouse-first: zoom, fit, measure and section stay visible; the click pads fold behind "Move". */
export function ViewControls({ viewer, extent }: { viewer: Viewer; extent?: Extent | null }) {
  const { t } = useT();
  const [pads, setPads] = useState(false);
  return (
    <div className="pointer-events-auto mx-2 mb-2 flex max-w-[calc(100%-1rem)] flex-col items-center gap-1 self-center">
      <p className="hidden rounded-md bg-raised/90 px-2 py-0.5 text-[11px] text-muted shadow-sm sm:block">{t("Drag to orbit · Right-drag to pan · Scroll to zoom · Double-click to set the pivot")}</p>
      <div
        role="toolbar"
        aria-label={t("3D navigation")}
        className="flex max-w-full flex-wrap items-center justify-center gap-y-1 rounded-lg border border-line bg-raised/95 p-1 shadow [&_button:focus-visible]:outline-2 [&_button:focus-visible]:outline-accent"
      >
        <div className="flex">
          {ZOOM.map((a) => (
            <Button key={a.label} a={a} v={viewer} />
          ))}
        </div>
        <div className="flex border-l border-line pl-1">
          <MeasureControls viewer={viewer} />
          {extent && <SectionControls viewer={viewer} extent={extent} />}
        </div>
        <div className="flex border-l border-line pl-1">
          <button
            type="button"
            aria-expanded={pads}
            title={t("Move with buttons")}
            aria-label={t("Move with buttons")}
            onClick={() => setPads((x) => !x)}
            className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-md text-muted transition-colors hover:bg-panel hover:text-fg aria-expanded:bg-panel aria-expanded:text-accent"
          >
            <Move3d size={16} aria-hidden />
          </button>
        </div>
        {pads &&
          MOVEMENT.map(({ name, actions }) => (
            <div key={name} role="group" aria-label={t(name)} className="flex flex-wrap justify-center border-l border-line px-1">
              {actions.map((a) => <Button key={a.label} a={a} v={viewer} />)}
            </div>
          ))}
      </div>
    </div>
  );
}
