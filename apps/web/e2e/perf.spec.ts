import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { explorerUrl, viewerApi } from "./viewer-fixture";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const API = "/api/v1";

// P25 exit gate 5 on a real large model. The model is not in git:
// AXIOM_PERF_IFC=/abs/path/ISSUE_098_R8_F1_MAB_AR_M3_XX_XXX_MO_7000.ifc npx playwright test perf
const ifc = process.env.AXIOM_PERF_IFC;
const REVISION = 201;
const SWITCH_BUDGET_MS = 300;
const LONG_TASK_BUDGET_MS = 200;
const QUIET_MS = 2_000;

// Budgets are for a real GPU; headless Chromium's default software GL takes ~300 ms per frame of this model.
test.use({ launchOptions: { args: ["--enable-gpu", "--ignore-gpu-blocklist", "--use-angle=metal"] } });

// Time from the route change until the target page is the visible one, measured in the page.
function switchTo(page: Page, url: string, canvasVisible: boolean): Promise<number> {
  return page.evaluate(([u, visible]) => new Promise<number>((resolve) => {
    const t0 = performance.now();
    history.pushState({}, "", u);
    dispatchEvent(new PopStateEvent("popstate"));
    const tick = () => {
      const canvas = document.querySelector('#workspace-page canvas[data-kept="1"]');
      const shown = !!canvas && !canvas.closest('[aria-hidden="true"]');
      if (shown === visible) requestAnimationFrame(() => resolve(performance.now() - t0));
      else requestAnimationFrame(tick);
    };
    tick();
  }), [url, canvasVisible] as const);
}

test("tab switches on a large model stay under budget without reloading it", async ({ page }) => {
  test.skip(!ifc, "Set AXIOM_PERF_IFC to a large IFC (the 73 MB hospital model).");
  test.setTimeout(600_000);
  const api = await viewerApi(page, {
    deliveries: [{ id: REVISION, modelId: 1, name: "Hospital", path: ifc! }], latest: [REVISION],
  });
  await page.goto(explorerUrl(REVISION));
  const gl = await page.evaluate(() => {
    const ctx = document.createElement("canvas").getContext("webgl2");
    const info = ctx?.getExtension("WEBGL_debug_renderer_info");
    return info ? String(ctx!.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "unknown";
  });
  await page.waitForFunction(() => window.__axiomViewer?.revisionIds()?.length, null, { timeout: 0, polling: 500 });
  await page.locator("#workspace-page canvas").first().evaluate((c) => c.setAttribute("data-kept", "1"));
  await page.evaluate(() => {
    const w = window as unknown as { __longTasks: number[]; __lastLong: number };
    w.__longTasks = [];
    w.__lastLong = performance.now();
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        w.__longTasks.push(e.duration);
        w.__lastLong = e.startTime + e.duration;
      }
    }).observe({ type: "longtask" });
  });
  // First load ends when the staged reveal has drawn its last chunk: QUIET_MS with no long task.
  const loadStart = Date.now();
  await page.waitForFunction(
    (quiet) => performance.now() - (window as unknown as { __lastLong: number }).__lastLong > quiet,
    QUIET_MS, { timeout: 0, polling: 250 },
  );
  const revealMs = Date.now() - loadStart - QUIET_MS;
  await page.evaluate(() => { (window as unknown as { __longTasks: number[] }).__longTasks = []; });

  const times: number[] = [];
  for (let trip = 0; trip < 3; trip++) {
    times.push(await switchTo(page, `/revisions/${REVISION}/quality`, false));
    times.push(await switchTo(page, explorerUrl(REVISION), true));
  }
  const longTasks = await page.evaluate(() => (window as unknown as { __longTasks: number[] }).__longTasks);
  test.info().annotations.push({ type: "perf", description: JSON.stringify({ gl, revealMs, times, longTasks }) });

  expect(api.opened).toEqual([REVISION]); // the model file is fetched once
  expect(Math.max(...times)).toBeLessThan(SWITCH_BUDGET_MS);
  expect(Math.max(0, ...longTasks)).toBeLessThan(LONG_TASK_BUDGET_MS);
});

