import { createTimeline, stagger, onScroll } from 'animejs';

// Isometric school that an "agent" builds floor by floor next to the terminal log.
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

  const q = (s: string) => svg.querySelectorAll(s);
  const lines = [...document.querySelectorAll('.term-log li')];
  const seal = svg.querySelector('.seal')!, plotEl = svg.querySelector('.plot')!;
  const tl = createTimeline({ loop: true, loopDelay: 1200, defaults: { ease: 'out(3)' }, autoplay: onScroll({ target: '.agent-stage' }) });
  const line = (i: number, at: string | number) => tl.add(lines[i], { opacity: [0, 1], x: [-8, 0], duration: 350 }, at);
  line(0, 0);
  line(1, '+=700'); tl.add(plotEl, { opacity: [0, 1], duration: 600 }, '<<');
  line(2, '+=500'); tl.add(q('.fl'), { opacity: [0, 1], y: [-30, 0], duration: 420, delay: stagger(260) }, '<<');
  line(3, '+=500'); tl.add(q('.ov-bad'), { opacity: [0, .8], duration: 300, delay: stagger(80) }, '<<');
  line(4, '+=900'); tl.add(q('.ov-bad'), { opacity: [.8, 0], duration: 400 }, '<<').add(q('.ov-ok'), { opacity: [0, .7, 0], duration: 1400 }, '<<');
  line(5, '+=700');
  line(6, '+=600'); tl.add(seal, { opacity: [0, 1], scale: [.4, 1], duration: 800, ease: 'outElastic(1, .6)' }, '<<');
  tl.add([...lines, ...q('.fl'), seal, plotEl], { opacity: 0, duration: 500 }, '+=2600');
}
