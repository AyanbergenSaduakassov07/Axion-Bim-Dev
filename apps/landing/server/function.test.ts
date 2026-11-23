// Lives in server/, not functions/: every file under functions/ becomes a public route.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { onRequestPost, type Env } from '../functions/api/pilot.ts';

const URL_ = 'https://axiomlabs.pages.dev/api/pilot';

function db(counts = { ip: 0, total: 0, dup: 0 }) {
  const inserts: unknown[][] = [];
  const DB: Env['DB'] = {
    prepare: (sql: string) => ({
      bind: (...v: unknown[]) => ({
        first: async <T>() => counts as T,
        run: async () => { if (sql.startsWith('INSERT')) inserts.push(v); return {}; },
      }),
    }),
  };
  return { DB, inserts };
}

function post(fields: Record<string, string>, headers: Record<string, string> = {}) {
  const body = new URLSearchParams({ email: 'a@firm.kz', el: '9000', ...fields }).toString();
  return new Request(URL_, {
    method: 'POST', body,
    headers: { accept: 'application/json', 'content-type': 'application/x-www-form-urlencoded', 'cf-connecting-ip': '203.0.113.7', 'sec-fetch-site': 'same-origin', ...headers },
  });
}

const run = (request: Request, env: Env) => onRequestPost({ request, env });

test('stores a valid request with a keyed IP hash, never the raw IP', async () => {
  const { DB, inserts } = db();
  const r = await run(post({ name: 'A' }), { DB, IP_SALT: 's3cret' });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('cache-control'), 'no-store');
  assert.equal(inserts.length, 1);
  const hash = String(inserts[0][5]);
  assert.match(hash, /^[0-9a-f]{64}$/);
  assert.ok(!inserts[0].includes('203.0.113.7'));
  const other = db();
  await run(post({}), { DB: other.DB, IP_SALT: 'different' });
  assert.notEqual(other.inserts[0][5], hash, 'hash depends on the secret');
});

test('refuses cross-site posts', async () => {
  const { DB, inserts } = db();
  assert.equal((await run(post({}, { 'sec-fetch-site': 'cross-site' }), { DB, IP_SALT: 's' })).status, 403);
  assert.equal((await run(post({}, { 'sec-fetch-site': '', origin: 'https://evil.pages.dev' }), { DB, IP_SALT: 's' })).status, 403);
  assert.equal(inserts.length, 0);
});

test('refuses oversized bodies and non-form content types', async () => {
  const { DB } = db();
  assert.equal((await run(post({ message: 'x'.repeat(20_000) }), { DB, IP_SALT: 's' })).status, 413);
  assert.equal((await run(post({}, { 'content-type': 'application/json' }), { DB, IP_SALT: 's' })).status, 415);
});

test('rate limits per IP and globally', async () => {
  for (const counts of [{ ip: 5, total: 5, dup: 0 }, { ip: 0, total: 120, dup: 0 }]) {
    const { DB, inserts } = db(counts);
    assert.equal((await run(post({}), { DB, IP_SALT: 's' })).status, 429);
    assert.equal(inserts.length, 0);
  }
});

test('a repeat email the same day succeeds without a second row', async () => {
  const { DB, inserts } = db({ ip: 1, total: 1, dup: 1 });
  assert.equal((await run(post({}), { DB, IP_SALT: 's' })).status, 200);
  assert.equal(inserts.length, 0);
});

test('fails closed when the salt secret is missing', async () => {
  const { DB, inserts } = db();
  assert.equal((await run(post({}), { DB })).status, 500);
  assert.equal(inserts.length, 0);
});

test('no-JS submit gets a 303 redirect back to the form', async () => {
  const { DB } = db();
  const r = await run(post({}, { accept: 'text/html' }), { DB, IP_SALT: 's' });
  assert.equal(r.status, 303);
  assert.equal(r.headers.get('location'), 'https://axiomlabs.pages.dev/?pilot=ok#pilot');
});