// Whole-app pass (W62 row 12): cold load of each page of a project until its main content shows.
// Corpus: AXIOM_PERF_IFC when set (three uploads: two revisions of one model plus a second model), else the largest e2e fixtures.
const PAGE_BUDGET_MS = { overview: 2_000, explorer: 5_000, quality: 2_000, clash: 3_000, comparison: 3_000 };

test("page load budgets on the largest corpus: Overview, Explorer, Quality, Clash, Comparison", async ({ page, request }) => {
  test.skip(!process.env.AXIOM_PERF_IFC, "set AXIOM_PERF_IFC to run the page load budgets (jobs can take up to 600 s)");
  test.setTimeout(900_000);
  test.info().annotations.push({ type: "corpus", description: ifc ?? "e2e fixtures" });
  const json = async <T,>(r: ReturnType<typeof request.get>): Promise<T> => {
    const res = await r;
    expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
    return (await res.json()) as T;
  };
  const e2e = (name: string) => path.join(ROOT, `apps/web/.e2e/${name}.ifc`);
  const files = ifc ? [ifc, ifc, ifc] : [e2e("rev1"), e2e("rev3"), e2e("clash-mep")];
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: `Perf ${Date.now()}` } }));
  const models: number[] = [];
  const revisions: number[] = [];
  for (const [i, [model, file]] of ([["A", files[0]], ["A", files[1]], ["B", files[2]]] as const).entries()) {
    if (model === "B" || i === 0) models.push((await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: model } }))).id);
    // a trailing newline gives the second upload of the same file its own hash, so it becomes a new revision
    const buffer = i === 1 && ifc ? Buffer.concat([readFileSync(file), Buffer.from("\n")]) : readFileSync(file);
    const { job_id } = await json<{ job_id: number }>(request.post(`${API}/models/${models.at(-1)}/revisions`, {
      multipart: { stage: "unknown", file: { name: path.basename(file), mimeType: "application/octet-stream", buffer } }, timeout: 0,
    }));
    await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 600_000, intervals: [1_000] }).toBe("done");
  }
  for (const m of models) revisions.push(...(await json<{ id: number }[]>(request.get(`${API}/models/${m}/revisions`))).map((r) => r.id));
  const [r1, r2] = revisions;
  const { job_id } = await json<{ job_id: number }>(request.post(`${API}/projects/${project.id}/clash-runs`, { data: {}, timeout: 0 }));
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 600_000, intervals: [1_000] }).toBe("done");

  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const ready = {
    overview: () => page.getByRole("tablist", { name: "Models" }).waitFor(),
    clash: () => page.getByTestId("clash-results").locator("tbody tr").first().waitFor(),
    quality: () => page.getByTestId("finding-count").waitFor(),
    explorer: async () => {
      await page.locator("#workspace-page canvas").first().waitFor();
      await page.getByRole("region", { name: "Spatial structure" }).getByRole("button").first().waitFor();
    },
    comparison: () => page.getByText("Elements changed").first().waitFor(), // the KPI strip of ComparisonView
  };
  const url = {
    overview: `/projects/${project.id}`, clash: `/projects/${project.id}`, quality: `/revisions/${r1}/quality`,
    explorer: explorerUrl(r1), comparison: `/models/${models[0]}/revisions?base=${r1}&head=${r2}`,
  };
  const times: Record<string, number> = {};
  for (const name of ["overview", "clash", "quality", "explorer", "comparison"] as const) {
    await page.goto("about:blank"); // cold page every time; the server and the IndexedDB fragment cache stay warm
    const t0 = Date.now();
    await page.goto(url[name]);
    await ready[name]().catch(() => { throw new Error(`${name} never became ready`); });
    times[name] = Date.now() - t0;
    console.log("PAGE_MS", name, times[name]);
  }
  test.info().annotations.push({ type: "perf-pages", description: JSON.stringify(times) });
  console.log("PAGE_TIMES_MS", JSON.stringify(times));
  for (const name of Object.keys(times) as (keyof typeof times)[]) expect.soft(times[name], name).toBeLessThan(PAGE_BUDGET_MS[name as keyof typeof PAGE_BUDGET_MS]);
});
