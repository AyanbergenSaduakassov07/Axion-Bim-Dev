import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { runnerImport } from "vite";

const load = async <M>(name: string) =>
  (await runnerImport<M>(fileURLToPath(new URL(name, import.meta.url)), { configFile: false })).module;
const render = (client: QueryClient, child: ReactNode) =>
  renderToStaticMarkup(createElement(QueryClientProvider, { client, children: createElement(MemoryRouter, null, child) }));

test("the gate shows its verdict with the not-a-decision caveat, the policy and the reasons", async () => {
  const { GateDecision } = await load<typeof import("./Gate")>("Gate.tsx");
  const client = new QueryClient();
  client.setQueryData(["gate", 7], {
    decision: "rejected", stage: "design", schema_blocks: false, coverage: [],
    policy: { min_score: 80, block_severity: "high", require_ids: false },
    reasons: [{ code: "schema_report_only", n: 3 }],
  });
  const html = render(client, createElement(GateDecision, { auditId: 7, revisionId: 1 }));
  assert.match(html, /data-testid="gate-decision">Blocking findings</);
  assert.match(html, /Automated check, not a decision/);
  assert.match(html, /MHI ≥ 80, blocking from high/);
  assert.match(html, /3 IFC schema findings are reported without blocking/);
  assert.match(html, /KZ norms not checked/);
});

test("findings are grouped per rule with severity, counts and a collapsed export group", async () => {
  const { FindingsTable } = await load<typeof import("./FindingsTable")>("FindingsTable.tsx");
  const client = new QueryClient();
  const group = {
    rule_id: "DR-1", title: "Doors need a fire rating", severity: "high", status: "fail", category: "property completeness",
    n: 4, element_count: 3, blocking: true, source: null,
  };
  client.setQueryData(["gate", 7, "finding-rules", "lang=en"], [group]);
  const html = render(client, createElement(FindingsTable, { auditId: 7, selected: null, onSelect: () => {} }));
  assert.match(html, /role="list" aria-label="Findings"/);
  assert.match(html, /aria-expanded="false"/);
  assert.match(html, /Doors need a fire rating/);
  assert.match(html, /Affected elements: 3/);
  assert.match(html, /Blocks delivery/);
  assert.match(html, /4 of 4 findings/);
});
