import { test } from 'node:test';
import assert from 'node:assert/strict';
import rows from './i18n.ts';

// Regression: a row missing its trailing comma made the next row an index access (TypeError at build).
test('every i18n row is [en, ru, kk] of non-empty strings', () => {
  rows.forEach((r, i) => {
    assert.ok(Array.isArray(r) && r.length === 3, `row ${i}`);
    r.forEach(t => assert.ok(typeof t === 'string' && t.length > 0, `row ${i}`));
  });
});
