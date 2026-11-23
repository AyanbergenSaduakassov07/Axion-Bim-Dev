import { parsePilot } from '../../server/pilot.ts';

// Minimal shapes so the landing needs no @cloudflare/workers-types dependency.
type D1 = { prepare(sql: string): { bind(...v: unknown[]): { first<T>(): Promise<T | null>; run(): Promise<unknown> } } };
export type Env = { DB: D1; IP_SALT?: string };
type Ctx = { request: Request; env: Env };

const MAX_BODY = 16_384; // the form tops out near 3 KB of text
const MAX_PER_IP_HOUR = 5, MAX_TOTAL_HOUR = 120; // the global cap stops a rotating-IP flood from filling D1
const FORM_TYPE = /^(multipart\/form-data|application\/x-www-form-urlencoded)\b/i;
const SEC = { 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' };

const reply = (req: Request, status: number, body: Record<string, unknown>) =>
  req.headers.get('accept')?.includes('application/json')
    ? Response.json(body, { status, headers: SEC })
    : new Response(null, { status: 303, headers: { ...SEC, location: new URL(status < 300 ? '/?pilot=ok#pilot' : '/?pilot=err#pilot', req.url).toString() } });

// Only this site's own page may post; other sites (including other *.pages.dev projects) are refused.
function crossSite(req: Request) {
  const site = req.headers.get('sec-fetch-site');
  if (site && site !== 'same-origin' && site !== 'none') return true;
  const origin = req.headers.get('origin');
  return !!origin && origin !== new URL(req.url).origin;
}

// Keyed hash: a plain SHA-256 of an IPv4 address can be reversed by trying all 4 billion of them.
async function ipHash(req: Request, salt: string) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(salt), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(req.headers.get('cf-connecting-ip') ?? 'unknown'));
  return [...new Uint8Array(sig)].map(b => b.toString(16).padStart(2, '0')).join('');
}

async function readForm(req: Request): Promise<FormData | number> {
  const type = req.headers.get('content-type') ?? '';
  if (!FORM_TYPE.test(type)) return 415;
  if (Number(req.headers.get('content-length') ?? 0) > MAX_BODY) return 413;
  try {
    const buf = await req.arrayBuffer(); // the length header can lie or be absent (chunked), so check the bytes too
    if (buf.byteLength > MAX_BODY) return 413;
    return await new Response(buf, { headers: { 'content-type': type } }).formData();
  } catch {
    return 400;
  }
}

export async function onRequestPost({ request, env }: Ctx): Promise<Response> {
  if (crossSite(request)) return reply(request, 403, { ok: false, error: 'origin' });
  const form = await readForm(request);
  if (typeof form === 'number') return reply(request, form, { ok: false, error: 'form' });
  const parsed = parsePilot(form);
  // Bots get a fake success so they don't retry.
  if (!parsed.ok) return reply(request, parsed.spam ? 200 : 400, parsed.spam ? { ok: true } : parsed);
  if (!env.IP_SALT) {
    console.error('pilot: IP_SALT secret is not set');
    return reply(request, 500, { ok: false, error: 'server' });
  }
  const d = parsed.data;
  try {
    const hash = await ipHash(request, env.IP_SALT);
    const c = await env.DB.prepare(`SELECT
        (SELECT COUNT(*) FROM pilot_requests WHERE ip_hash = ? AND created_at > datetime('now', '-1 hour')) AS ip,
        (SELECT COUNT(*) FROM pilot_requests WHERE created_at > datetime('now', '-1 hour')) AS total,
        (SELECT COUNT(*) FROM pilot_requests WHERE email = ? AND created_at > datetime('now', '-1 day')) AS dup`)
      .bind(hash, d.email).first<{ ip: number; total: number; dup: number }>();
    if ((c?.ip ?? 0) >= MAX_PER_IP_HOUR || (c?.total ?? 0) >= MAX_TOTAL_HOUR) return reply(request, 429, { ok: false, error: 'rate' });
    if ((c?.dup ?? 0) > 0) return reply(request, 200, { ok: true }); // same email again today: already queued
    await env.DB
      .prepare('INSERT INTO pilot_requests (email, name, company, message, lang, ip_hash) VALUES (?, ?, ?, ?, ?, ?)')
      .bind(d.email, d.name, d.company, d.message, d.lang, hash).run();
  } catch (e) {
    console.error('pilot insert failed', e);
    return reply(request, 500, { ok: false, error: 'server' });
  }
  return reply(request, 200, { ok: true });
}
