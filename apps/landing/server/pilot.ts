// Pilot request validation, shared by the Pages Function and its test.
export type Pilot = { email: string; name: string; company: string; message: string; lang: string };
export type Parsed = { ok: true; data: Pilot } | { ok: false; error: string; spam?: boolean };

const LIMITS = { email: 200, name: 120, company: 160, message: 2000 } as const;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const LANGS = new Set(['en', 'ru', 'kk']);

const field = (f: FormData, k: string) => String(f.get(k) ?? '').trim();

export function parsePilot(f: FormData): Parsed {
  if (field(f, 'website')) return { ok: false, error: 'spam', spam: true };
  const data: Pilot = {
    email: field(f, 'email').toLowerCase(),
    name: field(f, 'name'),
    company: field(f, 'company'),
    message: field(f, 'message'),
    lang: LANGS.has(field(f, 'lang')) ? field(f, 'lang') : 'en',
  };
  if (!EMAIL.test(data.email)) return { ok: false, error: 'email' };
  for (const [k, max] of Object.entries(LIMITS)) {
    if (data[k as keyof typeof LIMITS].length > max) return { ok: false, error: k };
  }
  return { ok: true, data };
}
