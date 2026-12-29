import assert from "node:assert/strict";
import { test } from "node:test";
import { canDo } from "./access.ts";

test("role rules mirror the server: editor writes, owner approves, unknown role does nothing", () => {
  const table = [["viewer", false, false], ["editor", true, false], ["owner", true, true], [undefined, false, false]] as const;
  for (const [role, write, approve] of table) assert.deepEqual(canDo(role), { write, approve }, String(role));
});
