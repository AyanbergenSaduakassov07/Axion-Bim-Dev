import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

// Hero: Baiterek (Astana), rebuilt from public dimensions: 105 m to the top, 22 m gold sphere, deck at +97 m.
// p in [0,1] drives the build, the audit and the fix; spin adds idle orbit.
export const TOP = 105, SPHERE_R = 11, SPHERE_Y = TOP - SPHERE_R, DECK = 97;
const BRANCHES = 40, SEG_Y = [0, 22, 44, 64, 82, 100], TUBE = .3, TWIST = .32;
const FLAGGED = 11, BURIED = .47; // piles and cap hide once the plaza covers them
const MHI_FROM = 81.1, MHI_TO = 96.9;
export const LEVELS = [0, 22, 44, 64, 82, 97, 105];
// Revit-style sequence: p at which each modelling command starts (labels live in the page so they translate)
export const CMD_AT = [0, .03, .08, .1, .13, .3, .35, .38, .41, .44, .5, .64, .8];
// trunk radius profile [y, r]: flared roots, slender trunk, cup that cradles the sphere
const PROFILE: [number, number][] = [[0, 8], [6, 5.8], [20, 4.3], [60, 4.3], [74, 5.8], [84, 10.4], [93, 13.4], [100, 12.6], [104, 10.8]];

// grow: 'all' scales from the pivot, 'y' extrudes along y, 'fade' fades opacity (levels and grids)
type El = { obj: THREE.Object3D; t: number; flag: number; grow: 'all' | 'y' | 'fade'; until?: number };

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };
function radius(y: number) {
  const i = Math.max(0, PROFILE.findIndex(([py]) => py > y) - 1), [y0, r0] = PROFILE[i], [y1, r1] = PROFILE[Math.min(i + 1, PROFILE.length - 1)];
  return y1 === y0 ? r0 : r0 + (r1 - r0) * smooth((y - y0) / (y1 - y0));
}
const branchAt = (b: number, y: number) => {
  const a = (b / BRANCHES) * Math.PI * 2 + TWIST * (y / 100), r = radius(y);
  return new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r);
};
const V0 = new THREE.Vector3();

