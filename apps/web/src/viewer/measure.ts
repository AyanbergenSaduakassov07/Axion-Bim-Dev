export type Point = readonly [number, number, number];
export type Measurement = { distance: number; horizontal: number; vertical: number };

/** Scene points are metres with Y up (web-ifc turns IFC Z-up into Y-up), so vertical is the scene Y delta. */
export function measure(a: Point, b: Point): Measurement {
  const [dx, dy, dz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  return { distance: Math.hypot(dx, dy, dz), horizontal: Math.hypot(dx, dz), vertical: Math.abs(dy) };
}
