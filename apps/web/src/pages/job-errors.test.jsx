import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { AnalysisPanel } from "./Analysis";
import { ClashPanel } from "./Clash";

test("failed jobs show their code next to the message only when present", () => {
  const client = new QueryClient();
  const message = '<p class="text-sev-critical">The job failed.</p>';
  const label = '<small class="text-xs text-muted font-mono">timeout</small>';

  for (const panel of [
    <AnalysisPanel revisionId={1} globalId="beam" />,
    <ClashPanel projectId={1} canWrite />,
  ]) {
    for (const error_code of ["timeout", null]) {
      client.setQueryData(["job", undefined], {
        status: "error", error_message: "The job failed.", error_code,
      });
      const html = renderToStaticMarkup(<QueryClientProvider client={client}>{panel}</QueryClientProvider>);
      expect(html).toContain(error_code ? message + label : message);
      if (error_code === null) expect(html).not.toContain('<small class="text-xs text-muted font-mono">');
    }
  }
});
