import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { runnerImport } from "vite";

test("only a queued job offers Cancel; a cancelled one says so and the upload offers Retry", async () => {
  const { module: { JobStatus } } = await runnerImport<typeof import("./UploadCard")>(
    fileURLToPath(new URL("UploadCard.tsx", import.meta.url)), { configFile: false },
  );
  const client = new QueryClient();
  const render = (status: string) => {
    client.setQueryData(["job", 1], { id: 1, status, progress: 0, result: null });
    return renderToStaticMarkup(createElement(QueryClientProvider, {
      client, children: createElement(JobStatus, { jobId: 1, modelId: 1, showAudit: true, onRetry: () => {} }),
    }));
  };
  assert.match(render("queued"), />Cancel job<\/button>/);
  assert.doesNotMatch(render("running"), /Cancel job/);
  const cancelled = render("cancelled");
  assert.match(cancelled, /The job was cancelled\./);
  assert.match(cancelled, />Retry<\/button>/);
  assert.doesNotMatch(cancelled, /Cancel job|<progress/);
});
