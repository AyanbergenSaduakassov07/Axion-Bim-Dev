// Pilot request validation, shared by the Pages Function and its test.
export type Pilot = { email: string; name: string; company: string; message: string; lang: string };
export type Parsed = { ok: true; data: Pilot } | { ok: false; error: string; spam?: boolean };

const LIMITS = { email: 200, name: 120, company: 160, message: 2000 } as const;
// Unicode letters allowed (Cyrillic domains are real); quotes, brackets and separators are not.
const EMAIL = /^[^\s@<>"'(),;:\\[\]]+@[\p{L}\p{N}-]+(\.[\p{L}\p{N}-]+)*\.\p{L}{2,}$/u;
const LANGS = new Set(['en', 'ru', 'kk']);
// C0/C1 controls (newline and tab handled separately), zero width and bidi override characters
const INVISIBLE = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F​-‏‪-‮⁠-⁩﻿]/g;
const MIN_FILL_MS = 1500; // a person cannot read and fill the form faster; only sent when JS ran

const clean = (v: string, multiline: boolean) => {
  const s = v.normalize('NFC').replace(INVISIBLE, '');
  return (multiline ? s.replace(/\r\n?/g, '\n') : s.replace(/[\r\n\t]+/g, ' ')).trim();
};
// Leading = + - @ turns a cell into a formula when the table is exported to a spreadsheet.
const inert = (s: string) => (/^[=+\-@]/.test(s) ? `'${s}` : s);
const field = (f: FormData, k: string, multiline = false) => clean(String(f.get(k) ?? ''), multiline);

export function parsePilot(f: FormData): Parsed {
  if (field(f, 'website')) return { ok: false, error: 'spam', spam: true };
  const el = field(f, 'el');
  if (el && !(Number(el) >= MIN_FILL_MS)) return { ok: false, error: 'spam', spam: true };
  const lang = field(f, 'lang');
  const data: Pilot = {
    email: field(f, 'email').toLowerCase(),
    name: inert(field(f, 'name')),
    company: inert(field(f, 'company')),
    message: inert(field(f, 'message', true)),
    lang: LANGS.has(lang) ? lang : 'en',
  };
  for (const [k, max] of Object.entries(LIMITS)) {
    if (data[k as keyof typeof LIMITS].length > max) return { ok: false, error: k };
  }
  if (!EMAIL.test(data.email)) return { ok: false, error: 'email' };
  return { ok: true, data };
}
