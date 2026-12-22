import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { runnerImport } from "vite";
import type { Revision, RevisionSummary } from "../api/client";

test("the timeline and MHI card show the gate decision even for a stored blocked score", async () => {
  const path = fileURLToPath(new URL("Overview.tsx", import.meta.url));
  const { module: { Overview } } = await runnerImport<typeof import("./Overview")>(path, { configFile: false });
  const client = new QueryClient();
  const revision: Revision = {
    id: 2, model_id: 1, seq: 2, file_sha256: "", file_size: 1024, schema_name: "IFC4",
    status: "ready", created_at: "2026-01-01T00:00:00Z", decision: "undecided", blocked: true,
  };
  const head: RevisionSummary = {
    ...revision, model_name: "Structure", project_id: 1, project_name: "Test", class_counts: {},
    metadata: {}, latest_audit_id: 3,
  };
  client.setQueryData(["models", 1], [{ id: 1, name: "Structure" }]);
  client.setQueryData(["revisions", 1], [{ ...revision, id: 1, seq: 1, decision: null }, revision]);
  client.setQueryData(["revision", 2], head);
  client.setQueryData(["audit", 3], { mhi: { score: 96, coverage: 100, blocked: true } });
  const html = renderToStaticMarkup(createElement(QueryClientProvider, { client },
    createElement(MemoryRouter, { initialEntries: ["/projects/1"] },
      createElement(Routes, null, createElement(Route, { path: "/projects/:projectId", element: createElement(Overview) })),
    ),
  ));

  assert.match(html, /data-testid="timeline-decision">Not enough data to assess/);
  assert.match(html, /Health index<\/dt>.*100% of checks run.*>Not enough data to assess/);
  assert.doesNotMatch(html, /Score withheld/);
});
