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
const lights = [...document.querySelectorAll<HTMLElement>('.drawings, .proof, .kz')];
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
const BUILD_MS = 9000, SPIN = .00006;
const HUD_STEPS: [p: number, key: string][] = [[0, 'gen'], [.42, 'chk'], [.62, 'fix'], [.8, 'ok']];
function hero() {
  const canvas = $<HTMLCanvasElement>('.hero-3d');
  if (!canvas) return;
  const el = $('.h-el')!, find = $('.h-find')!, mhi = $('.h-mhi')!, st = $('.h-st')!;
  const labels = (st.dataset.steps ?? 'Generating|Checking|Fixing|Signed').split('|');
  const onState = (s: StoryState) => {
    el.textContent = fmt(s.elements, 0);
    find.textContent = String(s.findings);
    find.classList.toggle('bad', s.findings > 0);
    if (s.mhi !== null) mhi.textContent = fmt(s.mhi, 1);
    mhi.classList.toggle('ok', (s.mhi ?? 0) > 96);
  };
  import('./story').then(({ mountStory }) => {
    let render: (p: number, spin?: number) => void;
    try { render = mountStory(canvas, onState); } catch { canvas.remove(); return; }
    let visible = true, t0 = -1, raf = 0, step = -1;
    const frame = (now: number) => {
      raf = 0;
      if (!visible) return;
      if (t0 < 0) t0 = now;
      const t = now - t0, p = reduce ? 1 : clamp01(t / BUILD_MS);
      render(p, reduce ? 0 : Math.max(0, t - BUILD_MS) * SPIN);
      const k = HUD_STEPS.filter(([at]) => p >= at).length - 1;
      if (k !== step) { step = k; st.textContent = labels[k]; st.classList.toggle('ok', k === 3); }
      if (!reduce) raf = requestAnimationFrame(frame);
    };
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible && !raf) raf = requestAnimationFrame(frame); }).observe(canvas);
  });
}

// Drawings: sticky scrub driven by scroll progress through the tall section.
function drawings() {
  const sec = $('.drawings'), stage = $('.plan-stage');
  if (!sec || !stage) return;
  const render = mountPlan(stage);
  if (reduce) { render(1); return; }
  let q = false;
  const tick = () => { q = false; const r = sec.getBoundingClientRect(); render(clamp01(-r.top / (r.height - innerHeight))); };
  addEventListener('scroll', () => { if (!q) { q = true; requestAnimationFrame(tick); } }, { passive: true });
  tick();
}

// Twin: a wireframe layer wipes across the photo as it scrolls through the viewport.
function twin() {
  const stage = $('.twin-stage'), wire = $<SVGSVGElement>('.wire');
  if (!stage || !wire) return;
  const rows = Array.from({ length: 26 }, (_, i) => `<line class="gr" x1="0" y1="${i * 42}" x2="1600" y2="${i * 42}"/>`).join('');
  const cols = Array.from({ length: 39 }, (_, i) => `<line class="gr" x1="${i * 42}" y1="0" x2="${i * 42}" y2="1067"/>`).join('');
  // Tower trace in photo pixels (1600 x 1067): crown box, then the main block with a line per floor.
  const floors = Array.from({ length: 17 }, (_, i) => `<line x1="850" y1="${640 + i * 24}" x2="1140" y2="${640 + i * 24}"/>`).join('');
  const posts = [850, 908, 966, 1024, 1082, 1140].map(x => `<line x1="${x}" y1="640" x2="${x}" y2="1040"/>`).join('');
  wire.innerHTML = rows + cols + `<path d="M840 470H1160V640H840Z M1105 300V470 M780 330H1240"/>` + floors + posts;
  new IntersectionObserver(([e]) => stage.classList.toggle('live', e.isIntersecting), { threshold: .4 }).observe(stage);
  if (reduce) return;
  let q = false;
  const tick = () => {
    q = false;
    const r = stage.getBoundingClientRect(), p = clamp01((innerHeight - r.top) / (innerHeight + r.height));
    stage.style.setProperty('--wipe', `${(85 - p * 70).toFixed(1)}%`);
  };
  addEventListener('scroll', () => { if (!q) { q = true; requestAnimationFrame(tick); } }, { passive: true });
  tick();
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
