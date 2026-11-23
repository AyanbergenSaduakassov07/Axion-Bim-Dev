// CAD to BIM scrub: a full floor plan is scanned, findings marked and fixed, then the same plan is rebuilt in 3D.
// p in [0,1] comes from the sticky section's scroll progress.
import { AX_X, AX_Y, COLS, FURN, LIFT, MM, PER_FLOOR, ROOMS, STAIR, WALLS, phase, rect, solids } from './floorplan';

const MARKS: [x: number, y: number, label: string, at: number][] = [
  [160, 196, 'REI 60 MISSING', .08],
  [104, 120, 'UNIT ×10⁹ mm³', .14],
  [279, 144, 'DOOR 760 < 800', .2],
  [360, 182, 'GEOREF 290 KM', .26],
];
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };
const mm = (u: number) => (u * MM).toLocaleString('en').replace(',', ' ');
const R = ([x, y, w, h]: number[], c: string) => `<rect class="${c}" x="${x}" y="${y}" width="${w}" height="${h}"/>`;

function mark([x, y, label]: (typeof MARKS)[number]) {
  const w = label.length * 5.2 + 10;
  const lx = x > 300 ? x - 14 - w : x + 14; // flip left near the right frame edge
  return `<g class="mk"><circle cx="${x}" cy="${y}" r="11"/><rect x="${lx}" y="${y - 22}" width="${w}" height="13"/><text x="${lx + 5}" y="${y - 13}">${label}</text></g>`;
}

function openings() {
  return WALLS.flatMap(w => w[5].map(([at, len, kind]) => {
    const [x, y, rw, rh] = rect(w, at, at + len);
    if (kind === 'w') return R([x, y, rw, rh], 'win') + (rw > rh ? `<path class="win" d="M${x} ${y + rh / 2}h${rw}"/>` : `<path class="win" d="M${x + rw / 2} ${y}v${rh}"/>`);
    const x0 = w[0] + at, y0 = w[1], s = y0 < 132 ? -1 : 1; // doors swing into the rooms off the corridor
    return `<path class="door" d="M${x0} ${y0}V${y0 + s * len}M${x0 + len} ${y0}A${len} ${len} 0 0 ${s > 0 ? 1 : 0} ${x0} ${y0 + s * len}"/>`;
  })).join('');
}

function grid() {
  const ax = AX_X.map((x, i) => `<path class="ax" d="M${x} 21V236"/><circle class="bub" cx="${x}" cy="14" r="6.5"/><text class="bt" x="${x}" y="16.5">${'ABCDEF'[i]}</text>`).join('')
    + AX_Y.map((y, i) => `<path class="ax" d="M21 ${y}H372"/><circle class="bub" cx="14" cy="${y}" r="6.5"/><text class="bt" x="14" y="${y + 2.5}">${i + 1}</text>`).join('');
  const top = AX_X.slice(1).map((x, i) => `<text class="dt" x="${(x + AX_X[i]) / 2}" y="28">${mm(x - AX_X[i])}</text>`).join('');
  const left = AX_Y.slice(1).map((y, i) => `<text class="dt" transform="translate(29 ${(y + AX_Y[i]) / 2}) rotate(-90)">${mm(y - AX_Y[i])}</text>`).join('');
  const ticks = AX_X.map(x => `M${x - 2} 32l4 -4`).join('') + AX_Y.map(y => `M29 ${y + 2}l4 -4`).join('');
  return `${ax}<path class="dl" d="M40 30H360M31 44V224${ticks}"/>${top}${left}`;
}

function fixtures(names: string[]) {
  const furn = FURN.map(([x, y, w, d]) => R([x, y, w, d], 'furn') + (d > 40 ? `<path class="furn" d="M${x} ${y + 9}h${w}"/>` : '')).join('');
  const { x, y, w, gap, steps, run } = STAIR, treads = Array.from({ length: steps + 1 }, (_, k) => `M${x} ${y + run * k}h${w}M${x + w + gap} ${y + run * k}h${w}`).join('');
  const [lx, ly, lw, lh] = LIFT;
  const rooms = ROOMS.map(([, , rw, rh, n, tx, ty]) =>
    `<text class="rm" x="${tx}" y="${ty}">${names[n] ?? ''}</text><text class="ar" x="${tx}" y="${ty + 8}">${(rw * rh * MM * MM / 1e6).toFixed(1)} m²</text>`).join('');
  return `${furn}<path class="furn" d="${treads}M${x + w + gap / 2} ${y}v${steps * run}M${x + w / 2} ${y + steps * run - 4}V${y + 4}m-3 5l3 -5l3 5"/>`
    + `${R(LIFT, 'furn')}<path class="furn" d="M${lx} ${ly}l${lw} ${lh}M${lx + lw} ${ly}l${-lw} ${lh}"/>${rooms}`;
}

