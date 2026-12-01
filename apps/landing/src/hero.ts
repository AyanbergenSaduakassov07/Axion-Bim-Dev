import * as THREE from 'three';

// Hero: feature edges of a real federated model (public Revit 2021 office, ARC+STR+MEP, IFC4) and the real
// hard clash points Axiom found on it (run 11, 2,427 clashes; rebar-in-slab hits are left out of the cloud).
// Baked by tools/hero_model.py. p in [0,1]: disciplines draw in bottom up, then a scan plane sweeps and
// lights each clash as it passes. spin adds the idle orbit.
export type HeroState = { elements: number; clashes: number; phase: number };
export const PHASE_AT = [0, .12, .46, .9]; // load, federate, clash run, report (labels live in the page)
const ELEMENTS = 11428; // 454 ARC + 4,150 STR + 6,824 MEP elements in the demo DB
const COLORS = { arc: 0xECEAE4, str: 0xC9B48A, mep: 0x6FA3B5 };
const ALPHA = { arc: .2, str: .38, mep: .13 };
const BUILD = { str: [.0, .3], arc: [.08, .38], mep: [.16, .46] } as const;
const SCAN: [number, number] = [.46, .9];

type Header = { counts: Record<keyof typeof COLORS, number>; clash_points: number; clashes_total: number };
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const ease = (v: number) => 1 - Math.pow(1 - clamp01(v), 3);

const lineVS = `uniform float uBuild; uniform float uScan; varying float vH; varying float vScan;
void main() { vH = position.z; vScan = position.x - uScan; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`;
const lineFS = `uniform vec3 uColor; uniform float uAlpha; uniform float uBuild; varying float vH; varying float vScan;
void main() {
  if (vH > uBuild) discard;
  float edge = smoothstep(.06, 0., uBuild - vH) * step(uBuild, .99);
  float band = exp(-vScan * vScan * 900.);
  gl_FragColor = vec4(mix(uColor, vec3(1.), max(edge, band) * .7), uAlpha + (edge + band) * .5);
}`;
const ptVS = `uniform float uScan; uniform float uPx; uniform float uTime; attribute float aSeed; varying float vOn;
void main() {
  vOn = step(position.x, uScan);
  vec4 mv = modelViewMatrix * vec4(position, 1.);
  float pulse = 1. + .35 * sin(uTime * 2.4 + aSeed * 6.28);
  gl_PointSize = vOn * uPx * pulse * (1. + 3. * exp(-(uScan - position.x) * 40.)) / -mv.z;
  gl_Position = projectionMatrix * mv;
}`;
const ptFS = `varying float vOn;
void main() { float d = length(gl_PointCoord - .5); if (d > .5 || vOn < .5) discard;
  gl_FragColor = vec4(1., .36, .12, smoothstep(.5, .1, d)); }`;

export async function mountHero(canvas: HTMLCanvasElement, onState: (s: HeroState) => void) {
  const buf = await (await fetch('/hero.bin')).arrayBuffer();
  const n = new DataView(buf).getUint32(0, true);
  const head: Header = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n)));
  const data = new Int16Array(buf.slice(4 + n)); // copy: the header length can leave the data unaligned

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, .01, 50);
  const model = new THREE.Group();
  model.rotation.x = -Math.PI / 2; // IFC is z up
  scene.add(model);

  const scan = { value: -2 }, build = { arc: { value: -2 }, str: { value: -2 }, mep: { value: -2 } };
  let off = 0, zMin = Infinity, zMax = -Infinity, xMin = Infinity, xMax = -Infinity;
  const attr = (count: number) => {
    const a = new THREE.Int16BufferAttribute(data.subarray(off, off + count * 3), 3, true);
    off += count * 3;
    return a;
  };
  for (const k of ['arc', 'str', 'mep'] as const) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', attr(head.counts[k] * 2));
    g.computeBoundingBox();
    zMin = Math.min(zMin, g.boundingBox!.min.z); zMax = Math.max(zMax, g.boundingBox!.max.z);
    model.add(new THREE.LineSegments(g, new THREE.ShaderMaterial({
      vertexShader: lineVS, fragmentShader: lineFS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      uniforms: { uColor: { value: new THREE.Color(COLORS[k]) }, uAlpha: { value: ALPHA[k] }, uBuild: build[k], uScan: scan },
    })));
  }
  const pg = new THREE.BufferGeometry();
  pg.setAttribute('position', attr(head.clash_points));
  pg.setAttribute('aSeed', new THREE.Float32BufferAttribute(Array.from({ length: head.clash_points }, (_, i) => (i * .618) % 1), 1));
  pg.computeBoundingBox();
  const box = pg.boundingBox!;
  xMin = box.min.x; xMax = box.max.x;
  const time = { value: 0 }, px = { value: 1 };
  model.add(new THREE.Points(pg, new THREE.ShaderMaterial({
    vertexShader: ptVS, fragmentShader: ptFS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uScan: scan, uPx: px, uTime: time },
  })));
  // sorted x of every clash point, so the counter matches exactly what the scan has lit
  const xs = Float32Array.from({ length: head.clash_points }, (_, i) => (pg.getAttribute('position') as THREE.BufferAttribute).getX(i)).sort();
  const centre = box.getCenter(new THREE.Vector3()), target = new THREE.Vector3(centre.x, centre.z, -centre.y);
  const radius = box.getSize(new THREE.Vector3()).length() * 2.25;

  const resize = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // lift the model clear of the HUD; on wide screens CSS keeps the canvas off the copy
    camera.setViewOffset(w, h, 0, w > 900 ? h * .06 : 0, w, h);
    camera.updateProjectionMatrix();
    px.value = h * renderer.getPixelRatio() * .014;
  };
  addEventListener('resize', resize);
  resize();

  let last = '';
  return {
    render(p: number, spin: number) {
      for (const k of ['arc', 'str', 'mep'] as const) {
        const [a, b] = BUILD[k];
        build[k].value = zMin + (zMax - zMin + .02) * ease((p - a) / (b - a)) - (p < a ? 1 : 0);
      }
      const s = clamp01((p - SCAN[0]) / (SCAN[1] - SCAN[0]));
      scan.value = p < SCAN[0] ? -2 : xMin - .02 + (xMax - xMin + .04) * s;
      let lit = 0;
      while (lit < xs.length && xs[lit] <= scan.value) lit++;
      time.value = performance.now() / 1000;
      const a = .7 + spin + (1 - ease(p / .5)) * .5;
      camera.position.set(target.x + Math.cos(a) * radius, target.y + radius * .42, target.z + Math.sin(a) * radius);
      camera.lookAt(target);
      renderer.render(scene, camera);
      const st: HeroState = {
        elements: Math.round(ELEMENTS * ease(p / BUILD.mep[1])),
        clashes: s >= 1 ? head.clashes_total : Math.round(head.clashes_total * lit / xs.length),
        phase: PHASE_AT.filter(at => p >= at).length - 1,
      };
      const key = `${st.elements}|${st.clashes}|${st.phase}`;
      if (key !== last) { last = key; onState(st); }
    },
  };
}
