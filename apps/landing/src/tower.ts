import * as THREE from 'three';

// Procedural twisting high-rise shared by the agent demo (built floor by floor) and the twin (x-ray + live data).
export const FLOORS = 36;
const H = 3.6, R = 14, TWIST = .045, TAPER = .22, SIDES = 64, MULL = 28, SLAB = .4;
const TOP = FLOORS * H;

export type Look = 'solid' | 'xray';
export type View = { dist: number; shiftX: number; shiftY: number; fov?: number };
export type Layer = 'glass' | 'frame' | 'core' | 'site';

const squircle = (t: number, s: number): [number, number] => {
  const c = Math.cos(t), n = Math.sin(t);
  return [Math.sign(c) * Math.sqrt(Math.abs(c)) * s, Math.sign(n) * Math.sqrt(Math.abs(n)) * s];
};
const scaleAt = (i: number) => 1 - TAPER * (i / FLOORS) ** 1.5;
const angleAt = (i: number) => i * TWIST;

function slabGeo(radius: number, depth: number) {
  const shape = new THREE.Shape();
  for (let s = 0; s <= SIDES; s++) {
    const [x, z] = squircle((s / SIDES) * Math.PI * 2, radius);
    if (s) shape.lineTo(x, z); else shape.moveTo(x, z);
  }
  const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: false, curveSegments: 1 });
  g.rotateX(Math.PI / 2); // extrude down along -y, then lift so the base sits at y=0
  g.translate(0, depth, 0);
  return g;
}

// Facade point on floor i (fractional floors allowed) at parameter t around the plan.
function facade(i: number, t: number, y: number, out = new THREE.Vector3()) {
  const k = scaleAt(i), a = angleAt(i);
  const [x, z] = squircle(t, R * k);
  return out.set(x * Math.cos(a) - z * Math.sin(a), y, x * Math.sin(a) + z * Math.cos(a));
}

// One merged line set ordered by floor, so drawRange reveals floors bottom-up.
const PER_FLOOR = SIDES * 2 + MULL * 2;
function linesGeo() {
  const pos: number[] = [];
  const v = new THREE.Vector3(), w = new THREE.Vector3();
  for (let i = 0; i < FLOORS; i++) {
    const y = i * H + SLAB;
    for (let s = 0; s < SIDES; s++) {
      facade(i, (s / SIDES) * Math.PI * 2, y, v); facade(i, ((s + 1) / SIDES) * Math.PI * 2, y, w);
      pos.push(v.x, v.y, v.z, w.x, w.y, w.z);
    }
    for (let m = 0; m < MULL; m++) {
      const t = (m / MULL) * Math.PI * 2;
      facade(i, t, y, v); facade(i + 1, t, (i + 1) * H, w); // follows the twist into the next floor
      pos.push(v.x, v.y, v.z, w.x, w.y, w.z);
    }
  }
  return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
}

