// Claude Code session replica: each tool call drives the 3D tower next to it.
// Times in ms on a looping clock; the DOM holds the (translated) lines, JS only reveals them.
const LOOP = 17500, TYPE = [300, 2300] as const;
const FLAGGED = [5, 9, 13, 17, 21, 24, 28, 31, 34];
// [start, result] per .cc-log item after the prompt; result=start for plain replies
const STEPS: [number, number][] = [[2600, 2600], [3300, 4200], [4600, 9000], [9400, 10300], [10800, 11800], [12300, 13000], [13600, 13600]];
const BUILD = [4600, 9000] as const, FLAG = [9400, 10200] as const, FIX = [10800, 11800] as const, SIGN = 13000;
const VERBS = ['Converting', 'Generating', 'Checking', 'Fixing', 'Certifying'];
const HV = 0xFF5B1F, OK = 0x9BD15A;

const lerp01 = (t: number, [a, b]: readonly [number, number]) => Math.min(1, Math.max(0, (t - a) / (b - a)));

export function agents(reduce: boolean) {
  const root = document.querySelector<HTMLElement>('.cc');
  const canvas = document.querySelector<HTMLCanvasElement>('.agent-3d canvas');
  if (!root || !canvas) return;
  root.classList.add('js');
  const items = [...root.querySelectorAll<HTMLElement>('.cc-log > li')];
  const typed = root.querySelector<HTMLElement>('.cc-typed')!;
  const full = typed.textContent ?? '';
  const spin = root.querySelector<HTMLElement>('.cc-spin')!, verb = root.querySelector<HTMLElement>('.cc-verb')!;
  const hud = document.querySelector<HTMLElement>('.agent-hud')!;
  const [hFloors, hFind, hMhi] = [...hud.querySelectorAll<HTMLElement>('b')];
  const view = () => ({ dist: innerWidth < 900 ? 340 : 330, shiftX: 0, shiftY: .02 });

  let tower: import('./tower').Tower | null = null;
  let t0 = 0, visible = false, raf = 0;

  function paint(t: number) {
    typed.textContent = full.slice(0, Math.round(full.length * lerp01(t, TYPE)));
    root!.classList.toggle('typed', t >= TYPE[1]);
    items[0].classList.toggle('on', t >= TYPE[0]);
    let running = -1;
    items.slice(1).forEach((li, i) => {
      const [s, r] = STEPS[i];
      li.classList.toggle('on', t >= s);
      li.classList.toggle('done', t >= r);
      if (t >= s && t < r) running = i;
    });
    spin.classList.toggle('on', running > 0);
    if (running > 0) verb.textContent = `${VERBS[running - 1]}… (${Math.floor((t - STEPS[running][0]) / 1000)}s · esc to interrupt)`;

    const floors = 36 * lerp01(t, BUILD);
    let open = 0;
    FLAGGED.forEach((f, k) => {
      const red = t >= FLAG[0] + k * 80, fixed = t >= FIX[0] + k * 100;
      if (red && !fixed) open++;
      tower?.tint(f, fixed ? (t < SIGN + 800 ? OK : null) : red ? HV : null);
    });
    hFloors.textContent = `${Math.floor(floors)}/36`;
    hFind.textContent = String(open);
    hFind.parentElement!.classList.toggle('bad', open > 0);
    hMhi.textContent = t >= SIGN ? '97.2' : t >= FLAG[1] ? '84.0' : '·';
    hud.classList.toggle('signed', t >= SIGN);
    if (tower) { tower.setFloors(floors); tower.render(-.6 + t * .00005); }
  }

  function loop(now: number) {
    if (!t0) t0 = now;
    paint((now - t0) % LOOP);
    if (visible) raf = requestAnimationFrame(loop);
  }

  paint(reduce ? LOOP - 1 : 0);
  import('./tower').then(({ mountTower }) => {
    tower = mountTower(canvas, 'solid', view);
    if (reduce) { paint(LOOP - 1); return; }
    paint(0);
    new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      cancelAnimationFrame(raf);
      if (visible) { t0 = 0; raf = requestAnimationFrame(loop); }
    }, { threshold: .25 }).observe(root.closest('.agent-stage')!);
  }).catch(() => canvas.remove());
}
