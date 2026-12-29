import assert from "node:assert/strict";
import { test } from "node:test";
import { guidanceSections, revisionOutcome } from "./fix-loop.ts";

test("fix guidance renders from a string or an object, and nothing from an absent or empty value", () => {
  assert.deepEqual(guidanceSections("Set the property"), [{ key: "", lines: ["Set the property"] }]);
  assert.deepEqual(guidanceSections({ rule_id: "X", summary: "S", revit: ["a", "b"], archicad: [], notes: ["n"] }),
    [{ key: "summary", lines: ["S"] }, { key: "revit", lines: ["a", "b"] }, { key: "notes", lines: ["n"] }]);
  for (const empty of [undefined, null, "", "  ", {}, 7]) assert.deepEqual(guidanceSections(empty), [], JSON.stringify(empty));
});

test("uncertain and withdrawn findings are never counted as resolved", () => {
  const events = ["resolved", "persistent", "changed", "new", "recurring", "uncertain", "withdrawn"].map((event) => ({ event }));
  assert.deepEqual(revisionOutcome(events), { resolved: 1, stillOpen: 2, added: 2, uncertain: 1, withdrawn: 1 });
});
