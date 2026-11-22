import { parsePilot } from '../../server/pilot.ts';

// Minimal shapes so the landing needs no @cloudflare/workers-types dependency.
type D1 = { prepare(sql: string): { bind(...v: unknown[]): { first<T>(): Promise<T | null>; run(): Promise<unknown> } } };
type Ctx = { request: Request; env: { DB: D1 } };

const MAX_PER_HOUR = 5;

const reply = (req: Request, status: number, body: Record<string, unknown>) =>
  req.headers.get('accept')?.includes('application/json')
    ? Response.json(body, { status })
    : Response.redirect(new URL(status < 300 ? '/?pilot=ok#pilot' : '/?pilot=err#pilot', req.url).toString(), 303);

async function ipHash(req: Request) {
  const ip = req.headers.get('cf-connecting-ip') ?? 'unknown';
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(ip));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}

export async function onRequestPost({ request, env }: Ctx): Promise<Response> {
  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return reply(request, 400, { ok: false, error: 'form' });
  }
  const parsed = parsePilot(form);
  // Bots get a fake success so they don't retry.
  if (!parsed.ok) return reply(request, parsed.spam ? 200 : 400, parsed.spam ? { ok: true } : parsed);

  const hash = await ipHash(request);
  try {
    const recent = await env.DB
      .prepare("SELECT COUNT(*) AS n FROM pilot_requests WHERE ip_hash = ? AND created_at > datetime('now', '-1 hour')")
      .bind(hash).first<{ n: number }>();
    if ((recent?.n ?? 0) >= MAX_PER_HOUR) return reply(request, 429, { ok: false, error: 'rate' });
    const d = parsed.data;
    await env.DB
      .prepare('INSERT INTO pilot_requests (email, name, company, message, lang, ip_hash) VALUES (?, ?, ?, ?, ?, ?)')
      .bind(d.email, d.name, d.company, d.message, d.lang, hash).run();
  } catch (e) {
    console.error('pilot insert failed', e);
    return reply(request, 500, { ok: false, error: 'server' });
  }
  return reply(request, 200, { ok: true });
}
