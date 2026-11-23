import { createHash } from 'node:crypto';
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

// Strict CSP: every executable inline script is pinned by hash, so no 'unsafe-inline' anywhere.
function headers(pages: string[]) {
  const hashes = new Set<string>();
  for (const p of pages) for (const [, attrs, body] of p.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)) {
    if (/\bsrc=|application\/ld\+json/.test(attrs)) continue;
    hashes.add(`'sha256-${createHash('sha256').update(body).digest('base64')}'`);
  }
  const csp = [
    "default-src 'none'", `script-src 'self' ${[...hashes].join(' ')}`, "style-src 'self' https://fonts.googleapis.com", "style-src-attr 'unsafe-inline'", // anime splitText writes style attributes
    "font-src https://fonts.gstatic.com", "img-src 'self' data:", "connect-src 'self'", "form-action 'self'",
    "frame-ancestors 'none'", "base-uri 'none'", "manifest-src 'self'", 'upgrade-insecure-requests',
  ].join('; ');
  return `/*
  Content-Security-Policy: ${csp}
  Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Resource-Policy: same-origin
  X-Permitted-Cross-Domain-Policies: none

/assets/*
  Cache-Control: public, max-age=31536000, immutable
`;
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
      const pages = [page.source];
      LANGS.slice(1).forEach((l, i) => {
        const html = localize(sorted.reduce((h, r) => h.split(r[0]).join(r[i + 1]), src), l);
        pages.push(html);
        this.emitFile({ type: 'asset', fileName: `${l}/index.html`, source: html });
      });
      this.emitFile({ type: 'asset', fileName: '_headers', source: headers(pages) });
    },
  };
}

export default defineConfig({ plugins: [i18n()] });
