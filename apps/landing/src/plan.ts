// Drawing audit scrub: scan the plan, mark findings, sign the revision, then extrude it to 3D.
// p in [0,1] comes from the sticky section's scroll progress.
const WALLS = 'M20 20H380V240H20Z M140 20V100 M140 130V240 M20 130H110 M170 130H380 M260 20V100 M260 130V240 M320 130V240';
const THIN = 'M40 40H120V110H40Z M280 40H360V110H280Z M160 160H240V220H160Z M110 130A30 30 0 0 1 140 100 M170 130A30 30 0 0 0 140 100';
const DIMS = `<text class="dim" x="200" y="12" text-anchor="middle">36 000</text><text class="dim" x="8" y="134" transform="rotate(-90 8 134)" text-anchor="middle">22 000</text>`;
const LAYERS = 9;
const MARKS: [x: number, y: number, label: string, at: number][] = [
  [80, 75, 'UNIT ×10⁹ mm³', .14],
  [200, 130, 'REI 60 MISSING', .24],
  [350, 200, 'GEOREF 290 KM', .34],
];
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };

function mark([x, y, label]: (typeof MARKS)[number]) {
  const w = label.length * 6.4 + 12;
  return `<g class="mk"><circle cx="${x}" cy="${y}" r="14"/><rect x="${x + 16}" y="${y - 24}" width="${w}" height="16"/><text x="${x + 22}" y="${y - 13}">${label}</text></g>`;
}

export function mountPlan(stage: HTMLElement) {
  const plan = stage.querySelector<HTMLElement>('.plan')!;
  const svg = (inner: string) => `<svg viewBox="0 0 400 260">${inner}</svg>`;
  const base = svg(`<path class="thin" d="${THIN}"/><path class="wall" d="${WALLS}"/>${DIMS}<rect class="scan" x="0" y="0" width="0" height="260"/><line class="scanline" x1="0" y1="0" x2="0" y2="260"/>${MARKS.map(mark).join('')}`);
  const layer = (i: number) => `<div class="lyr" style="position:absolute;inset:0;opacity:0">${svg(`<path class="wall" d="${WALLS}" style="opacity:${.25 + i * .06}"/>`)}</div>`;
  plan.innerHTML = `<div class="lyr0" style="position:absolute;inset:0">${base}</div>${Array.from({ length: LAYERS }, (_, i) => layer(i)).join('')}`;

  const scan = plan.querySelector<SVGRectElement>('.scan')!, line = plan.querySelector<SVGLineElement>('.scanline')!;
  const marks = [...plan.querySelectorAll<SVGGElement>('.mk')];
  const layers = [...plan.querySelectorAll<HTMLElement>('.lyr')];
  const rev = stage.querySelector<HTMLElement>('.pm-rev')!, find = stage.querySelector<HTMLElement>('.pm-find')!;
  const steps = [...document.querySelectorAll<HTMLElement>('.drawings .steps li')];
  const words = { rev: rev.textContent ?? 'Rev 22', find: find.textContent ?? 'Findings · 0' };

  return (p: number) => {
    const sx = 400 * smooth(p / .4);
    scan.setAttribute('width', String(sx));
    line.setAttribute('x1', String(sx)); line.setAttribute('x2', String(sx));
    line.style.opacity = p > .4 ? '0' : '1';
    const fixed = p > .5;
    let open = 0;
    marks.forEach((m, i) => {
      const on = p > MARKS[i][3];
      m.style.opacity = String(on ? 1 - smooth((p - .66) / .06) : 0);
      m.classList.toggle('fixed', fixed);
      if (on && !fixed) open++;
    });
    rev.textContent = words.rev.replace(/\d+/, fixed ? '23' : '22');
    find.textContent = words.find.replace(/\d+/, String(open));
    find.className = `pm-find ${open ? 'bad' : fixed ? 'ok' : ''}`;
    // Rebuild: tilt the sheet and stack wall layers into an extruded model
    const e = smooth((p - .68) / .24);
    plan.style.transform = `rotateX(${e * 56}deg) rotateZ(${e * -34}deg) scale(${1 - e * .12})`;
    layers.forEach((l, i) => { l.style.opacity = e ? '1' : '0'; l.style.transform = `translateZ(${e * (i + 1) * 5}px)`; });
    steps.forEach(s => s.classList.toggle('on', p >= Number(s.dataset.at)));
  };
}
