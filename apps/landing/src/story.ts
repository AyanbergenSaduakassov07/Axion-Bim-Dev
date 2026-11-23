import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

// Hero: Baiterek (Astana), modelled off photos and public data: 105 m to the needle tips, 22 m gold sphere
// centred near +90 m (16 parallels, 32 meridians), deck at +97 m, white steel blades on a slim lift core.
// p in [0,1] drives the build, the audit and the fix; spin adds idle orbit.
export const TOP = 105, SPHERE_R = 11, SPHERE_Y = 90, DECK = 97;
const RIBS = 16, SEG_Y = [0, 22, 44, 64, 82, TOP], CORE_TOP = 90;
const FLAGGED = 11, BURIED = .47; // piles and cap hide once the plaza covers them
const MHI_FROM = 81.1, MHI_TO = 96.9;
export const LEVELS = [0, 22, 44, 64, 82, 97, 105];
// Revit-style sequence: p at which each modelling command starts (labels live in the page so they translate)
export const CMD_AT = [0, .03, .08, .1, .13, .3, .35, .38, .41, .44, .5, .64, .8];
// blade outline [y, r]: splayed roots, waist near 50 m, crown flaring past the sphere into needles
// above CROWN_Y the ribs run dead straight out to the needle tips, like the photos
const PROFILE: [number, number][] = [[0, 9.4], [8, 7.4], [30, 5.8], [50, 5.2], [62, 5.5], [68, 6.6]];
const CROWN_Y = 68, CROWN_R = 6.6, TIP_R = 21;
// inner chord of each crown truss, hugging the sphere
const INNER: [number, number][] = [[62, 5.5], [72, 6.8], [80, 8.6], [86, 10.6], [92, 11.9]];

// grow: 'all' scales from the pivot, 'y' extrudes along y, 'fade' fades opacity (levels and grids)
type El = { obj: THREE.Object3D; t: number; flag: number; grow: 'all' | 'y' | 'fade'; until?: number };

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };
function profile(prof: [number, number][], y: number) {
  const i = Math.max(0, prof.findIndex(([py]) => py > y) - 1), [y0, r0] = prof[i], [y1, r1] = prof[Math.min(i + 1, prof.length - 1)];
  return y1 === y0 ? r0 : r0 + (r1 - r0) * smooth((y - y0) / (y1 - y0));
}
const radius = (y: number) => y >= CROWN_Y ? CROWN_R + (TIP_R - CROWN_R) * (y - CROWN_Y) / (TOP - CROWN_Y) : profile(PROFILE, y);
const tipOf = (b: number) => (b % 2 ? TOP : 97);
const inner = (y: number, tip: number) => y <= 92 ? profile(INNER, y) : 11.9 + (radius(tip) - 11.9) * (y - 92) / (tip - 92);
const at = (a: number, r: number, y: number) => new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r);
const V0 = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0);

// flat steel blade swept up a radial plane: rectangular section w (tangential) x d (radial), CCW so faces point out
function blade(a: number, y0: number, y1: number, r: (y: number) => number, w: (y: number) => number, d: (y: number) => number) {
  const n = 14, rad = new THREE.Vector3(Math.cos(a), 0, Math.sin(a)), tan = new THREE.Vector3(-rad.z, 0, rad.x);
  const rings = Array.from({ length: n + 1 }, (_, k) => {
    const y = y0 + (y1 - y0) * k / n, c = rad.clone().multiplyScalar(r(y)).setY(y);
    return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([u, v]) => c.clone().addScaledVector(tan, u * w(y) / 2).addScaledVector(rad, v * d(y) / 2));
  });
  const pos: number[] = [];
  for (let k = 0; k < n; k++) for (let s = 0; s < 4; s++) {
    const p = rings[k][s], q = rings[k][(s + 1) % 4], u = rings[k + 1][(s + 1) % 4], v = rings[k + 1][s];
    pos.push(...p.toArray(), ...q.toArray(), ...u.toArray(), ...p.toArray(), ...u.toArray(), ...v.toArray());
  }
  const pivot = rad.clone().multiplyScalar(r(y0)).setY(y0);
  const g = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)).translate(-pivot.x, -pivot.y, -pivot.z);
  g.computeVertexNormals();
  return { g, pivot };
}
function rod(a: THREE.Vector3, b: THREE.Vector3, r: number) {
  const d = b.clone().sub(a), len = d.length();
  return new THREE.CylinderGeometry(r, r, len, 6, 1).translate(0, len / 2, 0)
    .applyQuaternion(new THREE.Quaternion().setFromUnitVectors(UP, d.divideScalar(len))).translate(a.x, a.y, a.z);
}
const merged = (geos: THREE.BufferGeometry[], pivot: THREE.Vector3) => mergeGeometries(geos).translate(-pivot.x, -pivot.y, -pivot.z);

