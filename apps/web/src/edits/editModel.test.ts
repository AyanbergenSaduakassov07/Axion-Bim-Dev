import assert from "node:assert/strict";
import { test } from "node:test";
import {
  canApply, canApprove, canReject, canUndo, editable, type EditAction, fieldLabel, formatValue, isStaleFor, propertyOp, shortDigest,
} from "./editModel.ts";

const action = (over: Partial<EditAction>): EditAction => ({
  id: 1, model_id: 1, state: "proposed", base_revision_id: 2, result_revision_id: null,
  preview: { step_id: 10, global_id: "g", path: "property:Pset_WallCommon.FireRating", before: "REI90", after: "REI120" },
  preview_digest: "abcdef0123456789", proposed_by: "user", undo_of: null, error_code: null,
  created_at: "2026-11-20T00:00:00Z", approved_at: null, applied_at: null, ...over,
});

test("field labels split the path kind and reject unknown paths", () => {
  assert.deepEqual(fieldLabel("property:Pset_WallCommon.FireRating"), { kind: "property", label: "Pset_WallCommon.FireRating" });
  assert.deepEqual(fieldLabel("classification:Uniclass 2015"), { kind: "classification", label: "Uniclass 2015" });
  assert.throws(() => fieldLabel("material:Concrete"));
  assert.throws(() => fieldLabel("property:"));
});

test("values format null as a dash and keep other scalars", () => {
  assert.equal(formatValue(null), "—");
  assert.equal(formatValue(true), "true");
  assert.equal(formatValue(false), "false");
  assert.equal(formatValue(2.5), "2.5");
  assert.equal(formatValue("REI120"), "REI120");
  assert.equal(shortDigest("abcdef0123456789"), "abcdef012345");
});

test("approve and apply need the right state on the current head", () => {
  assert.equal(canApprove(action({}), 2), true);
  assert.equal(canApprove(action({}), 3), false);
  assert.equal(canApprove(action({ state: "approved" }), 2), false);
  assert.equal(canApply(action({ state: "approved" }), 2), true);
  assert.equal(canApply(action({ state: "approved" }), 3), false);
  assert.equal(canApply(action({}), 2), false);
});

test("undo needs an applied action whose result is the head, undos included", () => {
  assert.equal(canUndo(action({ state: "applied", result_revision_id: 3 }), 3), true);
  assert.equal(canUndo(action({ state: "applied", result_revision_id: 3, undo_of: 7 }), 3), true);
  assert.equal(canUndo(action({ state: "applied", result_revision_id: 3 }), 4), false);
  assert.equal(canUndo(action({ state: "approved" }), 2), false);
});

test("reject and staleness cover only open proposals", () => {
  assert.equal(canReject(action({})), true);
  assert.equal(canReject(action({ state: "approved" })), true);
  for (const state of ["applied", "rejected", "stale", "failed"] as const) assert.equal(canReject(action({ state })), false);
  assert.equal(isStaleFor(action({}), 3), true);
  assert.equal(isStaleFor(action({ state: "approved" }), 3), true);
  assert.equal(isStaleFor(action({}), 2), false);
  assert.equal(isStaleFor(action({ state: "applied" }), 3), false);
});

test("property ops keep the current value as the precondition and its numeric type", () => {
  const el = { step_id: 10, global_id: "g" };
  assert.deepEqual(propertyOp(el, { pset: "P", name: "FireRating", value: "REI90" }, " REI120 "), {
    kind: "set_property", step_id: 10, global_id: "g", pset: "P", name: "FireRating", value: "REI120", expected: "REI90",
  });
  assert.equal(propertyOp(el, { pset: "P", name: "Width", value: 0.2 }, "0.25").value, 0.25);
  assert.equal(propertyOp(el, { pset: "P", name: "Note", value: null }, "x").expected, null);
  assert.throws(() => propertyOp(el, { pset: "P", name: "Width", value: 0.2 }, "wide"));
  assert.throws(() => propertyOp(el, { pset: "P", name: "Note", value: "a" }, "  "));
  assert.equal(editable(true), false);
  assert.equal(editable("x") && editable(1) && editable(null), true);
});
