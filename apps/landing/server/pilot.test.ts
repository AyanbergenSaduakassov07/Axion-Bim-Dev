import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parsePilot } from './pilot.ts';

const form = (o: Record<string, string>) => {
  const f = new FormData();
  for (const [k, v] of Object.entries(o)) f.set(k, v);
  return f;
};

test('accepts a valid request and normalises email and lang', () => {
  const r = parsePilot(form({ email: ' Ayan@Firm.KZ ', name: 'A', lang: 'xx' }));
  assert.deepEqual(r, { ok: true, data: { email: 'ayan@firm.kz', name: 'A', company: '', message: '', lang: 'en' } });
});

test('rejects a missing or malformed email', () => {
  assert.equal(parsePilot(form({})).ok, false);
  assert.equal(parsePilot(form({ email: 'not-an-email' })).ok, false);
});

test('flags the honeypot as spam', () => {
  const r = parsePilot(form({ email: 'a@b.kz', website: 'http://x' }));
  assert.equal(r.ok, false);
  assert.equal(!r.ok && r.spam, true);
});

test('rejects overlong fields', () => {
  const r = parsePilot(form({ email: 'a@b.kz', message: 'x'.repeat(2001) }));
  assert.deepEqual(r, { ok: false, error: 'message' });
});

test('strips bidi overrides and control characters, flattens single-line fields', () => {
  const r = parsePilot(form({ email: 'a@b.kz', name: 'Ay‮an\u0000', company: 'Firm\r\nLLP' }));
  assert.ok(r.ok && r.data.name === 'Ayan' && r.data.company === 'Firm LLP');
});

test('neutralises spreadsheet formulas', () => {
  const r = parsePilot(form({ email: 'a@b.kz', company: '=HYPERLINK("http://x")', message: '+1 call' }));
  assert.ok(r.ok && r.data.company.startsWith("'=") && r.data.message === "'+1 call");
});

test('accepts Cyrillic domains, rejects quotes and brackets in email', () => {
  assert.equal(parsePilot(form({ email: 'info@строй.қаз' })).ok, true);
  assert.equal(parsePilot(form({ email: '"a"@b.kz' })).ok, false);
  assert.equal(parsePilot(form({ email: 'a<script>@b.kz' })).ok, false);
});

test('treats a too-fast JS submit as spam, allows no-JS submits', () => {
  const fast = parsePilot(form({ email: 'a@b.kz', el: '300' }));
  assert.equal(!fast.ok && fast.spam, true);
  assert.equal(parsePilot(form({ email: 'a@b.kz', el: 'NaN' })).ok, false);
  assert.equal(parsePilot(form({ email: 'a@b.kz', el: '8000' })).ok, true);
  assert.equal(parsePilot(form({ email: 'a@b.kz' })).ok, true);
});