function buildModel(scene: THREE.Scene) {
  const steel = new THREE.MeshStandardMaterial({ color: 0xF3F1EB, roughness: .32, metalness: .15 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0x9C988E, roughness: .95 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x55534D, roughness: .9 });
  const stone = new THREE.MeshStandardMaterial({ color: 0x8C8880, roughness: .9 });
  const glass = new THREE.MeshPhysicalMaterial({ color: 0x1E2A2C, roughness: .08, metalness: .6, clearcoat: 1 });
  const gold = new THREE.MeshPhysicalMaterial({ color: 0xE9B44C, metalness: 1, roughness: .16, clearcoat: 1, clearcoatRoughness: .1, emissive: 0x3A2208, emissiveIntensity: .35 });
  const lineMat = new THREE.LineDashedMaterial({ color: 0xECEAE4, transparent: true, opacity: 0, dashSize: 1.6, gapSize: 1 });
  const els: El[] = [];
  const add = (obj: THREE.Object3D, at: THREE.Vector3, t: number, grow: El['grow'] = 'all') => {
    obj.position.copy(at);
    obj.visible = false;
    if (obj instanceof THREE.Mesh) obj.castShadow = obj.receiveShadow = true;
    scene.add(obj);
    const el: El = { obj, t, flag: -1, grow };
    els.push(el);
    return el;
  };
  const mesh = (geo: THREE.BufferGeometry, mat: THREE.Material) => new THREE.Mesh(geo, mat);
  // 1 levels and radial grids, dashed like a Revit view
  const circle = (r: number, y: number) => new THREE.EllipseCurve(0, 0, r, r).getPoints(96).map(p => new THREE.Vector3(p.x, y, p.y));
  const lvl: THREE.Vector3[] = [];
  for (const y of LEVELS) { const c = circle(radius(y) + 6, y); c.forEach((p, k) => k && lvl.push(c[k - 1], p)); }
  for (let k = 0; k < 12; k++) { const a = k / 12 * Math.PI * 2; lvl.push(new THREE.Vector3(Math.cos(a) * 6, .05, Math.sin(a) * 6), new THREE.Vector3(Math.cos(a) * 44, .05, Math.sin(a) * 44)); }
  circle(30, .05).forEach((p, k, c) => k && lvl.push(c[k - 1], p));
  const lines = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(lvl), lineMat);
  lines.computeLineDistances();
  add(lines, V0, 0, 'fade');
  // 2 bored piles extend downward under the cap, then the cap itself
  for (let k = 0; k < 16; k++) {
    const a = k / 16 * Math.PI * 2, r = k % 2 ? 9 : 5.5;
    add(mesh(new THREE.CylinderGeometry(.5, .5, 14, 12).translate(0, -7, 0), concrete), new THREE.Vector3(Math.cos(a) * r, -2, Math.sin(a) * r), .03 + k * .0025, 'y').until = BURIED;
  }
  add(mesh(new THREE.CylinderGeometry(11, 11, 2, 64).translate(0, 1, 0), concrete), new THREE.Vector3(0, -2, 0), .08, 'y').until = BURIED;
  // 3 slip formed concrete core with the lift shaft, one pour per level
  for (let s = 0; s < SEG_Y.length - 1; s++) {
    const h = SEG_Y[s + 1] - SEG_Y[s];
    add(mesh(new THREE.CylinderGeometry(2.6, 2.8, h, 32, 1, true).translate(0, h / 2, 0), concrete), new THREE.Vector3(0, SEG_Y[s], 0), .1 + s * .006, 'y');
  }
  // 4 trunk columns per level; geometry pivots at the segment start so scale grows it upward
  const tubes: El[] = [];
  for (let s = 0; s < SEG_Y.length - 1; s++) for (let b = 0; b < BRANCHES; b++) {
    const y0 = SEG_Y[s], y1 = s === SEG_Y.length - 2 ? 104 : SEG_Y[s + 1];
    const pts = Array.from({ length: 10 }, (_, k) => branchAt(b, y0 + (y1 - y0) * k / 9));
    const start = pts[0];
    const geo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(p => p.clone().sub(start))), 20, TUBE, 8);
    tubes.push(add(mesh(geo, steel), start, .13 + s * .034 + b * .0004));
  }
  // 5 ring beams every 6 m tie the bundle
  for (let y = 6; y <= 102; y += 6) add(mesh(new THREE.TorusGeometry(radius(y), .2, 8, 120).rotateX(Math.PI / 2), steel), new THREE.Vector3(0, y, 0), .14 + (y / 102) * .2);
  // 6 deck slab and the sphere ring beam inside the crown
  add(mesh(new THREE.CylinderGeometry(10.4, 10.4, .5, 64), dark), new THREE.Vector3(0, DECK, 0), .35);
  add(mesh(new THREE.TorusGeometry(Math.sqrt(SPHERE_R ** 2 - (83 + 2.4 - SPHERE_Y) ** 2), .45, 10, 96).rotateX(Math.PI / 2), steel), new THREE.Vector3(0, 85.4, 0), .35);
  // 7 triangulated sphere frame, 8 gold glazing fills it
  const frame = new THREE.LineSegments(new THREE.WireframeGeometry(new THREE.IcosahedronGeometry(SPHERE_R * 1.006, 5)),
    new THREE.LineBasicMaterial({ color: 0x6A4A1C, transparent: true, opacity: .7 }));
  add(frame, new THREE.Vector3(0, SPHERE_Y, 0), .38);
  add(mesh(new THREE.SphereGeometry(SPHERE_R, 128, 96), gold), new THREE.Vector3(0, SPHERE_Y, 0), .41);
  // 9 podium pavilion, glazed band, roof terrace, plaza steps, people for scale
  add(mesh(new THREE.CylinderGeometry(15, 15, .6, 96), stone), new THREE.Vector3(0, 1.5, 0), .44);
  add(mesh(new THREE.CylinderGeometry(14.4, 14.4, 3, 96, 1, true).translate(0, 1.5, 0), glass), new THREE.Vector3(0, 1.8, 0), .45, 'y');
  add(mesh(new THREE.CylinderGeometry(15.6, 15.2, .6, 96), steel), new THREE.Vector3(0, 5, 0), .46);
  add(mesh(new THREE.CylinderGeometry(24, 24.5, .6, 96).translate(0, .3, 0), stone), V0, .44);
  add(mesh(new THREE.CylinderGeometry(19, 19.3, .6, 96).translate(0, .9, 0), stone), V0, .445);
  for (let k = 0; k < 9; k++) {
    const a = k * 2.4, r = 18 + (k % 3) * 2;
    add(mesh(new THREE.CapsuleGeometry(.28, 1.2, 4, 8).translate(0, .9, 0), dark), new THREE.Vector3(Math.cos(a) * r, 1.2, Math.sin(a) * r), .47 + k * .002);
  }
  for (let k = 0; k < FLAGGED; k++) tubes[(k * 37 + 11) % tubes.length].flag = k;
  return { els, steel, lineMat, members: els.length - 1 };
}

