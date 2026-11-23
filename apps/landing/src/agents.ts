import { createTimeline, stagger, onScroll } from 'animejs';

// Isometric school that an agent builds floor by floor next to the terminal.
const S = 22, CX = 210, CY = 262, W = 7, D = 4, H = 1.15, FLOORS = 6;
const FLAGGED = [1, 3, 4]; // floors whose facades fail the check, then get fixed
type V3 = [number, number, number];

const pt = ([x, y, z]: V3) => `${(CX + (x - y) * .866 * S).toFixed(1)},${(CY + (x + y) * .5 * S - z * S).toFixed(1)}`;
const poly = (pts: V3[], cls: string) => `<polygon class="${cls}" points="${pts.map(pt).join(' ')}"/>`;

function floor(k: number) {
  const b = k * H, t = b + H, x = W / 2, y = D / 2, m = b + H * .55;
  const left: V3[] = [[-x, y, b], [x, y, b], [x, y, t], [-x, y, t]];
  const right: V3[] = [[x, -y, b], [x, y, b], [x, y, t], [x, -y, t]];
  const top: V3[] = [[-x, -y, t], [x, -y, t], [x, y, t], [-x, y, t]];
  const win = `<path class="w" d="M${pt([-x * .85, y, m])}L${pt([x * .85, y, m])}M${pt([x, -y * .8, m])}L${pt([x, y * .8, m])}"/>`;
  const ov = FLAGGED.includes(k) ? poly(left, 'ov-bad') + poly(right, 'ov-bad') + poly(left, 'ov-ok') + poly(right, 'ov-ok') : '';
  return `<g class="fl">${poly(left, 'l')}${poly(right, 'r')}${poly(top, 't')}${win}${ov}</g>`;
}

export function agents(reduce: boolean) {
  const svg = document.querySelector<SVGSVGElement>('.iso');
  if (!svg) return;
  const plot = poly([[-6, -4.5, 0], [6, -4.5, 0], [6, 4.5, 0], [-6, 4.5, 0]], 'plot');
  const floors = Array.from({ length: FLOORS }, (_, k) => floor(k)).join('');
  svg.innerHTML = `${plot}${floors}<g transform="translate(350 64)"><g class="seal"><circle r="26"/><path d="M-11 0l7 7 14-14"/></g></g>`;
  if (reduce) return;

  // Terminal streams the tool calls; the iso school reacts to each one.
  const lines = [...document.querySelectorAll<HTMLElement>('.log li')];
  const at = (i: number) => i * 900;
  const tl = createTimeline({ loop: true, loopDelay: 2600, defaults: { ease: 'out(3)' }, autoplay: onScroll({ target: '.agent-stage' }) });
  tl.add(svg.querySelectorAll('.fl, .seal, .ov-bad, .ov-ok'), { opacity: 0, duration: 1 }, 0)
    .add(lines, { opacity: 0, duration: 1 }, 0)
    .add(lines[0], { opacity: [0, 1], clipPath: ['inset(0 100% 0 0)', 'inset(0 0% 0 0)'], duration: 1200, ease: 'steps(28)' }, 200);
  lines.slice(1).forEach((li, i) => tl.add(li, { opacity: [0, 1], x: [-8, 0], duration: 360 }, 1600 + at(i)));
  // generate_model (line 2) stacks the floors
  tl.add(svg.querySelectorAll('.fl'), { opacity: [0, 1], y: [-24, 0], duration: 420, delay: stagger(110) }, 1600 + at(1))
    .add(svg.querySelectorAll('.ov-bad'), { opacity: [0, 1], duration: 300, delay: stagger(60) }, 1600 + at(2))
    .add(svg.querySelectorAll('.ov-ok'), { opacity: [0, 1], duration: 400, delay: stagger(60) }, 1600 + at(3))
    .add(svg.querySelectorAll('.ov-bad'), { opacity: 0, duration: 400 }, 1600 + at(3))
    .add(svg.querySelector('.seal')!, { opacity: [0, 1], scale: [.4, 1], duration: 700, ease: 'outBack(2)' }, 1600 + at(5))
    .add(lines, { opacity: 0, duration: 500 }, 1600 + at(8) + 2400);
}
