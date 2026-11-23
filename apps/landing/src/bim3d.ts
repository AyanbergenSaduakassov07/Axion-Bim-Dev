import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { COLS, FH, FLOORS, FURN, HEAD, LIFT, SILL, SLAB, STAIR, WALLS, phase, rect, solids } from './floorplan';

// The audited plan rebuilt as a real model: same walls, openings, columns, stair and furniture as the 2D sheet.
const CX = 200, CZ = 134, TILT = 56 * Math.PI / 180;
type R = [number, number, number, number];
export type PlanMap = () => { W: number; H: number; k: number; cx: number; cy: number };

const box = ([x, z, w, d]: R, y0: number, y1: number) =>
  new THREE.BoxGeometry(w, y1 - y0, d).translate(x + w / 2 - CX, (y0 + y1) / 2, z + d / 2 - CZ);
const pane = ([x, z, w, d]: R): R => (w > d ? [x, z + d / 2 - .5, w, 1] : [x + w / 2 - .5, z, 1, d]);

function floorParts() {
  const p = { wall: [], glass: [], col: [], furn: [], slab: [], dark: [] } as Record<string, THREE.BufferGeometry[]>;
  for (const w of WALLS) {
    for (const [a, b] of solids(w)) p.wall.push(box(rect(w, a, b), SLAB, FH));
    for (const [at, len, kind] of w[5]) {
      const r = rect(w, at, at + len);
      p.wall.push(box(r, SLAB + HEAD, FH));
      if (kind === 'w') { p.wall.push(box(r, SLAB, SLAB + SILL)); p.glass.push(box(pane(r), SLAB + SILL, SLAB + HEAD)); }
    }
  }
  COLS.forEach(([x, y]) => p.col.push(box([x - 4, y - 4, 8, 8], SLAB, FH)));
  FURN.forEach(([x, y, w, d, h]) => p.furn.push(box([x, y, w, d], SLAB, SLAB + h)));
  p.slab.push(box([37, 41, 326, 186], 0, SLAB));
  const { x, y, w, gap, steps, run } = STAIR, rise = (FH - SLAB) / (steps * 2);
  for (let k = 0; k < steps; k++) {
    p.slab.push(box([x, y + steps * run - run * (k + 1), w, run], SLAB, SLAB + (k + 1) * rise));
    p.slab.push(box([x + w + gap, y + run * k, w, run], SLAB, SLAB + (steps + k + 1) * rise));
  }
  p.slab.push(box([x, 146, w * 2 + gap, 4], SLAB, SLAB + steps * rise));
  p.dark.push(box(LIFT as R, SLAB, FH));
  return p;
}

export function mountBim(canvas: HTMLCanvasElement, map: PlanMap) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene(), world = new THREE.Group();
  scene.add(world, new THREE.HemisphereLight(0xffffff, 0xB8B2A6, 1.7));
  const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 4000);
  cam.position.set(0, 1500, 0); cam.up.set(0, 0, -1); cam.lookAt(0, 0, 0);
  const sun = new THREE.DirectionalLight(0xffffff, 1.9);
  sun.position.set(-170, 320, 230); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -380, right: 380, top: 380, bottom: -380, far: 1400 });
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1800, 1800).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: .16 }));
  ground.receiveShadow = true;
  world.add(sun, sun.target, ground);

  const mat = {
    wall: new THREE.MeshStandardMaterial({ color: 0xF4F2EC, roughness: .9 }),
    col: new THREE.MeshStandardMaterial({ color: 0xBDB9AE, roughness: .9 }),
    slab: new THREE.MeshStandardMaterial({ color: 0xDAD6CC, roughness: .9 }),
    dark: new THREE.MeshStandardMaterial({ color: 0x2A2E2B, roughness: .5 }),
    glass: new THREE.MeshStandardMaterial({ color: 0x8FB9C2, roughness: .1, metalness: .2, transparent: true, opacity: 0 }),
    furn: new THREE.MeshStandardMaterial({ color: 0xCFC8BA, roughness: .9, transparent: true, opacity: 0 }),
  };
  const edgeMat = new THREE.LineBasicMaterial({ color: 0x0F1110, transparent: true, opacity: .6 });
  const proto = new THREE.Group();
  for (const [name, geos] of Object.entries(floorParts())) {
    const g = mergeGeometries(geos);
    const mesh = new THREE.Mesh(g, mat[name as keyof typeof mat]);
    mesh.castShadow = mesh.receiveShadow = true;
    proto.add(mesh);
    if (name !== 'glass') proto.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 20), edgeMat));
  }
  const floors = Array.from({ length: FLOORS }, (_, k) => { const f = k ? proto.clone() : proto; f.position.y = k * FH; world.add(f); return f; });
  const roof = new THREE.Group();
  const roofGeo = mergeGeometries([[37, 41, 326, 186], [37, 41, 326, 3], [37, 224, 326, 3], [37, 41, 3, 186], [360, 41, 3, 186]]
    .map((r, i) => box(r as R, i ? SLAB : 0, i ? SLAB + 7 : SLAB)).concat(box([170, 90, 60, 24], SLAB, SLAB + 12)));
  const roofMesh = new THREE.Mesh(roofGeo, mat.slab);
  roofMesh.castShadow = true;
  roof.add(roofMesh, new THREE.LineSegments(new THREE.EdgesGeometry(roofGeo, 20), edgeMat));
  roof.position.y = FLOORS * FH;
  world.add(roof);

  let last = 0;
  function update(p: number) {
    last = p;
    const s = phase(p);
    floors.forEach((f, k) => { f.visible = k === 0 || s.floors[k] > .001; f.scale.y = Math.max(s.floors[k], .002); });
    roof.visible = s.roof > .001; roof.scale.y = Math.max(s.roof, .002);
    mat.glass.opacity = .55 * s.fill; mat.furn.opacity = s.fill;
    const phi = s.tilt * TILT;
    world.rotation.set(-phi, -(s.tilt * .55 + s.spin * .5), 0);
    const height = FH * s.floors.reduce((a, b) => a + b, 0) + 10 * s.roof;
    const { W, H, k, cx, cy } = map();
    if (!W || !H) return;
    const pan = height * Math.sin(phi) * .5;
    renderer.setSize(W, H, false);
    Object.assign(cam, { left: -cx / k, right: (W - cx) / k, top: cy / k + pan, bottom: -(H - cy) / k + pan, zoom: 1 - .3 * s.zoom });
    cam.updateProjectionMatrix();
    renderer.render(scene, cam);
  }
  new ResizeObserver(() => update(last)).observe(canvas);
  return { update };
}
