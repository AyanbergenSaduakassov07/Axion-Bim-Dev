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

test("an unreviewed KZ rule says it is a draft", () => {
  const kz = { source: { kind: "project_rule", reference: "СП РК 2.02-101-2022", edition: "2022", clause: "5.2.4", uri: null, review: "draft" } } as RuleMeta;
  assert.equal(ruleSource(t, kz), "Project rule · СП РК 2.02-101-2022 · 2022 · 5.2.4 · Draft, not verified by a specialist");
});
