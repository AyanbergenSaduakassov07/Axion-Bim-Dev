import { expect, test, type Page } from "@playwright/test";
import { explorerUrl, viewerApi } from "./viewer-fixture";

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
