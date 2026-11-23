import { animate, stagger, splitText, onScroll, utils } from 'animejs';
import type { StoryState } from './story';
import { agents } from './agents';
import { mountPlan } from './plan';

const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector<T>(s);
const LOCALE = document.documentElement.lang === 'en' ? 'en-US' : document.documentElement.lang;
const fmt = (v: number, dec: number) => v.toLocaleString(LOCALE, { minimumFractionDigits: dec, maximumFractionDigits: dec });
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

// Nav background, light-section flip and the section rail, all from one rAF-throttled scroll handler.
const navWrap = $('.nav-wrap')!, rail = $('.rail');
const lights = [...document.querySelectorAll<HTMLElement>('.drawings, .product, .roles, .kz')];
const secs = [...document.querySelectorAll<HTMLAnchorElement>('.rail a')].map(a => ({ a, el: document.getElementById(a.dataset.sec!)! }));
let navQueued = false;
const onScrollTick = () => {
  navQueued = false;
  const over = (el: HTMLElement, y: number) => { const r = el.getBoundingClientRect(); return r.top < y && r.bottom > y; };
  navWrap.classList.toggle('scrolled', scrollY > 40);
  navWrap.classList.toggle('on-light', lights.some(el => over(el, 36)));
  const mid = innerHeight / 2, cur = secs.find(s => over(s.el, mid));
  secs.forEach(s => s.a.classList.toggle('cur', s === cur));
  rail?.classList.toggle('on', !!cur);
  rail?.style.setProperty('color', lights.some(el => over(el, mid)) ? 'var(--ink)' : '');
};
addEventListener('scroll', () => { if (!navQueued) { navQueued = true; requestAnimationFrame(onScrollTick); } }, { passive: true });
onScrollTick();

// Pause the marquee while it is off-screen.
const pauser = new IntersectionObserver(es => es.forEach(e => ((e.target as HTMLElement).style.animationPlayState = e.isIntersecting ? 'running' : 'paused')));
document.querySelectorAll('.track').forEach(el => pauser.observe(el));

function intro() {
  const h1 = $('.hero h1')!;
  const { chars } = splitText(h1, { chars: { wrap: 'clip' } });
  h1.classList.add('split');
  animate(chars, { y: ['110%', '0%'], duration: 1100, ease: 'out(4)', delay: stagger(18, { start: 100 }) });
  animate('.hero .fade', { opacity: [0, 1], y: [16, 0], duration: 900, ease: 'out(3)', delay: stagger(110, { start: 600 }) });
}

function reveals() {
  utils.$('[data-reveal]').forEach(el => animate(el, {
    opacity: [0, 1], y: [28, 0], duration: 900, ease: 'out(3)',
    autoplay: onScroll({ target: el, enter: 'bottom-=60 top', sync: 'play', repeat: false }),
  }));
}

function counters() {
  utils.$('[data-count]').forEach(el => {
    const to = Number(el.dataset.count), from = Number(el.dataset.from ?? 0), dec = Number(el.dataset.dec ?? 0);
    const suffix = el.dataset.suffix ?? '';
    const o = { v: from };
    el.textContent = fmt(from, dec) + suffix;
    animate(o, {
      v: to, duration: 1800, ease: 'out(4)',
      onUpdate: () => { el.textContent = fmt(o.v, dec) + suffix; },
      autoplay: onScroll({ target: el, enter: 'bottom-=40 top', sync: 'play', repeat: false }),
    });
  });
}

