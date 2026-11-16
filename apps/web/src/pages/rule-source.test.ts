import assert from "node:assert/strict";
import { test } from "node:test";
import { ruleSource } from "./rule-source.ts";
import type { RuleMeta } from "../api/client";

const t = (s: string) => s;
const rule = { source: { kind: "project_rule", reference: "Frozen project requirement", edition: "2025", clause: "4.2", uri: null } } as RuleMeta;

test("finding detail explains the persisted rule source", () => {
  assert.equal(ruleSource(t, rule), "Project rule · Frozen project requirement · 2025 · 4.2");
});

test("legacy rule sources remain explicitly unknown", () => {
  assert.equal(ruleSource(t, undefined), "Source not recorded for this audit");
  assert.equal(ruleSource(t, {} as RuleMeta), "Source not recorded for this audit");
});

test("a missing source reference is shown without inventing one", () => {
  assert.equal(ruleSource(t, { source: { kind: "heuristic", reference: null } } as RuleMeta), "Heuristic · Source reference unavailable");
});
