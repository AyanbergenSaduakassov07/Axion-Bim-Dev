import { animate, stagger, splitText, onScroll, svg, createAnimatable, utils } from 'animejs';
import type { StoryState } from './story';
import { agents } from './agents';

const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector<T>(s);
const LOCALE = document.documentElement.lang === 'en' ? 'en-US' : document.documentElement.lang;
const fmt = (v: number, dec: number) => v.toLocaleString(LOCALE, { minimumFractionDigits: dec, maximumFractionDigits: dec });

// Liquid-glass refraction: only Chromium supports url() filters in backdrop-filter.
const brands = (navigator as Navigator & { userAgentData?: { brands: { brand: string }[] } }).userAgentData?.brands ?? [];
if (brands.some(b => b.brand === 'Chromium')) document.documentElement.classList.add('lg-refract');

// Nav state + pointer-tracked specular highlight on glass.
const darks = [...document.querySelectorAll<HTMLElement>('.story, .twin, .agents')];
let navQueued = false;
const navState = () => {
  navQueued = false;
  const root = document.documentElement;
  root.classList.toggle('scrolled', scrollY > 40);
  // nav flips to dark glass while a dark section sits under it
  root.classList.toggle('nav-dark', darks.some(d => { const r = d.getBoundingClientRect(); return r.top < 40 && r.bottom > 40; }));
};
addEventListener('scroll', () => { if (!navQueued) { navQueued = true; requestAnimationFrame(navState); } }, { passive: true });

// Pause infinite CSS animations (aurora, chips, marquee) while they are off-screen.
const pauser = new IntersectionObserver(es => es.forEach(e => e.target.classList.toggle('off', !e.isIntersecting)));
document.querySelectorAll('.hero, .cta, .marquee').forEach(el => pauser.observe(el));
document.addEventListener('pointermove', e => {
  const el = (e.target as Element).closest<HTMLElement>('.glass, .glass-light, .glass-dark');
  if (!el) return;
  const r = el.getBoundingClientRect();
  el.style.setProperty('--mx', `${e.clientX - r.left}px`);
  el.style.setProperty('--my', `${e.clientY - r.top}px`);
}, { passive: true });

function intro() {
  const { chars } = splitText('.hero h1', { chars: { wrap: 'clip' } });
  animate(chars, { y: ['110%', '0%'], rotate: [6, 0], duration: 1100, ease: 'out(4)', delay: stagger(24, { start: 120 }) });
  animate('.hero .fade', { opacity: [0, 1], y: [18, 0], filter: ['blur(10px)', 'blur(0px)'], duration: 1000, ease: 'out(3)', delay: stagger(110, { start: 520 }) });
  animate('.hero .chip', { scale: [.6, 1], opacity: [0, 1], duration: 900, ease: 'outElastic(1, .7)', delay: stagger(140, { start: 1300 }) });

  const frame = $('.hero-frame');
  if (frame && matchMedia('(pointer: fine)').matches) {
    const tilt = createAnimatable(frame, { rotateX: 700, rotateY: 700, ease: 'out(3)' });
    addEventListener('pointermove', e => {
      tilt.rotateY((e.clientX / innerWidth - .5) * 7);
      tilt.rotateX(-(e.clientY / innerHeight - .5) * 5);
    }, { passive: true });
  }
}

