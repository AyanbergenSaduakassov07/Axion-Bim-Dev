import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { runnerImport } from "vite";

const load = async <M>(name: string) =>
  (await runnerImport<M>(fileURLToPath(new URL(name, import.meta.url)), { configFile: false })).module;

test("failed jobs show their code next to the message only when present", async () => {
  const { AnalysisPanel } = await load<typeof import("./Analysis")>("Analysis.tsx");
  const { ClashPanel } = await load<typeof import("./Clash")>("Clash.tsx");
  const client = new QueryClient();
  const message = '<p class="text-sev-critical">The job failed.</p>';
  const label = '<small class="text-xs text-muted font-mono">timeout</small>';

  for (const panel of [
    createElement(AnalysisPanel, { revisionId: 1, globalId: "beam" }),
    createElement(ClashPanel, { projectId: 1, canWrite: true }),
  ]) {
    for (const error_code of ["timeout", null]) {
      client.setQueryData(["job", undefined], { status: "error", error_message: "The job failed.", error_code });
      const html = renderToStaticMarkup(createElement(QueryClientProvider, { client, children: panel }));
      assert.ok(html.includes(error_code ? message + label : message));
      if (error_code === null) assert.ok(!html.includes('<small class="text-xs text-muted font-mono">'));
    }
  }
});
