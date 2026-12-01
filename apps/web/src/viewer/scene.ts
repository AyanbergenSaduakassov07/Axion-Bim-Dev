import { Box3, MathUtils, Plane, Quaternion, Vector3 } from "three";

export type ElementRef = { revisionId: number; globalId: string };
export type RevisionFile = { revisionId: number; fileUrl: string; sha: string };
export type Extent = { min: [number, number, number]; max: [number, number, number] };
export const FULL_SECTION: Extent = { min: [0, 0, 0], max: [100, 100, 100] };
export const MIN_ORBIT_DISTANCE = 1;
const FIT_PADDING = 1.2;
const DEPTH_RATIO = 1e5;
const STRIDE_FRACTION = 0.03; // about one room on a building-sized model
const STRIDE_MAX = 10; // long infrastructure would otherwise jump hundreds of metres

/** Closest orbit distance and walking step for this scene. camera-controls moves in fractions of that distance,
 * so a 1 m floor made pinch and pan crawl by centimetres once the camera was inside a building. */
export function walkStride(scene: Box3): number {
  const diagonal = scene.isEmpty() ? 0 : scene.getSize(new Vector3()).length();
  return MathUtils.clamp(diagonal * STRIDE_FRACTION, MIN_ORBIT_DISTANCE, STRIDE_MAX);
}

/** Where the orbit target may go: the scene plus half its size around it, but barely below its lowest point.
 * Pinching toward the cursor carries the target along, so without a limit it ran through the ground or out of
 * the far side into an empty view. */
export function navBounds(scene: Box3): Box3 {
  if (scene.isEmpty()) return new Box3();
  const margin = scene.getSize(new Vector3()).length() * 0.5;
  const out = scene.clone().expandByScalar(margin);
  out.min.y = scene.min.y - walkStride(scene);
  return out;
}

export function elementKey({ revisionId, globalId }: ElementRef): string {
  return `${revisionId}:${globalId}`;
}

export function boxCorners(box: Box3): Vector3[] {
  return [box.min.x, box.max.x].flatMap((x) =>
    [box.min.y, box.max.y].flatMap((y) => [box.min.z, box.max.z].map((z) => new Vector3(x, y, z))),
  );
}

export function fitBounds(box: Box3, rotation: Quaternion, fov: number, aspect: number, scene: Box3) {
  const target = box.getCenter(new Vector3());
  const inverse = rotation.clone().invert();
  const halfHeight = Math.tan(MathUtils.degToRad(fov / 2));
  const halfWidth = halfHeight * aspect;
  const view = boxCorners(box).map((point) => point.sub(target).applyQuaternion(inverse));
  const distance = Math.max(MIN_ORBIT_DISTANCE, ...view.map(({ x, y, z }) =>
    z + Math.max(MIN_ORBIT_DISTANCE * 0.1, FIT_PADDING * Math.abs(x) / halfWidth, FIT_PADDING * Math.abs(y) / halfHeight),
  ));
  const position = new Vector3(0, 0, distance).applyQuaternion(rotation).add(target);
  const closest = distance - Math.max(...view.map(({ z }) => z));
  const farthest = Math.max(...boxCorners(scene).map((p) => p.distanceTo(position)));
  const far = Math.max(100, farthest * FIT_PADDING);
  const near = Math.min(far / DEPTH_RATIO, closest / 2);
  return { position, target, distance, near, far };
}

export function sectionBounds(extent: Box3, percent: Extent): Box3 {
  const size = extent.getSize(new Vector3());
  const face = (values: Extent["min"]) => new Vector3(...values).multiplyScalar(0.01).multiply(size).add(extent.min);
  return new Box3(face(percent.min), face(percent.max));
}

export function sectionPlanes(extent: Box3, percent: Extent): Plane[] {
  const { min, max } = sectionBounds(extent, percent);
  return ([0, 1, 2] as const).flatMap((axis) => [
    new Plane(new Vector3().setComponent(axis, 1), -min.getComponent(axis)),
    new Plane(new Vector3().setComponent(axis, -1), max.getComponent(axis)),
  ]);
}
