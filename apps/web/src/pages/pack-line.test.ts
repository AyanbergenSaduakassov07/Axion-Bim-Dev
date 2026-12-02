import assert from "node:assert/strict";
import { test } from "node:test";
import { packLine } from "./pack-line.ts";

const t = (s: string, v?: Record<string, string | number>) => s.replace(/\{(\w+)\}/g, (_, k) => String(v?.[k]));
const pack = { id: "kz", title: "KZ ИТЗ", version: "0.1", status: "draft", sha256: "x", current_version: "0.2", outdated: true };

test("an audit shows the pack version it ran with, and the current one", () => {
  assert.deepEqual(packLine(t, pack), { text: "Audited with KZ ИТЗ 0.1; current KZ ИТЗ 0.2", outdated: true });
});

test("an unchanged pack is shown as recorded", () => {
  assert.deepEqual(packLine(t, { ...pack, outdated: false, current_version: "0.1" }), { text: "KZ ИТЗ 0.1", outdated: false });
});
