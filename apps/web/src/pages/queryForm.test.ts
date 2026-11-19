import assert from "node:assert/strict";
import { test } from "node:test";
import { api, ApiError } from "../api/client.ts";
import { buildPredicate, packLabel, queryRefusal } from "./queryForm.ts";

test("predicates send typed values and omit operands for presence checks", () => {
  assert.deepEqual(buildPredicate({ id: "length", value_type: "number" }, "ge", "3.5"), { field: "length", op: "ge", value: 3.5 });
  assert.deepEqual(buildPredicate({ id: "external", value_type: "boolean" }, "eq", "false"), { field: "external", op: "eq", value: false });
  assert.deepEqual(buildPredicate({ id: "name", value_type: "string" }, "eq", "003"), { field: "name", op: "eq", value: "003" });
  assert.deepEqual(buildPredicate({ id: "length", value_type: "number" }, "missing", "3.5"), { field: "length", op: "missing" });
});

test("pack labels prefer the active language and fall back to English", () => {
  const field = { id: "name", labels: { en: ["name"], ru: ["название"], kk: [] } };
  assert.equal(packLabel(field, "ru"), "название");
  assert.equal(packLabel(field, "kk"), "name");
});

test("only a query refusal with valid ids allows an unverified retry", async (context) => {
  const ids = ["column_load_bearing", "column"];
  const refusal = { unverified: ids };
  context.mock.method(globalThis, "fetch", async () => Response.json({
    error: { code: "query_refused", message: "unverified", ...refusal },
  }, { status: 409 }));
  await assert.rejects(api("/projects/1/query"), (error: unknown) => {
    assert.deepEqual(queryRefusal(error), ids);
    return true;
  });
  assert.equal(queryRefusal(new ApiError(422, "query_error", "invalid", refusal)), null);
  assert.equal(queryRefusal(new ApiError(409, "query_refused", "invalid", { unverified: [42] })), null);
});
