import timelines from "./timeline.json";
import narration from "./vo.json";

export const FPS = 30;
export const VOICE = "Sadaltager";
export const FINDING_TIMES = [0.62, 2.05, 3.56, 6.08] as const;
export const TOOL_TIMES = [2.98, 4.65, 6.15] as const;
export const KEY_TIMES = [0.57, 0.71, 0.92, 1.03, 1.21, 1.49, 1.76, 1.9, 2.11, 2.27] as const;

export type CutId = "Launch" | "Launch30" | "Launch15";
export type SceneName = "hook" | "audit" | "agent" | "proof" | "twin" | "montage" | "end";

type Placement = { readonly id: string; readonly at: number; readonly rate?: number };
type Shot = { readonly scene: SceneName; readonly at: number; readonly wipe?: "line" | "scan" };
type Cut = {
  readonly id: CutId;
  readonly seconds: number;
  readonly width: number;
  readonly height: number;
  readonly shots: readonly Shot[];
  readonly voices?: readonly Placement[];
};

export const CUTS = timelines as readonly Cut[];
export const toFrame = (seconds: number): number => Math.round(seconds * FPS);

export function getShots(cut: Cut) {
  return cut.shots.map((shot, i) => ({
    ...shot,
    from: toFrame(shot.at),
    duration: toFrame(cut.shots[i + 1]?.at ?? cut.seconds) - toFrame(shot.at),
  }));
}

const masterShots = getShots(CUTS[0]);
export const sceneFrames = Object.fromEntries(masterShots.map((shot) => [shot.scene, shot.duration])) as Record<SceneName, number>;

export function getCues(cut: Cut) {
  return (cut.voices ?? narration).map(({ id, at, rate = 1 }: Placement) => {
    const line = narration.find((cue) => cue.id === id);
    if (!line) throw new Error(`Missing narration cue ${id}`);
    return { ...line, at: toFrame(at), frames: Math.ceil(line.dur / rate * FPS), rate };
  });
}

const sceneSfx = {
  audit: FINDING_TIMES.map((time) => ({ time, name: "tick", gain: 0.24 })),
  agent: [
    ...KEY_TIMES.map((time, index) => ({ time, name: "key", gain: 0.10 + (index % 3) * 0.018 })),
    ...TOOL_TIMES.map((time) => ({ time, name: "tick", gain: 0.22 })),
  ],
  end: [{ time: 0.83, name: "logo", gain: 0.48 }],
} as const;

export function getSfx(cut: Cut) {
  return getShots(cut).flatMap(({ scene, from, duration, wipe }) => {
    const hits = scene in sceneSfx ? sceneSfx[scene as keyof typeof sceneSfx] : [];
    const timed = hits.map(({ time, name, gain }) => ({
      name, gain, at: from + Math.round(toFrame(time) * duration / sceneFrames[scene]),
    }));
    if (wipe) timed.push({ name: "whoosh", gain: 0.39, at: Math.max(0, from - 3) });
    if (scene === "end") timed.push({ name: "rise", gain: 0.36, at: from - toFrame(1.18) });
    return timed;
  });
}

export function musicVolume(frame: number, cues: ReturnType<typeof getCues>): number {
  const duck = Math.max(0, ...cues.map((cue) => Math.max(0, Math.min(1,
    (frame - cue.at + 5) / 5, (cue.at + cue.frames + 8 - frame) / 8))));
  return 0.39 - duck * 0.235;
}
