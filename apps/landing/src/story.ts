import * as THREE from 'three';

// Procedural office block for the hero. p in [0,1] drives the build; spin adds idle orbit.
const W = 24, D = 14, STOREYS = 4, H = 3.4;
const FLAGGED = 14, STAY_RED = 0;
const MHI_FROM = 81.1, MHI_TO = 96.9;

type El = { mesh: THREE.Mesh; t: number; flag: number }; // flag: -1 none, else order index

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };

function box(w: number, h: number, d: number): THREE.BufferGeometry {
  const g = new THREE.BoxGeometry(w, h, d);
  g.translate(0, h / 2, 0); // pivot at base so scale.y "rises"
  return g;
}

function buildModel(scene: THREE.Scene) {
  const solid = new THREE.MeshStandardMaterial({ color: 0xD9D6CE, roughness: .8, metalness: .05 });
  const glass = new THREE.MeshPhysicalMaterial({ color: 0x7C8A84, roughness: .1, transparent: true, opacity: .22 });
  const edgeMat = new THREE.LineBasicMaterial({ color: 0x0F1110, transparent: true, opacity: .35 });
  const els: El[] = [];
  const solids: El[] = [];
  const add = (geo: THREE.BufferGeometry, mat: THREE.Material, x: number, y: number, z: number, t: number, rotY = 0) => {
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(x, y, z);
    mesh.rotation.y = rotY;
    mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), edgeMat));
    mesh.scale.y = 0.0001;
    mesh.visible = false;
    scene.add(mesh);
    const el = { mesh, t, flag: -1 };
    els.push(el);
    if (mat === solid) solids.push(el);
    return el;
  };
  for (let s = 0; s < STOREYS; s++) {
    const y = s * H;
    const base = 0.2 + (s / STOREYS) * 0.18;
    const step = 0.18 / STOREYS;
    add(box(W + .6, .3, D + .6), solid, 0, y, 0, base);
    for (let i = 0; i <= 4; i++) for (let j = 0; j <= 2; j++)
      add(box(.4, H - .3, .4), solid, -W / 2 + i * 6, y + .3, -D / 2 + j * 7, base + step * .2 + (i + j) * .002);
    for (let i = 0; i < 4; i++) for (const side of [-1, 1]) { // long glazed facades: spandrel + glass
      const x = -W / 2 + 3 + i * 6, z = side * D / 2;
      add(box(5.8, 1, .25), solid, x, y + .3, z, base + step * .45 + i * .004);
      add(box(5.8, H - 1.3, .08), glass, x, y + 1.3, z, base + step * .6 + i * .004);
    }
    for (let j = 0; j < 2; j++) for (const side of [-1, 1]) // short solid walls
      add(box(6.8, H - .3, .25), solid, side * W / 2, y + .3, -D / 2 + 3.5 + j * 7, base + step * .5 + j * .004, Math.PI / 2);
    for (const [x, z, r] of [[-2, 0, Math.PI / 2], [2, 0, Math.PI / 2], [0, -2, 0], [0, 2, 0]] as const) // core
      add(box(4, H - .3, .3), solid, x, y + .3, z, base + step * .7, r);
  }
  add(box(W + .6, .3, D + .6), solid, 0, STOREYS * H, 0, 0.39);
  // deterministic pick of walls to flag: wide and taller than a slab
  const walls = solids.filter(e => {
    const { width, height } = (e.mesh.geometry as THREE.BoxGeometry).parameters;
    return width > 3 && width < 10 && height > .5;
  });
  for (let k = 0; k < FLAGGED; k++) walls[(k * 7 + 3) % walls.length].flag = k;
  return { els, solid };
}

