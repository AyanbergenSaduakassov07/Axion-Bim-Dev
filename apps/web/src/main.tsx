import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import "./index.css";
import { Explorer } from "./pages/Explorer";
import { Overview } from "./pages/Overview";
import { Projects } from "./pages/Projects";
import { Quality } from "./pages/Quality";
import { Quantities } from "./pages/Quantities";
import { Query } from "./pages/Query";
import { Revisions } from "./pages/Revisions";
import { Upload } from "./pages/Upload";
import { Account } from "./pages/Account";
import { Invite } from "./pages/Invite";
import { Members } from "./pages/Members";
import { LangProvider, useT } from "./i18n";
import { Shell } from "./shell/Shell";
import { Empty } from "./ui";
import { CopilotChat } from "./copilot/CopilotChat";

function NotFound() {
  return <Empty>{useT().t("Page not found.")}</Empty>;
}

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 10_000 } } });

// HMR re-runs this module; reuse the root instead of calling createRoot twice on the same node (dev-only warning).
const w = window as unknown as { __axiomRoot?: Root };
w.__axiomRoot ??= createRoot(document.getElementById("root")!);
w.__axiomRoot.render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <LangProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Projects />} />
            <Route path="projects/:projectId" element={<Overview />} />
            <Route path="projects/:projectId/members" element={<Members />} />
            <Route path="account" element={<Account />} />
            <Route path="invite/:code" element={<Invite />} />
            <Route path="projects/:projectId/copilot" element={<CopilotChat />} />
            <Route path="models/:modelId/upload" element={<Upload />} />
            <Route path="revisions/:revisionId/quality" element={<Quality />} />
            <Route path="revisions/:revisionId/explorer" element={<Explorer />} />
            <Route path="revisions/:revisionId/quantities" element={<Quantities />} />
            <Route path="revisions/:revisionId/query" element={<Query />} />
            <Route path="models/:modelId/revisions" element={<Revisions />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </LangProvider>
    </QueryClientProvider>
  </StrictMode>,
);