// Hero: the building assembles over BUILD_MS, gets flagged, fixed and signed, then orbits slowly.
const BUILD_MS = 16000, SPIN = .00006;
const HUD_STEPS: [p: number, key: string][] = [[0, 'gen'], [.5, 'chk'], [.62, 'fix'], [.8, 'ok']];
// Engineering readouts follow the audit: overstressed members before the fix, signed values after.
const UTIL = Array.from({ length: 24 }, (_, k) => .38 + .3 * Math.abs(Math.sin(k * 2.3)) + (k % 7 === 3 ? .2 : 0));
const LVL_DX = 92;
function hero() {
  const canvas = $<HTMLCanvasElement>('.hero-3d');
  if (!canvas) return;
  const el = $('.h-el')!, find = $('.h-find')!, mhi = $('.h-mhi')!, st = $('.h-st')!;
  const ut = $('.h-ut')!, drift = $('.h-drift')!, bcf = $('.h-bcf')!;
  const bars = [...document.querySelectorAll<HTMLElement>('.util i')];
  const lvls = $('.lvls')!, lvlItems = [...lvls.querySelectorAll<HTMLElement>('li')];
  const cmdRow = $('.hud-cmd')!, cmd = $('.h-cmd')!, pct = $('.h-pct')!, cmds = (cmd.dataset.steps ?? '').split('|');
  const labels = (st.dataset.steps ?? 'Generating|Checking|Fixing|Signed').split('|');
  let total = 1;
  const onState = (s: StoryState) => {
    const built = Math.min(1, s.elements / total), signed = (s.mhi ?? 0) > 96, bad = s.findings > 0;
    el.textContent = fmt(s.elements, 0);
    find.textContent = String(s.findings);
    find.classList.toggle('bad', bad);
    if (s.mhi !== null) mhi.textContent = fmt(s.mhi, 1);
    mhi.classList.toggle('ok', signed);
    ut.textContent = (bad ? 1.14 : signed ? .86 : .74 * built).toFixed(2);
    drift.textContent = bad ? 'H/310' : signed ? 'H/520' : 'H/480';
    bcf.textContent = String(s.findings);
    for (const e of [ut, drift]) { e.classList.toggle('bad', bad); e.classList.toggle('ok', signed); }
    bars.forEach((b, k) => {
      const hot = bad && k % 7 === 3;
      b.style.setProperty('--u', String((hot ? 1 : signed ? Math.min(UTIL[k], .86) : UTIL[k]) * built));
      b.classList.toggle('hi', hot); b.classList.toggle('ok', signed);
    });
  };
  import('./story').then(({ mountStory, CMD_AT }) => {
    let cmdK = -1;
    let story: ReturnType<typeof mountStory>;
    try { story = mountStory(canvas, onState); } catch (e) { console.error('hero', e); canvas.remove(); return; }
    total = story.members;
    let visible = true, t0 = -1, raf = 0, step = -1;
    const frame = (now: number) => {
      raf = 0;
      if (!visible) return;
      if (t0 < 0) t0 = now;
      const t = now - t0, p = reduce ? 1 : clamp01(t / BUILD_MS);
      story.render(p, reduce ? 0 : Math.max(0, t - BUILD_MS) * SPIN);
      lvls.classList.toggle('on', p > .45);
      for (const li of lvlItems) {
        const { x, y } = story.project(Number(li.dataset.y));
        li.style.transform = `translate(${(x + LVL_DX).toFixed(1)}px, ${(y - 5).toFixed(1)}px)`;
      }
      const c = CMD_AT.filter(at => p >= at).length - 1;
      if (c !== cmdK) { cmdK = c; cmd.textContent = cmds[c] ?? ''; cmdRow.classList.toggle('done', c === CMD_AT.length - 1); }
      const prog = clamp01(p / .8);
      pct.textContent = `${Math.round(prog * 100)}%`; cmdRow.style.setProperty('--p', prog.toFixed(3));
      const k = HUD_STEPS.filter(([at]) => p >= at).length - 1;
      if (k !== step) { step = k; st.textContent = labels[k]; st.classList.toggle('ok', k === 3); }
      if (!reduce) raf = requestAnimationFrame(frame);
    };
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible && !raf) raf = requestAnimationFrame(frame); }).observe(canvas);
  }).catch(e => { console.error('hero', e); canvas.remove(); }); // chunk failed to load (offline, stale deploy)
}

// Drawings: sticky scrub driven by scroll progress through the tall section.
function drawings() {
  const sec = $('.drawings'), stage = $('.plan-stage');
  if (!sec || !stage) return;
  const render = mountPlan(stage, reduce);
  if (reduce) { render(1); return; }
  let q = false;
  const tick = () => { q = false; const r = sec.getBoundingClientRect(); render(clamp01(-r.top / (r.height - innerHeight))); };
  addEventListener('scroll', () => { if (!q) { q = true; requestAnimationFrame(tick); } }, { passive: true });
  tick();
}

// Twin: load the x-ray tower only when the section comes near.
function twin() {
  const stage = $('.twin-stage');
  if (!stage) return;
  const io = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    io.disconnect();
    import('./twin').then(m => m.twin(reduce)).catch(e => { console.error('twin', e); stage.querySelector('canvas')?.remove(); });
  }, { rootMargin: '600px 0px' });
  io.observe(stage);
}

// Product screenshots: accessible tabs (arrow keys move between them).
function tabs() {
  const tabEls = [...document.querySelectorAll<HTMLButtonElement>('.br-tabs [role=tab]')];
  const pick = (i: number, focus = false) => tabEls.forEach((t, k) => {
    const on = k === i, panel = document.getElementById(t.getAttribute('aria-controls')!)!;
    t.setAttribute('aria-selected', String(on)); t.tabIndex = on ? 0 : -1;
    panel.hidden = !on; panel.classList.toggle('on', on);
    if (on && focus) t.focus();
  });
  tabEls.forEach((t, i) => {
    t.addEventListener('click', () => pick(i));
    t.addEventListener('keydown', e => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (d) pick((i + d + tabEls.length) % tabEls.length, true);
    });
  });
}