function footprint(scene: THREE.Scene) {
  const pts: THREE.Vector3[] = [];
  const corners = [[-W / 2, -D / 2], [W / 2, -D / 2], [W / 2, D / 2], [-W / 2, D / 2], [-W / 2, -D / 2]];
  for (let c = 0; c < 4; c++) for (let s = 0; s < 50; s++) {
    const [ax, az] = corners[c], [bx, bz] = corners[c + 1];
    pts.push(new THREE.Vector3(ax + (bx - ax) * s / 50, .02, az + (bz - az) * s / 50));
  }
  pts.push(pts[0].clone());
  const geo = new THREE.BufferGeometry().setFromPoints(pts);
  const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: 0xFF5B1F }));
  scene.add(line);
  return { geo, n: pts.length };
}

export type StoryState = { findings: number; mhi: number | null; elements: number };

export function mountStory(canvas: HTMLCanvasElement, onState: (s: StoryState) => void) {
  // MSAA is wasted on retina screens; cap DPR so a 5K display doesn't render 4x the pixels
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: devicePixelRatio < 2, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x0F1110, 120, 240);
  const camera = new THREE.PerspectiveCamera(30, 1, .1, 400);
  scene.add(new THREE.HemisphereLight(0xF2EEE6, 0x0F1110, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.8);
  sun.position.set(25, 40, 18);
  scene.add(sun);
  const grid = new THREE.GridHelper(120, 60, 0x3A3E3A, 0x1F2220);
  (grid.material as THREE.Material).transparent = true;
  (grid.material as THREE.Material).opacity = .6;
  scene.add(grid);

  const { els, solid } = buildModel(scene);
  const flagMat = new THREE.MeshStandardMaterial({ color: 0xFF5B1F, emissive: 0xFF5B1F, emissiveIntensity: .45, roughness: .5 });
  const okMat = new THREE.MeshStandardMaterial({ color: 0x9BD15A, emissive: 0x9BD15A, emissiveIntensity: .12, roughness: .5 });
  const fp = footprint(scene);

  const narrow = () => innerWidth < 640;
  const resize = () => {
    const { clientWidth: w, clientHeight: h } = canvas;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // shift the model off the text column: right on desktop, up on phones
    camera.setViewOffset(w, h, narrow() ? 0 : -w * .26, narrow() ? h * .3 : h * .04, w, h);
    camera.updateProjectionMatrix();
  };
  let last = -1, lastP = -1;
  new ResizeObserver(() => { resize(); if (lastP >= 0) render(lastP, lastSpin); }).observe(canvas);
  resize();

  let lastSpin = 0;
  function render(p: number, spin = 0) {
    lastSpin = spin;
    lastP = p;
    fp.geo.setDrawRange(0, Math.ceil(fp.n * smooth(p / .16)));
    let findings = 0, shown = 0;
    for (const e of els) {
      const k = smooth((p - e.t) / .03);
      e.mesh.visible = k > 0;
      e.mesh.scale.y = Math.max(k, .0001);
      if (k > 0) shown++;
      if (e.flag < 0) continue;
      const red = p > .42 + e.flag * .008;
      const fixed = e.flag >= STAY_RED && p > .62 + (e.flag - STAY_RED) * .016;
      e.mesh.material = fixed ? okMat : red ? flagMat : solid;
      if (red && !fixed) findings++;
    }
    const mhi = p < .42 ? null : MHI_FROM + (MHI_TO - MHI_FROM) * smooth((p - .62) / .16);
    // camera: orbit + dolly; pull out for the certificate
    const ang = -0.9 + p * 1.5 + spin;
    const r = (narrow() ? 165 : 84) + 22 * smooth((p - .8) / .2);
    const y = 18 + 14 * smooth((p - .8) / .2) + 6 * (1 - smooth(p / .3));
    camera.position.set(Math.sin(ang) * r, y, Math.cos(ang) * r);
    camera.lookAt(0, 5.5, 0);
    renderer.render(scene, camera);
    const key = findings * 1000 + shown + (mhi ?? 0);
    if (key !== last) { last = key; onState({ findings, mhi, elements: shown }); }
  }
  return render;
}
