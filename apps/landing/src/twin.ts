// Digital twin: x-ray tower turning a full 360, live floor heat, a scan plane and pins pinned to 3D elements.
import { FLOORS, mountTower } from './tower';

const CYCLE = 3200; // ms per highlighted element in the inspector
const HV = 0xFF5B1F, OK = 0x9BD15A;
// cold-to-warm floor heat from graphite-green to warm grey, as packed RGB
const heat = (v: number) => {
  const a = [0x1C, 0x2A, 0x23], b = [0x5E, 0x82, 0x3A];
  return a.reduce((acc, c, i) => (acc << 8) | Math.round(c + (b[i] - c) * v), 0);
};

export function twin(reduce: boolean) {
  const stage = document.querySelector<HTMLElement>('.twin-stage');
  const canvas = stage?.querySelector<HTMLCanvasElement>('canvas');
  if (!stage || !canvas) return;
  const pins = [...stage.querySelectorAll<HTMLElement>('.pins li')];
  const insp = stage.querySelector<HTMLElement>('.insp')!;
  const field = (k: string) => insp.querySelector<HTMLElement>(`[data-k="${k}"]`)!;
  const view = () => innerWidth < 760
    ? { dist: 420, shiftX: 0, shiftY: .12, fov: 30 }
    : { dist: 385, shiftX: .1, shiftY: -.05, fov: 26 };
  const tower = mountTower(canvas, 'xray', view);
  let active = -1;

  function select(i: number) {
    if (i === active) return;
    active = i;
    pins.forEach((p, k) => p.classList.toggle('sel', k === i));
    const d = pins[i].dataset;
    field('type').textContent = d.type ?? '';
    field('gid').textContent = d.gid ?? '';
    field('since').textContent = d.since ?? '';
    field('val').textContent = pins[i].querySelector('span')?.textContent ?? '';
    insp.classList.toggle('warn', pins[i].classList.contains('warn'));
  }

  function frame(t: number) {
    const angle = t * .00012;
    for (let f = 0; f < FLOORS; f++) tower.tint(f, heat(.5 + .5 * Math.sin(f * .45 + t * .0012)));
    const sel = Math.floor(t / CYCLE) % pins.length;
    const pf = Number(pins[sel].dataset.floor);
    tower.tint(pf, pins[sel].classList.contains('warn') ? HV : OK);
    tower.scan(reduce ? null : (t % 6000) / 6000);
    tower.render(angle);
    pins.forEach(p => {
      const a = tower.anchor(Number(p.dataset.floor), Number(p.dataset.t));
      p.style.transform = `translate(${a.x.toFixed(1)}px, ${a.y.toFixed(1)}px)`;
      p.classList.toggle('back', !a.front);
    });
    select(sel);
  }

  if (reduce) { frame(0); new ResizeObserver(() => frame(0)).observe(canvas); return; }
  let raf = 0, t0 = 0;
  const loop = (now: number) => { if (!t0) t0 = now; frame(now - t0); raf = requestAnimationFrame(loop); };
  new IntersectionObserver(([e]) => {
    cancelAnimationFrame(raf);
    stage.classList.toggle('live', e.isIntersecting);
    if (e.isIntersecting) raf = requestAnimationFrame(loop);
  }, { threshold: .15 }).observe(stage);
}