export function mountTower(canvas: HTMLCanvasElement, look: Look, view: () => View) {
  const xray = look === 'xray';
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: devicePixelRatio < 2, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x0F1110, 260, 620);
  const camera = new THREE.PerspectiveCamera(28, 1, 1, 1200);
  scene.add(new THREE.HemisphereLight(0xF2EEE6, 0x0F1110, xray ? .8 : 1.5));
  const sun = new THREE.DirectionalLight(0xffffff, xray ? 1 : 2);
  sun.position.set(60, 120, 40);
  scene.add(sun);
  const grid = new THREE.GridHelper(260, 52, 0x3A3E3A, 0x1C1F1D);
  (grid.material as THREE.Material).transparent = true;
  (grid.material as THREE.Material).opacity = .55;
  scene.add(grid);
  const plot = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(64, 48).rotateX(-Math.PI / 2)),
    new THREE.LineDashedMaterial({ color: 0xFF5B1F, dashSize: 2, gapSize: 1.5 }));
  plot.computeLineDistances();
  plot.position.y = .05;
  scene.add(plot);

  const slabMat = new THREE.MeshStandardMaterial(xray
    ? { color: 0x1A1F1C, transparent: true, opacity: .55, roughness: .9 }
    : { color: 0xE4E1D9, roughness: .7, metalness: .05 });
  const glassMat = new THREE.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: xray ? .3 : .88,
    roughness: .12, metalness: xray ? 0 : .25, depthWrite: !xray });
  const slabs = new THREE.InstancedMesh(slabGeo(R + .5, SLAB), slabMat, FLOORS);
  const glass = new THREE.InstancedMesh(slabGeo(R - .15, H - SLAB), glassMat, FLOORS);
  const base = new THREE.Color(xray ? 0x2C3530 : 0x8FA3A8);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
  for (let i = 0; i < FLOORS; i++) {
    const k = scaleAt(i);
    q.setFromAxisAngle(up, -angleAt(i));
    slabs.setMatrixAt(i, m.compose(new THREE.Vector3(0, i * H, 0), q, new THREE.Vector3(k, 1, k)));
    glass.setMatrixAt(i, m.compose(new THREE.Vector3(0, i * H + SLAB, 0), q, new THREE.Vector3(k, 1, k)));
    glass.setColorAt(i, base);
  }
  scene.add(slabs, glass);
  const lines = new THREE.LineSegments(linesGeo(), new THREE.LineBasicMaterial({
    color: xray ? 0x9BD15A : 0x2A2E2B, transparent: true, opacity: xray ? .5 : .45 }));
  scene.add(lines);
  const core = new THREE.Mesh(new THREE.BoxGeometry(9, 1, 9).translate(0, .5, 0),
    new THREE.MeshStandardMaterial({ color: xray ? 0x9BD15A : 0x8A8C86, transparent: xray, opacity: xray ? .12 : 1 }));
  scene.add(core);
  const spire = new THREE.Mesh(new THREE.CylinderGeometry(.25, .7, 18, 8).translate(0, TOP + 9, 0), slabMat);
  scene.add(spire);
  const scanRing = new THREE.Mesh(new THREE.RingGeometry(R * .2, R * 1.7, 64).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: 0x9BD15A, transparent: true, opacity: .12, side: THREE.DoubleSide, depthWrite: false }));
  scanRing.visible = false;
  scene.add(scanRing);

  const resize = () => {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    const v = view();
    renderer.setSize(w, h, false);
    camera.fov = v.fov ?? 28;
    camera.aspect = w / h;
    camera.setViewOffset(w, h, -w * v.shiftX, h * v.shiftY, w, h);
    camera.updateProjectionMatrix();
  };
  // setSize clears the drawing buffer, so repaint the last frame after a resize
  let last: [number, number, number] | null = null;
  new ResizeObserver(() => { resize(); if (last) api.render(...last); }).observe(canvas);
  resize();

  const tmp = new THREE.Vector3(), centre = new THREE.Vector3(), col = new THREE.Color();
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  const layers: Record<Layer, THREE.Object3D[]> = { glass: [glass], frame: [lines, slabs], core: [core], site: [grid, plot] };
  let floors = FLOORS;
  const api = {
    setFloors(n: number) {
      floors = Math.max(0, Math.min(FLOORS, n));
      const whole = Math.floor(floors);
      slabs.count = glass.count = Math.ceil(floors);
      lines.geometry.setDrawRange(0, whole * PER_FLOOR);
      core.scale.y = Math.max(floors * H, .001);
      spire.visible = floors >= FLOORS;
    },
    tint(i: number, hex: number | null) { glass.setColorAt(i, hex === null ? base : col.setHex(hex)); glass.instanceColor!.needsUpdate = true; },
    scan(y01: number | null) { scanRing.visible = y01 !== null; if (y01 !== null) scanRing.position.y = y01 * TOP; },
    show(layer: Layer, on: boolean) { layers[layer].forEach(o => { o.visible = on; }); },
    // Floor index under a css px point, or -1. Raycasts ignore visibility, so picking works with glazing off.
    pick(x: number, y: number) {
      ndc.set(x / canvas.clientWidth * 2 - 1, 1 - y / canvas.clientHeight * 2);
      ray.setFromCamera(ndc, camera);
      return ray.intersectObject(glass)[0]?.instanceId ?? -1;
    },
    render(angle: number, lift = 0, zoom = 1) {
      last = [angle, lift, zoom];
      const v = view(), d = v.dist * zoom;
      camera.position.set(Math.sin(angle) * d, TOP * .42 + 40 + lift, Math.cos(angle) * d);
      camera.lookAt(0, TOP * .46, 0);
      renderer.render(scene, camera);
    },
    // Screen position (css px) of a facade point; front=false when the point faces away from the camera.
    anchor(floor: number, t: number) {
      const p = facade(floor, t, floor * H + H / 2, tmp);
      centre.set(0, p.y, 0);
      const front = p.distanceTo(camera.position) < centre.distanceTo(camera.position);
      p.project(camera);
      return { x: (p.x + 1) / 2 * canvas.clientWidth, y: (1 - p.y) / 2 * canvas.clientHeight, front };
    },
  };
  api.setFloors(FLOORS);
  return api;
}
export type Tower = ReturnType<typeof mountTower>;
