// Digital twin as a small app: orbit by drag, pick a floor, switch data layers, cut the section, scrub the day.
import { FLOORS, mountTower, type Layer } from './tower';

export type Mode = 'temp' | 'occ' | 'iss';
const HV = 0xFF5B1F, SEL = 0xECEAE4, NEUTRAL = 0x2C3530;
export const ISSUES: Record<number, number> = { 8: 2, 13: 1, 21: 3, 30: 1 }; // floor index -> open findings (pin "Core wall · L9" is index 8)
export const SCALES: Record<Mode, number[]> = { temp: [0x1B3B3F, 0x9BD15A, 0xE9C46A], occ: [0x1C2A23, 0x9BD15A], iss: [NEUTRAL, HV] };
const DRAG = .006, LIFT_MIN = -70, LIFT_MAX = 140, CLICK_PX = 5, SPIN = .00012;

const hex = (n: number) => '#' + n.toString(16).padStart(6, '0');
export function ramp(stops: number[], v: number) {
  const x = Math.min(1, Math.max(0, v)) * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(x)), k = x - i;
  const ch = (n: number, s: number) => (n >> s) & 255;
  return [16, 8, 0].reduce((acc, s) => acc | Math.round(ch(stops[i], s) + (ch(stops[i + 1], s) - ch(stops[i], s)) * k) << s, 0);
}
// Deterministic synthetic sensor data: floor f, hour h (fractional), live jitter j.
export const temp = (f: number, h: number, j = 0) => 21 + 2.6 * Math.sin((h - 9) / 24 * Math.PI * 2) + f / 35 * 1.4 + .6 * Math.sin(f * 1.7) + j;
const occ = (f: number, h: number) => Math.exp(-(((h - 13) / 3.6) ** 2)) * (.55 + .45 * Math.abs(Math.sin(f * 1.3))) * (f < 2 ? .4 : 1);
const norm = (m: Mode, f: number, h: number, j = 0) => m === 'temp' ? (temp(f, h, j) - 18) / 8 : m === 'occ' ? occ(f, h) : ISSUES[f] ? 1 : 0;
// 22 char IFC-style GlobalId from the floor index, stable across renders.
const GID = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$';
const mix = (n: number) => { n = Math.imul(n ^ (n >>> 16), 0x45D9F3B); n = Math.imul(n ^ (n >>> 16), 0x45D9F3B); return (n ^ (n >>> 16)) >>> 0; };
export const gid = (f: number) => Array.from({ length: 22 }, (_, i) => GID[mix(f * 977 + i * 7919 + 1) % 64]).join('');

if (import.meta.env?.DEV) {
  console.assert(ramp([0x000000, 0xFFFFFF], .5) === 0x808080, 'ramp midpoint');
  console.assert(gid(3) === gid(3) && gid(3) !== gid(4) && gid(3).length === 22, 'gid stable');
}