function buildModel(scene: THREE.Scene) {
  const steel = new THREE.MeshStandardMaterial({ color: 0xF3F1EB, roughness: .32, metalness: .15 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0x9C988E, roughness: .95 });
  const core = new THREE.MeshStandardMaterial({ color: 0x33363A, roughness: .45, metalness: .6 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x55534D, roughness: .9 });
  const granite = new THREE.MeshStandardMaterial({ color: 0x3E3D3A, roughness: .7 });
  const glass = new THREE.MeshPhysicalMaterial({ color: 0x5C8A94, roughness: .06, metalness: .5, clearcoat: 1 });
  const gold = new THREE.MeshPhysicalMaterial({ color: 0xE9B44C, metalness: 1, roughness: .14, clearcoat: 1, clearcoatRoughness: .1, emissive: 0x3A2208, emissiveIntensity: .35 });
  const lineMat = new THREE.LineDashedMaterial({ color: 0xECEAE4, transparent: true, opacity: 0, dashSize: 1.6, gapSize: 1 });
  const els: El[] = [];
  const add = (obj: THREE.Object3D, pos: THREE.Vector3, t: number, grow: El['grow'] = 'all') => {
    obj.position.copy(pos);
    obj.visible = false;
    if (obj instanceof THREE.Mesh) obj.castShadow = obj.receiveShadow = true;
    scene.add(obj);
    const el: El = { obj, t, flag: -1, grow };
    els.push(el);
    return el;
  };
  const mesh = (geo: THREE.BufferGeometry, mat: THREE.Material) => new THREE.Mesh(geo, mat);
  const loop = (pts: THREE.Vector3[], out: THREE.Vector3[]) => pts.forEach((p, k) => k && out.push(pts[k - 1], p));
  // 1 levels and radial grids, dashed like a Revit view
  const circle = (r: number, y: number, n = 96) => new THREE.EllipseCurve(0, 0, r, r).getPoints(n).map(p => new THREE.Vector3(p.x, y, p.y));
  const lvl: THREE.Vector3[] = [];
  for (const y of LEVELS) loop(circle(radius(y) + 6, y), lvl);
  for (let k = 0; k < 12; k++) { const a = k / 12 * Math.PI * 2; lvl.push(at(a, 6, .05), at(a, 46, .05)); }
  loop(circle(36, .05), lvl);
  const lines = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(lvl), lineMat);
  lines.computeLineDistances();
  add(lines, V0, 0, 'fade');
  // 2 bored piles extend downward under the cap, then the cap itself
  for (let k = 0; k < 16; k++) {
    const a = k / 16 * Math.PI * 2, r = k % 2 ? 9 : 5.5;
    add(mesh(new THREE.CylinderGeometry(.5, .5, 14, 12).translate(0, -7, 0), concrete), at(a, r, -2), .03 + k * .0025, 'y').until = BURIED;
  }
  add(mesh(new THREE.CylinderGeometry(11, 11, 2, 64).translate(0, 1, 0), concrete), new THREE.Vector3(0, -2, 0), .08, 'y').until = BURIED;
  // 3 steel lift core, one lift per level, dark so it reads through the blades like the real shaft
  for (let s = 0; s < SEG_Y.length - 1 && SEG_Y[s] < CORE_TOP; s++) {
    const h = Math.min(SEG_Y[s + 1], CORE_TOP) - SEG_Y[s];
    add(mesh(new THREE.CylinderGeometry(2.6, 2.8, h, 32, 1, true).translate(0, h / 2, 0), core), new THREE.Vector3(0, SEG_Y[s], 0), .1 + s * .006, 'y');
  }
  // 4 blades: 16 primary ribs run root to needle, 16 secondary blades stop where the crown opens
  const ribs: El[] = [];
  for (let b = 0; b < RIBS * 2; b++) {
    const primary = b % 2 === 0, rib = b >> 1, a = b / (RIBS * 2) * Math.PI * 2, tip = primary ? tipOf(rib) : 70;
    const taper = (y: number) => primary ? 1 - smooth((y - 84) / (tip - 84)) : 1;
    const r = primary ? radius : (y: number) => radius(y) - .4;
    const w = (y: number) => (primary ? .55 : .38) * taper(y) + .05;
    const d = (y: number) => ((primary ? 1.2 : .9) + .9 * smooth((10 - y) / 10)) * taper(y) + .05;
    for (let s = 0; s < SEG_Y.length - 1 && SEG_Y[s] < tip; s++) {
      const { g, pivot } = blade(a, SEG_Y[s], s === SEG_Y.length - 2 || SEG_Y[s + 1] > tip ? tip : SEG_Y[s + 1], r, w, d);
      const el = add(mesh(g, steel), pivot, .13 + s * .028 + rib * .0005 + (primary ? 0 : .0003));
      if (primary && s >= 1) ribs.push(el);
    }
  }
  // 5 trunk tie bars: sparse rings low down, the window lattice band from 34 to 66 m
  const bladeA = (j: number) => j / (RIBS * 2) * Math.PI * 2;
  for (const [y0, y1, step] of [[6, 30, 10], [34, 46, 2.4], [46, 56, 2.4], [56, 67, 2.4]]) {
    const geos: THREE.BufferGeometry[] = [];
    for (let y = y0; y < y1; y += step) for (let j = 0; j < RIBS * 2; j++) {
      const r = radius(y) - .3;
      geos.push(rod(at(bladeA(j), r, y), at(bladeA(j + 1), r, y), y0 < 30 ? .2 : .13));
    }
    add(mesh(merged(geos, new THREE.Vector3(0, y0, 0)), steel), new THREE.Vector3(0, y0, 0), .16 + y0 / 67 * .12, 'y');
  }
  // 6 crown trusses: outer chord is the rib, inner chord hugs the sphere, posts and diagonals between
  for (let b = 0; b < RIBS; b++) {
    const a = bladeA(b * 2), tip = tipOf(b), m = 11;
    const ys = Array.from({ length: m + 1 }, (_, k) => 62 + (tip - 62) * k / m);
    const o = ys.map(y => at(a, radius(y), y)), i = ys.map(y => at(a, inner(y, tip), y)), geos: THREE.BufferGeometry[] = [];
    for (let k = 0; k < m; k++) {
      geos.push(rod(i[k], i[k + 1], .17), rod(o[k], i[k + 1], .1));
      if (k) geos.push(rod(o[k], i[k], .1));
    }
    add(mesh(merged(geos, o[0]), steel), o[0], .27 + b * .002);
  }
  // 7 crown ring bracing: polygon ring plus X braces between neighbouring ribs, band by band
  for (const [y0, y1] of [[70, 76], [76, 82], [82, 88]]) {
    const geos: THREE.BufferGeometry[] = [];
    for (let b = 0; b < RIBS; b++) {
      const a0 = bladeA(b * 2), a1 = bladeA(b * 2 + 2);
      geos.push(rod(at(a0, radius(y0), y0), at(a1, radius(y0), y0), .14),
        rod(at(a0, radius(y0), y0), at(a1, radius(y1), y1), .08), rod(at(a1, radius(y0), y0), at(a0, radius(y1), y1), .08));
      if (y1 === 88) geos.push(rod(at(a0, radius(y1), y1), at(a1, radius(y1), y1), .14));
    }
    add(mesh(merged(geos, new THREE.Vector3(0, y0, 0)), steel), new THREE.Vector3(0, y0, 0), .3 + (y0 - 70) / 18 * .045, 'y');
  }
  // 8 sphere ring beam on the inner chords, deck slab
  add(mesh(new THREE.TorusGeometry(inner(83, TOP), .45, 10, 96).rotateX(Math.PI / 2), steel), new THREE.Vector3(0, 83, 0), .35);
  add(mesh(new THREE.CylinderGeometry(8.3, 8.3, .5, 64), dark), new THREE.Vector3(0, DECK, 0), .355);
  // 9 sphere frame: 16 parallels and 32 meridians (464 glazing modules), then the gold glazing
  const sp: THREE.Vector3[] = [], R = SPHERE_R * 1.004;
  for (let k = 1; k <= 16; k++) { const th = k / 17 * Math.PI; loop(circle(Math.sin(th) * R, Math.cos(th) * R, 64), sp); }
  for (let j = 0; j < 32; j++) loop(Array.from({ length: 33 }, (_, k) => { const th = k / 32 * Math.PI; return at(j / 32 * Math.PI * 2, Math.sin(th) * R, Math.cos(th) * R); }), sp);
  add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(sp), new THREE.LineBasicMaterial({ color: 0x5A3E16, transparent: true, opacity: .75 })),
    new THREE.Vector3(0, SPHERE_Y, 0), .38);
  add(mesh(new THREE.SphereGeometry(SPHERE_R, 128, 96), gold), new THREE.Vector3(0, SPHERE_Y, 0), .41);
  // 10 glass entrance pavilion inside the roots, dark granite plaza with steps, people for scale
  add(mesh(new THREE.CylinderGeometry(7.2, 7.2, 4, 96, 1, true).translate(0, 2, 0), glass), new THREE.Vector3(0, .8, 0), .44, 'y');
  add(mesh(new THREE.CylinderGeometry(7.6, 7.6, .4, 96), steel), new THREE.Vector3(0, 5, 0), .445);
  add(mesh(new THREE.CylinderGeometry(30, 30.4, .8, 128).translate(0, .4, 0), granite), V0, .44);
  add(mesh(new THREE.CylinderGeometry(33, 33.4, .4, 128).translate(0, .2, 0), granite), V0, .435);
  for (let k = 0; k < 9; k++) {
    const a = k * 2.4, r = 16 + (k % 3) * 4;
    add(mesh(new THREE.CapsuleGeometry(.28, 1.2, 4, 8).translate(0, .9, 0), dark), at(a, r, .8), .47 + k * .002);
  }
  for (let k = 0; k < FLAGGED; k++) ribs[(k * 37 + 11) % ribs.length].flag = k;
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
    camera.setViewOffset(w, h, narrow() ? 0 : -w * .13, narrow() ? h * .25 : 0, w, h);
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
