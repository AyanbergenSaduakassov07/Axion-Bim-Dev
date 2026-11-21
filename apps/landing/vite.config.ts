import { defineConfig, type Plugin } from 'vite';
import rows from './i18n';

const SITE = 'https://axiomlabs.pages.dev';
const LANGS = ['en', 'ru', 'kk'] as const;
type Lang = (typeof LANGS)[number];
const path = (l: Lang) => (l === 'en' ? '/' : `/${l}/`);
const quotes = (s: string) => s.split('"').length;

// Fail fast on copy that would break attributes or the no-dash style rule.
for (const r of rows) for (const t of r.slice(1)) {
  if (quotes(t) !== quotes(r[0])) throw new Error(`i18n: quote count differs: ${t}`);
  if (/[–—]/.test(t)) throw new Error(`i18n: em/en dash in: ${t}`);
}
const sorted = [...rows].sort((a, b) => b[0].length - a[0].length);

function localize(html: string, l: Lang) {
  const url = SITE + path(l);
  const alt = LANGS.map(x => `<link rel="alternate" hreflang="${x}" href="${SITE}${path(x)}">`).join('\n')
    + `\n<link rel="alternate" hreflang="x-default" href="${SITE}/">\n`;
  return html
    .replace('<html lang="en">', `<html lang="${l}">`)
    .replace(`<link rel="canonical" href="${SITE}/">`, `<link rel="canonical" href="${url}">`)
    .replace(`<meta property="og:url" content="${SITE}/">`, `<meta property="og:url" content="${url}">`)
    .replace('</head>', `${alt}</head>`)
    .replace(`data-l="${l}"`, `data-l="${l}" aria-current="page"`);
}

// Emits /ru/index.html and /kk/index.html from the built English page. Build only: dev serves EN.
function i18n(): Plugin {
  return {
    name: 'axiom-i18n',
    apply: 'build',
    enforce: 'post',
    generateBundle(_, bundle) {
      const page = bundle['index.html'];
      if (!page || page.type !== 'asset') throw new Error('i18n: index.html not in bundle');
      const src = String(page.source);
      const stale = rows.filter(r => !src.includes(r[0])).map(r => r[0]);
      if (stale.length) throw new Error(`i18n: keys not found in index.html:\n${stale.join('\n')}`);
      page.source = localize(src, 'en');
      LANGS.slice(1).forEach((l, i) => {
        const html = sorted.reduce((h, r) => h.split(r[0]).join(r[i + 1]), src);
        this.emitFile({ type: 'asset', fileName: `${l}/index.html`, source: localize(html, l) });
      });
    },
  };
}

export default defineConfig({ plugins: [i18n()] });
