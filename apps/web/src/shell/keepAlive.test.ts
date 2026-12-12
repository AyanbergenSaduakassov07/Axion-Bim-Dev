import assert from "node:assert/strict";
import { test } from "node:test";
import { rememberPage, revisionPageKey } from "./keepAlive.ts";

const explorer = { key: "/revisions/1/explorer" };
const quality = { key: "/revisions/1/quality" };
const otherExplorer = { key: "/revisions/2/explorer" };
const otherQuality = { key: "/revisions/2/quality" };

test("only Explorer and Quality revision tabs have cache keys", () => {
  assert.equal(revisionPageKey("/revisions/1/explorer/?focus=wall#model"), explorer.key);
  assert.equal(revisionPageKey(quality.key), quality.key);
  assert.equal(revisionPageKey("/revisions/1/quantities"), null);
  assert.equal(revisionPageKey("/revisions/1/explorer/details"), null);
  assert.equal(revisionPageKey("/projects/1/quality"), null);
});

test("evicts the least recently visited tab and refreshes a revisited entry", () => {
  const cache = [otherExplorer, quality, explorer];
  assert.deepEqual(rememberPage(cache, otherQuality), [otherQuality, otherExplorer, quality]);

  const updated = { ...explorer };
  const revisited = rememberPage(cache, updated);
  assert.deepEqual(revisited, [explorer, otherExplorer, quality]);
  assert.equal(revisited[0], updated);
  assert.deepEqual(rememberPage(revisited, otherQuality), [otherQuality, updated, otherExplorer]);
  assert.deepEqual(cache, [otherExplorer, quality, explorer]);
});