export function twin(reduce: boolean) {
  const stage = document.querySelector<HTMLElement>('.twin-stage');
  const canvas = stage?.querySelector<HTMLCanvasElement>('canvas');
  if (!stage || !canvas) return;
  const q = <T extends Element = HTMLElement>(s: string) => stage.querySelector<T>(s)!;
  const pins = [...stage.querySelectorAll<HTMLElement>('.pins li')];
  const insp = q('.insp'), d = insp.dataset;
  const field = (k: string) => q(`[data-k="${k}"]:not(input)`);
  const modes = [...stage.querySelectorAll<HTMLButtonElement>('.seg button')];
  const cutIn = q<HTMLInputElement>('input[data-k="cut"]'), timeIn = q<HTMLInputElement>('input[data-k="time"]');
  const spinBtn = q<HTMLButtonElement>('.spin');
  const spark = q<SVGPolylineElement>('.spark polyline'), dot = q<SVGCircleElement>('.spark circle');
  const view = () => innerWidth < 760
    ? { dist: 430, shiftX: 0, shiftY: .02, fov: 30 }
    : { dist: 400, shiftX: 0, shiftY: -.04, fov: 26 };
  const tower = mountTower(canvas, 'xray', view);

  let mode: Mode = 'temp', cut = FLOORS, hour = 14, spin = !reduce, dirty = true;
  let sel: { pin: number } | { floor: number } = { pin: 0 };
  let angle = .4, lift = 0, t = 0;
  const selFloor = () => 'pin' in sel ? Number(pins[sel.pin].dataset.floor) : sel.floor;

  function inspect() {
    const f = selFloor();
    if ('pin' in sel) {
      const p = pins[sel.pin], pd = p.dataset;
      field('type').textContent = pd.type ?? '';
      field('gid').textContent = pd.gid ?? '';
      field('since').textContent = pd.since ?? '';
      field('val').textContent = p.querySelector('span')?.textContent ?? '';
      insp.classList.toggle('warn', p.classList.contains('warn'));
    } else {
      field('type').textContent = `IfcSlab · ${d.lvl}${f + 1}`;
      field('gid').textContent = gid(f);
      field('since').textContent = pins[0].dataset.since ?? '';
      field('val').textContent = mode === 'temp' ? `${temp(f, hour).toFixed(1)} °C`
        : mode === 'occ' ? `${Math.round(occ(f, hour) * 100)}% ${d.occ}`
        : ISSUES[f] ? `${ISSUES[f]} ${d.open}` : d.clear ?? '';
      insp.classList.toggle('warn', mode === 'iss' && !!ISSUES[f]);
    }
    const pts = Array.from({ length: 25 }, (_, h) => `${h * 5},${(28 - norm(mode, f, h) * 26).toFixed(1)}`);
    spark.setAttribute('points', pts.join(' '));
    dot.setAttribute('cx', String(hour * 5)); dot.setAttribute('cy', (28 - norm(mode, f, hour) * 26).toFixed(1));
    pins.forEach((p, k) => p.classList.toggle('sel', 'pin' in sel && k === sel.pin));
    kick();
  }

  function setMode(m: Mode) {
    mode = m;
    modes.forEach(b => b.setAttribute('aria-checked', String(b.dataset.mode === m)));
    const b = modes.find(x => x.dataset.mode === m)!;
    field('lo').textContent = b.dataset.lo ?? ''; field('hi').textContent = b.dataset.hi ?? '';
    q('.legend i').style.background = `linear-gradient(90deg, ${SCALES[m].map(hex).join(', ')})`;
    inspect();
  }

  modes.forEach(b => b.addEventListener('click', () => setMode(b.dataset.mode as Mode)));
  cutIn.addEventListener('input', () => {
    cut = Number(cutIn.value);
    field('cut').textContent = `${d.lvl}${cut}`;
    tower.setFloors(cut);
    if (selFloor() >= cut) sel = { floor: cut - 1 };
    inspect();
  });
  timeIn.addEventListener('input', () => { hour = Number(timeIn.value); field('time').textContent = `${String(hour).padStart(2, '0')}:00`; inspect(); });
  stage.querySelectorAll<HTMLInputElement>('.tgl input').forEach(i => i.addEventListener('change', () => { tower.show(i.dataset.l as Layer, i.checked); kick(); }));
  spinBtn.addEventListener('click', () => { spin = !spin; spinBtn.setAttribute('aria-pressed', String(spin)); kick(); });
  pins.forEach((p, k) => {
    p.tabIndex = 0; p.setAttribute('role', 'button');
    const pick = () => { sel = { pin: k }; inspect(); };
    p.addEventListener('click', pick);
    p.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
  });

  // Drag orbits (horizontal) and tilts (vertical); a press that barely moves is a click that picks a floor.
  let drag: { x: number; y: number; moved: number } | null = null;
  canvas.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY, moved: 0 }; canvas.setPointerCapture(e.pointerId); canvas.classList.add('grab'); });
  canvas.addEventListener('pointermove', e => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag = { x: e.clientX, y: e.clientY, moved: drag.moved + Math.abs(dx) + Math.abs(dy) };
    angle -= dx * DRAG; lift = Math.min(LIFT_MAX, Math.max(LIFT_MIN, lift + dy * .5));
    kick();
  });
  const end = (e: PointerEvent) => {
    if (!drag) return;
    canvas.classList.remove('grab');
    if (drag.moved < CLICK_PX) {
      const r = canvas.getBoundingClientRect(), f = tower.pick(e.clientX - r.left, e.clientY - r.top);
      if (f >= 0 && f < cut) { sel = { floor: f }; inspect(); }
    }
    drag = null;
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', () => { drag = null; canvas.classList.remove('grab'); });

  function frame() {
    const f0 = selFloor();
    for (let f = 0; f < FLOORS; f++) {
      const j = reduce ? 0 : .25 * Math.sin(f + t * .002);
      tower.tint(f, f === f0 ? SEL : ramp(SCALES[mode], norm(mode, f, hour, j)));
    }
    tower.scan(reduce ? null : (t % 6000) / 6000);
    tower.render(angle, lift);
    pins.forEach(p => {
      const pf = Number(p.dataset.floor), a = tower.anchor(pf, Number(p.dataset.t));
      p.style.transform = `translate(${a.x.toFixed(1)}px, ${a.y.toFixed(1)}px)`;
      p.classList.toggle('back', !a.front);
      p.classList.toggle('off', pf >= cut);
    });
    dirty = false;
  }

  // Reduced motion: no idle animation, render only on input.
  let raf = 0, visible = false, last = 0;
  const loop = (now: number) => {
    raf = 0;
    if (!visible) return;
    const dt = last ? Math.min(now - last, 50) : 0;
    last = now;
    if (spin && !drag) angle += dt * SPIN;
    if (!reduce) t += dt;
    if (!reduce || dirty || drag || spin) frame();
    if (!reduce || drag || spin) raf = requestAnimationFrame(loop); else last = 0;
  };
  function kick() { dirty = true; if (visible && !raf) raf = requestAnimationFrame(loop); }
  new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    stage.classList.toggle('live', visible);
    if (visible) kick(); else { cancelAnimationFrame(raf); raf = 0; last = 0; }
  }, { threshold: .15 }).observe(stage);
  new ResizeObserver(kick).observe(canvas);
  setMode('temp');
}
