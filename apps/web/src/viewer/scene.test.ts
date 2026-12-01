import assert from "node:assert/strict";
import test from "node:test";
import { Box3, PerspectiveCamera, Quaternion, Vector3 } from "three";
import { elementKey, fitBounds, navBounds, sectionPlanes, walkStride } from "./scene.ts";

test("element identity keeps a shared GlobalId distinct across revisions", () => {
  const a = { revisionId: 10, globalId: "shared" };
  const b = { revisionId: 11, globalId: "shared" };
  assert.equal(new Map([[elementKey(a), "A"], [elementKey(b), "B"]]).size, 2);
  assert.equal(elementKey({ ...a }), elementKey(a));
  assert.notEqual(elementKey(a), elementKey({ ...a, globalId: "other" }));
});

test("the six section planes keep the specified interval on every world axis", () => {
  const extent = new Box3(new Vector3(-10, 100, 20), new Vector3(30, 120, 60));
  const planes = sectionPlanes(extent, { min: [25, 10, 20], max: [75, 90, 80] });
  assert.equal(planes.length, 6);
  const inside = (xyz: number[]) => planes.every((plane) => plane.distanceToPoint(new Vector3(...xyz)) >= 0);

  assert.ok(inside([0, 102, 28]));
  assert.ok(inside([20, 118, 52]));
  for (const xyz of [[-0.1, 110, 40], [20.1, 110, 40], [10, 101, 40], [10, 119, 40], [10, 110, 27], [10, 110, 53]]) {
    assert.equal(inside(xyz), false, String(xyz));
  }
});

test("fit frames all corners of a long corridor in portrait after a local focus", () => {
  const corridor = new Box3(new Vector3(400_000, -25, -2_000), new Vector3(428_000, 35, 0));
  const local = new Box3(new Vector3(400_000, 0, -10), new Vector3(400_000.1, 0.1, -9.9));
  const camera = new PerspectiveCamera(50, 0.36, 0.1, 1_000);
  camera.position.set(5, 3, 7);
  camera.lookAt(0, 0, 0);

  const applyFit = (box: Box3, rotation: Quaternion) => {
    const fit = fitBounds(box, rotation, camera.fov, camera.aspect, corridor);
    camera.near = fit.near;
    camera.far = fit.far;
    camera.position.copy(fit.position);
    camera.lookAt(fit.target);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    assert.ok(camera.near > 0 && camera.far > camera.near);
    for (const x of [box.min.x, box.max.x]) {
      for (const y of [box.min.y, box.max.y]) {
        for (const z of [box.min.z, box.max.z]) {
          const p = new Vector3(x, y, z).project(camera);
          assert.ok(Math.abs(p.x) < 1 && Math.abs(p.y) < 1 && Math.abs(p.z) < 1, p.toArray().join(", "));
        }
      }
    }
  };

  applyFit(local, camera.quaternion);
  assert.ok(camera.position.distanceTo(local.getCenter(new Vector3())) < 3);
  assert.ok(camera.far > 28_000);
  applyFit(corridor, camera.quaternion);
  assert.ok(camera.position.distanceTo(corridor.getCenter(new Vector3())) > 10_000);
});

test("walk stride is about one room on a building and capped on long infrastructure", () => {
  const building = new Box3(new Vector3(0, 0, 0), new Vector3(60, 40, 20));
  assert.ok(walkStride(building) > 2 && walkStride(building) < 4);
  assert.equal(walkStride(new Box3(new Vector3(0, 0, 0), new Vector3(28_000, 50, 30))), 10);
  assert.equal(walkStride(new Box3(new Vector3(0, 0, 0), new Vector3(1, 1, 1))), 1);
  assert.equal(walkStride(new Box3()), 1);
});

test("navigation bounds leave room around the scene but stop one stride below its floor", () => {
  const building = new Box3(new Vector3(0, -5, 0), new Vector3(60, 40, 20));
  const nav = navBounds(building);
  assert.ok(nav.containsBox(building));
  assert.equal(nav.min.y, -5 - walkStride(building));
  assert.ok(nav.max.x > 90 && nav.min.x < -30);
  assert.ok(navBounds(new Box3()).isEmpty());
});