export type StoryState = { findings: number; mhi: number | null; elements: number };

export function mountStory(canvas: HTMLCanvasElement, onState: (s: StoryState) => void) {
  // MSAA is wasted on retina screens; cap DPR so a 5K display doesn't render 4x the pixels
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: devicePixelRatio < 2, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .04).texture;
  scene.environmentIntensity = .7;
  scene.fog = new THREE.Fog(0x0F1110, 380, 760);
  const camera = new THREE.PerspectiveCamera(30, 1, 1, 1500);
  scene.add(new THREE.HemisphereLight(0xF2EEE6, 0x0F1110, .25));
  const sun = new THREE.DirectionalLight(0xFFF4E2, 2.4);
  sun.position.set(-110, 140, 40);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -.0004;
  Object.assign(sun.shadow.camera, { left: -70, right: 70, top: 120, bottom: -40, far: 400 });
  scene.add(sun);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(600, 600).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: .5 }));
  ground.receiveShadow = true;
  scene.add(ground);
  // studio floor: a sparse dot field that fades into the fog instead of a drawing grid
  const dots: number[] = [];
  for (let x = -240; x <= 240; x += 8) for (let z = -240; z <= 240; z += 8) if (Math.hypot(x, z) > 28) dots.push(x, .01, z);
  scene.add(new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(dots, 3)),
    new THREE.PointsMaterial({ color: 0x4A4E49, size: 1.6, sizeAttenuation: false })));

  const { els, steel, lineMat, members } = buildModel(scene);
  const flagMat = new THREE.MeshStandardMaterial({ color: 0xFF5B1F, emissive: 0xFF5B1F, emissiveIntensity: .5, roughness: .4 });
  const okMat = new THREE.MeshStandardMaterial({ color: 0x9BD15A, emissive: 0x9BD15A, emissiveIntensity: .2, roughness: .4 });

  const narrow = () => innerWidth < 760;
  const resize = () => {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // shift the model off the text column: right on desktop, up on phones
    camera.setViewOffset(w, h, narrow() ? 0 : -w * .13, narrow() ? h * .3 : 0, w, h);
    camera.updateProjectionMatrix();
  };
  let last = -1, lastP = -1, lastSpin = 0;
  new ResizeObserver(() => { resize(); if (lastP >= 0) render(lastP, lastSpin); }).observe(canvas);
  resize();

  function render(p: number, spin = 0) {
    lastSpin = spin;
    lastP = p;
    let findings = 0, shown = 0;
    for (const e of els) {
      const k = smooth((p - e.t) / .04), o = e.obj;
      o.visible = k > 0 && !(e.until && p > e.until);
      if (e.grow === 'fade') { lineMat.opacity = .38 * k - .26 * smooth((p - .46) / .06); continue; }
      if (e.grow === 'y') o.scale.set(1, Math.max(k, .0001), 1); else o.scale.setScalar(Math.max(k, .0001));
      if (k > 0) shown++;
      if (e.flag < 0) continue;
      const red = p > .5 + e.flag * .008;
      const fixed = p > .64 + e.flag * .014;
      (o as THREE.Mesh).material = fixed ? okMat : red ? flagMat : steel;
      if (red && !fixed) findings++;
    }
    const mhi = p < .5 ? null : MHI_FROM + (MHI_TO - MHI_FROM) * smooth((p - .64) / .16);
    // camera: low orbit rising with the build, then a slow idle turn
    const ang = -1.1 + p * 1.4 + spin;
    const r = narrow() ? 640 : 300;
    const y = 18 + 34 * smooth(p / .5);
    camera.position.set(Math.sin(ang) * r, y, Math.cos(ang) * r);
    camera.lookAt(0, 54, 0);
    renderer.render(scene, camera);
    const key = findings * 1000 + shown + (mhi ?? 0);
    if (key !== last) { last = key; onState({ findings, mhi, elements: shown }); }
  }
  const v = new THREE.Vector3();
  // css px of a point on the tower axis, for the level callouts
  const project = (y: number) => { v.set(0, y, 0).project(camera); return { x: (v.x + 1) / 2 * canvas.clientWidth, y: (1 - v.y) / 2 * canvas.clientHeight }; };
  return { render, project, members };
}
