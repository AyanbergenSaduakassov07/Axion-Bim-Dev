import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { codeText } from "./errors.ts";
import { kk } from "./i18n-kk.ts";
import { ru } from "./i18n-ru.ts";

const id = (s: string) => s;

test("the limit and certificate codes the API sends have a message", () => {
  for (const code of ["queue_full", "upload_rate_limited", "gate_undecided", "concept_not_certifiable"]) {
    assert.ok(codeText(id, code), code);
  }
});

test("every errors.ts sentence has a ru and kk translation", () => {
  const src = readFileSync(new URL("./errors.ts", import.meta.url), "utf8");
  const keys = [...src.matchAll(/\bt\("((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]);
  assert.ok(keys.length > 15);
  for (const dict of [ru, kk]) assert.deepEqual(keys.filter((k) => !(k in dict)), []);
});