// CTA background: a drawing sheet (grid, axes, tower elevation and plan) instead of a photo.
function blueprint() {
  const svg = $<SVGSVGElement>('.bp');
  if (!svg) return;
  const grid = Array.from({ length: 41 }, (_, i) => `M${i * 40} 0V900`).join('') + Array.from({ length: 23 }, (_, i) => `M0 ${i * 40}H1600`).join('');
  const axes = 'ABCDEF'.split('').map((c, i) => { const x = 1240 + i * 56; return `<path class="ax" d="M${x} 96V820"/><circle cx="${x}" cy="80" r="14"/><text x="${x}" y="85">${c}</text>`; }).join('');
  const levels = Array.from({ length: 19 }, (_, i) => { const y = 780 - i * 34; return `<path d="M${1270 + i * 1.5} ${y}H${1490 - i * 1.5}"/>`; }).join('');
  const marks = [[780, '+0.000'], [508, '+28.800'], [168, '+64.800']].map(([y, t]) => `<path class="dim" d="M1500 ${y}H1560"/><text class="l" x="1566" y="${Number(y) + 4}">${t}</text>`).join('');
  const plan = Array.from({ length: 6 }, (_, k) => { const r = 110 - k * 14, a = k * 9; return `<rect x="${-r}" y="${-r}" width="${2 * r}" height="${2 * r}" rx="${r * .45}" transform="rotate(${a})"/>`; }).join('');
  svg.innerHTML = `<path class="gr" d="${grid}"/><g transform="translate(-150 0)">${axes}<path class="tw" d="M1270 780L1300 150H1460L1490 780Z"/>${levels}${marks}<path class="dim" d="M1270 840H1490M1270 832V848M1490 832V848"/><text class="l" x="1380" y="864">64 000</text></g><g class="pl" transform="translate(930 640)">${plan}<path class="ax" d="M-160 0H160M0 -160V160"/></g><text class="l" x="830" y="820">LEVEL 27 · PLAN · 1:200</text><text class="l" x="200" y="120">A-001 · AXIOM · REV 2 · SIGNED</text>`;
}

const LOADER_MS = 2300;
function loader(done: () => void) {
  const root = document.documentElement;
  const el = $('.loader'), group = $('.ld-in'), brand = $('.nav .brand');
  const finish = () => { root.classList.remove('ld'); el?.remove(); };
  if (!root.classList.contains('ld') || !el || !group || !brand) { finish(); done(); return; }
  try { sessionStorage.setItem('ax_intro', '1'); } catch { /* private mode: replay is fine */ }
  // Module loaded after the CSS fallback already hid the overlay: skip the flight.
  if (performance.now() > 4500) { finish(); done(); return; }
  setTimeout(() => {
    const a = group.getBoundingClientRect(), b = brand.getBoundingClientRect();
    animate(group, {
      x: b.left + b.width / 2 - (a.left + a.width / 2),
      y: b.top + b.height / 2 - (a.top + a.height / 2),
      scale: b.width / a.width, duration: 750, ease: 'inOut(4)',
    }).then(finish);
    animate(el, { backgroundColor: 'rgba(15,17,16,0)', duration: 600, delay: 150, ease: 'out(2)' });
    setTimeout(done, 250);
  }, Math.max(0, LOADER_MS - performance.now()));
}

if (!reduce) {
  document.documentElement.classList.add('js-anim');
  loader(intro);
  reveals();
  counters();
}
hero();
agents(reduce);
drawings();
twin();
tabs();
blueprint();

// Pilot form posts to the Pages Function; without JS it still submits and gets a redirect.
function pilotForm() {
  const form = $<HTMLFormElement>('.pilot-form');
  if (!form) return;
  const ok = form.querySelector<HTMLElement>('.pf-ok')!, err = form.querySelector<HTMLElement>('.pf-err')!;
  const btn = form.querySelector<HTMLButtonElement>('button')!;
  const show = (good: boolean) => { ok.hidden = !good; err.hidden = good; };
  const q = new URLSearchParams(location.search).get('pilot');
  if (q) show(q === 'ok');
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const data = new FormData(form);
    data.set('lang', document.documentElement.lang);
    data.set('el', String(Math.round(performance.now()))); // ms since load; server drops sub-human fills
    btn.disabled = true;
    try {
      const r = await fetch(form.action, { method: 'POST', body: data, headers: { accept: 'application/json' } });
      show(r.ok);
      if (r.ok) form.reset();
    } catch {
      show(false);
    } finally {
      btn.disabled = false;
    }
  });
}

pilotForm();
