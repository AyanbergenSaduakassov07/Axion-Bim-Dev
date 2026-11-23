// One floor plan drives both the 2D drawing and the 3D model, so they always show the same building.
// Plan units: 1 = 75 mm. Building spans x 40..360, y 44..224 (24 000 × 13 500 mm).
export const MM = 75;
type Opening = [at: number, len: number, kind: 'd' | 'w'];
export type Wall = [x1: number, y1: number, x2: number, y2: number, t: number, open: Opening[]];
const EXT = 6, INT = 3, CORE = 5;

// Walls run left-to-right or top-to-bottom; openings are offsets along the wall.
export const WALLS: Wall[] = [
  [40, 44, 360, 44, EXT, [[14, 42, 'w'], [138, 44, 'w'], [210, 40, 'w'], [275, 30, 'w']]],
  [40, 224, 360, 224, EXT, [[16, 40, 'w'], [218, 30, 'w'], [264, 44, 'w']]],
  [40, 44, 40, 224, EXT, [[16, 40, 'w'], [121, 35, 'w']]],
  [360, 44, 360, 224, EXT, [[21, 35, 'w'], [116, 45, 'w']]],
  [40, 120, 360, 120, INT, [[80, 18, 'd'], [160, 18, 'd'], [220, 18, 'd'], [280, 18, 'd']]],
  [40, 144, 360, 144, INT, [[40, 18, 'd'], [92, 16, 'd'], [140, 20, 'd'], [186, 18, 'd'], [230, 18, 'd']]],
  [150, 44, 150, 120, INT, []], [230, 44, 230, 120, INT, []], [300, 44, 300, 120, INT, []],
  [120, 144, 120, 224, INT, []], [160, 144, 160, 224, CORE, []], [220, 144, 220, 224, CORE, []], [250, 144, 250, 224, INT, []],
];
export const AX_X = [40, 104, 168, 232, 296, 360], AX_Y = [44, 120, 224];
export const COLS = AX_X.flatMap(x => AX_Y.map(y => [x, y] as const));
// [x, y, w, h, name index, label x, label y]; names come from the page so they translate
export const ROOMS: number[][] = [
  [40, 44, 110, 76, 0, 46, 104], [150, 44, 80, 76, 1, 156, 104], [230, 44, 70, 76, 1, 236, 104], [300, 44, 60, 76, 2, 306, 104],
  [40, 144, 80, 80, 1, 46, 210], [120, 144, 40, 80, 3, 123, 190], [250, 144, 110, 80, 4, 256, 210],
];
// [x, y, w, d, height]
export const FURN: number[][] = [
  [56, 56, 50, 16, 6], [70, 82, 22, 14, 4], [104, 84, 32, 20, 7], [172, 56, 36, 46, 5], [248, 56, 34, 46, 5],
  [304, 48, 52, 10, 9], [346, 58, 10, 50, 9], [82, 166, 34, 46, 5], [123, 170, 10, 14, 8], [140, 204, 18, 18, 1],
  [262, 184, 40, 14, 7], [310, 184, 40, 14, 7], [292, 156, 50, 18, 7],
];
export const STAIR = { x: 164, y: 150, w: 24, gap: 4, steps: 10, run: 6.4 };
export const LIFT = [222, 150, 26, 40];
export const FH = 40, SLAB = 3, SILL = 12, HEAD = 28, FLOORS = 5;

// Solid stretches of a wall as [from, to] offsets; ends overhang by t/2 so corners close.
export function solids([x1, y1, x2, y2, t, open]: Wall): [number, number][] {
  const len = x2 - x1 + y2 - y1, out: [number, number][] = [];
  let a = -t / 2;
  for (const [at, l] of [...open].sort((p, q) => p[0] - q[0])) { out.push([a, at]); a = at + l; }
  out.push([a, len + t / 2]);
  return out;
}
// Plan rect [x, y, w, h] of a wall stretch.
export function rect([x1, y1, x2, , t]: Wall, a0: number, a1: number): [number, number, number, number] {
  return x1 !== x2 ? [x1 + a0, y1 - t / 2, a1 - a0, t] : [x1 - t / 2, y1 + a0, t, a1 - a0];
}

const kinds = (k: 'd' | 'w') => WALLS.reduce((n, w) => n + w[5].filter(o => o[2] === k).length, 0);
export const PER_FLOOR: [string, number][] = [
  ['IfcWall', WALLS.length], ['IfcWindow', kinds('w')], ['IfcDoor', kinds('d')], ['IfcColumn', COLS.length],
  ['IfcSlab', 1], ['IfcStair', 1], ['IfcFurniture', FURN.length],
];

const smooth = (v: number) => { const x = Math.min(1, Math.max(0, v)); return x * x * (3 - 2 * x); };
// Scroll schedule (p in 0..1) for the rebuild: tilt from plan view, raise walls, fill, stack storeys, roof.
export const phase = (p: number) => ({
  tilt: smooth((p - .5) / .16),
  spin: smooth((p - .72) / .28),
  fill: smooth((p - .64) / .08),
  zoom: smooth((p - .7) / .22),
  floors: Array.from({ length: FLOORS }, (_, k) => k ? smooth((p - .7 - k * .045) / .05) : smooth((p - .52) / .14)),
  roof: smooth((p - .94) / .04),
});

if (import.meta.env?.DEV) {
  // shortcut: dev-only self-check of the wall splitter, move to a test file if the plan grows
  const s = solids([0, 0, 100, 0, 4, [[20, 10, 'w']]]);
  console.assert(s[0][0] === -2 && s[0][1] === 20 && s[1][0] === 30 && s[1][1] === 102, 'solids()', s);
}