function drawing(names: string[], title: string) {
  const walls = WALLS.flatMap(w => solids(w).map(([a, b]) => R(rect(w, a, b), 'wall'))).join('');
  const cols = COLS.map(([x, y]) => R([x - 4, y - 4, 8, 8], 'col')).join('');
  const north = `<g class="nrth" transform="translate(352 246)"><circle r="7"/><path d="M0 -6L3 4L0 2L-3 4Z"/></g>`;
  return `<svg viewBox="0 0 400 260">${grid()}${fixtures(names)}${walls}${cols}${openings()}<text class="ttl" x="40" y="250">${title}</text>${north}`
    + `<rect class="scan" x="0" y="0" width="0" height="260"/><line class="scanline" x1="0" y1="0" x2="0" y2="260"/>${MARKS.map(mark).join('')}</svg>`;
}

export function mountPlan(stage: HTMLElement, reduce: boolean) {
  const plan = stage.querySelector<HTMLElement>('.plan')!;
  plan.innerHTML = drawing((plan.dataset.rooms ?? '').toUpperCase().split('|'), (plan.dataset.title ?? '').toUpperCase());
  const svg = plan.querySelector('svg')!;
  const scan = plan.querySelector<SVGRectElement>('.scan')!, line = plan.querySelector<SVGLineElement>('.scanline')!;
  const marks = [...plan.querySelectorAll<SVGGElement>('.mk')];
  const rev = stage.querySelector<HTMLElement>('.pm-rev')!, find = stage.querySelector<HTMLElement>('.pm-find')!;
  const tally = stage.querySelector<HTMLElement>('.bim-tally')!;
  const steps = [...document.querySelectorAll<HTMLElement>('.drawings .steps li')];
  const words = { rev: rev.textContent ?? 'Rev 22', find: find.textContent ?? 'Findings · 0' };
  tally.innerHTML = `<li><b>IFC4</b><b class="tt">0</b></li>` + PER_FLOOR.map(([c]) => `<li><span>${c}</span><span>0</span></li>`).join('');
  const counts = [...tally.querySelectorAll<HTMLElement>('li span:last-child')], total = tally.querySelector<HTMLElement>('.tt')!;

  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  stage.prepend(canvas);
  let model: { update(p: number): void } | null = null, last = reduce ? 1 : 0;
  const map = () => {
    const s = svg.getBoundingClientRect(), c = canvas.getBoundingClientRect(), k = Math.min(s.width / 400, s.height / 260);
    return { W: c.width, H: c.height, k, cx: s.left - c.left + (s.width - 400 * k) / 2 + 200 * k, cy: s.top - c.top + (s.height - 260 * k) / 2 + 134 * k };
  };
  const io = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    io.disconnect();
    import('./bim3d').then(m => { model = m.mountBim(canvas, map); render(last); }).catch(() => canvas.remove());
  }, { rootMargin: '1200px 0px' });
  io.observe(stage);

  function render(p: number) {
    last = p;
    const sx = 400 * smooth(p / .3);
    scan.setAttribute('width', String(sx));
    line.setAttribute('x1', String(sx)); line.setAttribute('x2', String(sx));
    line.style.opacity = p > .3 ? '0' : '1';
    const fixed = p > .34;
    let open = 0;
    marks.forEach((m, i) => {
      const on = p > MARKS[i][3];
      m.style.opacity = String(on ? 1 - smooth((p - .4) / .06) : 0);
      m.classList.toggle('fixed', fixed);
      if (on && !fixed) open++;
    });
    rev.textContent = words.rev.replace(/\d+/, fixed ? '23' : '22');
    find.textContent = words.find.replace(/\d+/, String(open));
    find.className = `pm-find ${open ? 'bad' : fixed ? 'ok' : ''}`;
    // Rebuild: the 3D model takes over from the sheet at the same plan-view framing, then rises.
    canvas.style.opacity = String(model ? smooth((p - .44) / .06) : 0);
    plan.style.opacity = String(1 - (model ? smooth((p - .47) / .05) : 0));
    model?.update(p);
    const s = phase(p), built = s.floors.filter(v => v > .5).length, roof = s.roof > .5 ? 1 : 0;
    let sum = 0;
    PER_FLOOR.forEach(([c, n], i) => { const v = n * built + (c === 'IfcSlab' ? roof : 0); sum += v; counts[i].textContent = String(v); });
    total.textContent = sum.toLocaleString('en');
    tally.style.opacity = String(model ? smooth((p - .56) / .06) : 0);
    steps.forEach(st => st.classList.toggle('on', p >= Number(st.dataset.at)));
  }
  return render;
}
