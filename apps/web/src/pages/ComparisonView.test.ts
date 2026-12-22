import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { runnerImport } from "vite";
import type { Comparison, FindingEvent, RevisionSummary } from "../api/client";

test("the comparison shows withdrawn findings separately from the resolved KPI", async () => {
  const viewPath = fileURLToPath(new URL("ComparisonView.tsx", import.meta.url));
  const { module: { ComparisonView } } = await runnerImport<typeof import("./ComparisonView")>(viewPath, { configFile: false });
  const c: Comparison = {
    id: 3, base_revision_id: 1, head_revision_id: 2, base_audit_run_id: 1, head_audit_run_id: 2,
    identity_unstable: false, created_at: "2026-01-01T00:00:00Z",
    summary_json: {
      changes: { removed: 1 }, changes_by_class: { IfcColumn: { removed: 1 } }, events: { withdrawn: 1 },
      mhi: { base: 96, head: 98, delta: 2, dimensions: {} }, impact: [],
      ids_mismatch: false, ruleset_mismatch: false, unstable_classes: [], uncertain_global_ids: [],
    },
  };
  const head: RevisionSummary = {
    id: 2, model_id: 1, model_name: "Structure", project_id: 1, project_name: "Test", seq: 2,
    file_size: 0, file_sha256: "", schema_name: "IFC4", status: "ready", class_counts: {},
    metadata: {}, latest_audit_id: 2,
  };
  const events: FindingEvent[] = [{
    event: "withdrawn", rule_id: "MAT-001", global_id: "C2-id", element_name: "C2", severity: "high",
    identity_key: "material-C2", note: "element_removed", storey_name: "Level 0",
  }];
  const client = new QueryClient();
  client.setQueryData(["events", c.id], events);
  client.setQueryData(["changes", c.id], [{
    kind: "removed", global_id: "C2-id", ifc_class: "IfcColumn",
    element_name: "C2", storey_name: "Level 0", path: null, old: null, new: null,
  }]);
  const html = renderToStaticMarkup(createElement(QueryClientProvider, {
    client, children: createElement(ComparisonView, { c, head, seqs: [1, 2], canWrite: false }),
  }));

  assert.match(html, /aria-label="withdrawn findings"/);
  assert.match(html, /aria-label="withdrawn MAT-001 C2, Level 0"/);
  assert.match(html, /<button[^>]+disabled=""[^>]*>C2, Level 0<\/button>/);
  assert.match(html, /aria-label="Copy GlobalId C2-id">C2-id/);
  assert.match(html, /New \/ resolved<\/dt><dd[^>]*>0 \/ 0<\/dd>/);
  assert.match(html, /1 withdrawn/);
  assert.match(html, /−1 removed/);
  assert.doesNotMatch(html, /\+0 added|0 modified/); // zero counts are noise
});

test("big comparisons render a bounded window with a Show more control and closed persistent rows stay unmounted", async () => {
  const viewPath = fileURLToPath(new URL("ComparisonView.tsx", import.meta.url));
  const { module: { ComparisonView, PAGE } } = await runnerImport<typeof import("./ComparisonView")>(viewPath, { configFile: false });
  const total = PAGE * 2 + 50;
  const c: Comparison = {
    id: 4, base_revision_id: 1, head_revision_id: 2, base_audit_run_id: 1, head_audit_run_id: 2,
    identity_unstable: false, created_at: "2026-01-01T00:00:00Z",
    summary_json: {
      changes: { modified: total }, changes_by_class: { IfcWall: { modified: total } }, events: { new: total, persistent: total },
      mhi: { base: 90, head: 91, delta: 1, dimensions: {} }, impact: [],
      ids_mismatch: false, ruleset_mismatch: false, unstable_classes: [], uncertain_global_ids: [],
    },
  };
  const head = { id: 2, model_id: 1, model_name: "S", project_id: 1, project_name: "T", seq: 2, file_size: 0, file_sha256: "", schema_name: "IFC4", status: "ready", class_counts: {}, metadata: {}, latest_audit_id: 2 } as RevisionSummary;
  const mk = (event: string, i: number): FindingEvent => ({
    event, rule_id: "R-1", global_id: `${event}-${i}`, element_name: `E${i}`, severity: "high", identity_key: `${event}-${i}`, note: null, storey_name: "L0",
  }) as FindingEvent;
  const client = new QueryClient();
  client.setQueryData(["events", c.id], [
    ...Array.from({ length: total }, (_, i) => mk("new", i)),
    ...Array.from({ length: total }, (_, i) => mk("persistent", i)),
  ]);
  client.setQueryData(["changes", c.id], Array.from({ length: total }, (_, i) => ({
    kind: "modified", global_id: `m-${i}`, ifc_class: "IfcWall", element_name: `W${i}`, storey_name: "L0", path: "p", old: 1, new: 2,
  })));
  const html = renderToStaticMarkup(createElement(QueryClientProvider, {
    client, children: createElement(ComparisonView, { c, head, seqs: [1, 2], canWrite: false }),
  }));

  assert.equal(html.match(/aria-label="new R-1 /g)?.length, PAGE); // event group windowed
  assert.equal(html.match(/<td class="py-1 pr-3 font-mono/g)?.length, PAGE); // change table windowed
  assert.equal(html.match(/Show 250 more/g)?.length, 2); // both lists say how many are hidden
  assert.match(html, /new \(450\)/); // totals stay visible
  assert.match(html, /persistent \(450\)/);
  assert.doesNotMatch(html, /aria-label="persistent R-1/); // closed <details> renders no rows
});

test("Show more grows the window by PAGE until every row is shown", async () => {
  const viewPath = fileURLToPath(new URL("ComparisonView.tsx", import.meta.url));
  const { module: { windowOf, PAGE } } = await runnerImport<typeof import("./ComparisonView")>(viewPath, { configFile: false });
  const total = PAGE * 2 + 50;
  let n = PAGE;
  const seen: number[][] = [];
  for (let i = 0; i < 3; i++) {
    const w = windowOf(total, n);
    seen.push([w.shown, w.left]);
    n = w.next;
  }
  assert.deepEqual(seen, [[200, 250], [400, 50], [450, 0]]);
});