function reveals() {
  utils.$('[data-reveal]').forEach(el => animate(el, {
    opacity: [0, 1], y: [24, 0], duration: 800, ease: 'out(3)',
    autoplay: onScroll({ target: el, enter: 'bottom-=60 top', sync: 'play', repeat: false }),
  }));
  animate('.bento .card', {
    opacity: [0, 1], y: [40, 0], scale: [.96, 1], duration: 900, ease: 'out(4)', delay: stagger(70),
    autoplay: onScroll({ target: '.bento', enter: 'bottom-=80 top', sync: 'play', repeat: false }),
  });
  // Engine illustrations draw themselves once.
  utils.$('.engine').forEach(el => animate(svg.createDrawable(el.querySelectorAll('.draw')), {
    draw: ['0 0', '0 1'], duration: 1400, ease: 'inOut(3)', delay: stagger(250, { start: 200 }),
    autoplay: onScroll({ target: el, enter: 'bottom-=60 top', sync: 'play', repeat: false }),
  }));
  // Lifecycle rail draws itself as you scroll past it.
  animate(svg.createDrawable('.rail-line'), { draw: ['0 0', '0 1'], ease: 'linear', autoplay: onScroll({ target: '.rail', enter: 'bottom top', leave: 'center top', sync: true }) });
  animate('.rail-steps li', { opacity: [.25, 1], y: [10, 0], ease: 'linear', delay: stagger(120), autoplay: onScroll({ target: '.rail', enter: 'bottom top', leave: 'center top', sync: true }) });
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

function story() {
  const root = $('.story'), canvas = $<HTMLCanvasElement>('.story canvas');
  if (!root || !canvas) return;
  const chapters = [...root.querySelectorAll<HTMLElement>('.chapter')];
  const dots = [...root.querySelectorAll('.dots li')];
  const typed = $('.typed'), cert = $('.cert');
  const mFind = $('.m-find'), mMhi = $('.m-mhi'), mEl = $('.m-el');
  const text = typed?.dataset.text ?? '';

  const onState = (s: StoryState) => {
    if (mFind) { mFind.textContent = String(s.findings); mFind.classList.toggle('bad', s.findings > 0); }
    if (mMhi) { mMhi.textContent = s.mhi === null ? '·' : fmt(s.mhi, 1); mMhi.classList.toggle('good', (s.mhi ?? 0) > 95); }
    if (mEl) mEl.textContent = String(s.elements);
  };
  let render: ((p: number) => void) | null = null;
  // three.js loads only when the story approaches the viewport
  const lazy = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    lazy.disconnect();
    import('./story')
      .then(m => { render = m.mountStory(canvas, onState); })
      .catch(() => document.documentElement.classList.add('no-webgl'));
  }, { rootMargin: '100% 0px' });
  lazy.observe(root);

  const progress = () => {
    const r = root.getBoundingClientRect();
    return Math.min(1, Math.max(0, -r.top / (r.height - innerHeight)));
  };
  let visible = false;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(root);
  const pin = root.querySelector<HTMLElement>('.story-pin');
  pin?.addEventListener('pointermove', e => { pin.style.setProperty('--sx', `${e.clientX}px`); pin.style.setProperty('--sy', `${e.clientY}px`); }, { passive: true });

  let lastP = -1, drawnP = -1;
  const tick = () => {
    requestAnimationFrame(tick);
    if (!visible) return;
    const p = progress();
    // WebGL draws only when scroll progress changes (resizes redraw inside story.ts)
    if (render && p !== drawnP) { render(p); drawnP = p; }
    if (p === lastP) return;
    lastP = p;
    chapters.forEach((c, i) => {
      const on = p >= Number(c.dataset.from) && p < Number(c.dataset.to);
      c.classList.toggle('on', on);
      dots[i]?.classList.toggle('on', on);
    });
    if (typed) typed.textContent = text.slice(0, Math.round(text.length * Math.min(1, p / .15)));
    cert?.classList.toggle('on', p > .86);
    pin?.classList.toggle('cert-on', p > .86);
  };
  requestAnimationFrame(tick);
}

// Intro loader: CSS assembles the logo, then it flies into the nav brand and the hero starts.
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
    animate(el, { backgroundColor: 'rgba(245,245,247,0)', duration: 600, delay: 150, ease: 'out(2)' });
    setTimeout(done, 250);
  }, Math.max(0, LOADER_MS - performance.now()));
}

if (!reduce) {
  document.documentElement.classList.add('js-anim');
  loader(intro);
  reveals();
  counters();
}
agents(reduce);
story();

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
