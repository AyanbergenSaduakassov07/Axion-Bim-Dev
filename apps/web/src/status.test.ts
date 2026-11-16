import assert from "node:assert/strict";
import { test } from "node:test";
import { STATUS, STATUS_LABELS } from "./status.ts";
import { ru } from "./i18n-ru.ts";
import { kk } from "./i18n-kk.ts";

test("finding statuses distinguish failed, inapplicable, unchecked, missing input and errors", () => {
  assert.deepEqual(["fail", "not_applicable", "not_evaluated", "insufficient_data", "error"].map(s => STATUS_LABELS[s]),
    ["fail", "not applicable", "not checked", "unavailable input", "execution error"]);
  assert.ok(STATUS.insufficient_data);
  assert.notEqual(STATUS.insufficient_data[0], STATUS.not_evaluated[0]);
  assert.notEqual(STATUS.insufficient_data[1], STATUS.fail[1]);
  for (const dict of [ru, kk]) for (const label of Object.values(STATUS_LABELS)) assert.ok(dict[label], label);
});
