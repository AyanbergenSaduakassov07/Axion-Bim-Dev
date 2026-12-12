import { expect, test, type Page } from "@playwright/test";
import { corpusFile, explorerUrl, FAR, projectUrl, SHARED, viewerApi } from "./viewer-fixture";

const corpus = process.env.AXIOM_CORPUS_DIR;
const schemes = [
  ["Design (Week 37)", "Sch_Week37.ifc"],
  ["Steel (BERNTS)", "Sch_BERNTS_Steel.ifc"],
  ["Structure (V&L)", "Sch_VL_Structural.ifc"],
  ["Utilities (HB)", "Sch_HB_Utilities.ifc"],
  ["Precast (WILLEMSEN)", "Sch_WILLEMSEN_Highrise.ifc"],
  ["Floor slabs (GEELEN)", "Sch_GEELEN_Slab_V3.ifc"],
] as const;
const bridgeEnds = ["3h5xHYCknQo86gAEvbdyOr", "3qOs3G7ezJAfxdbl6y0WHP"] as const;

type Identity = { revisionId: number; globalId: string };
type Inspection = { center: [number, number, number]; inView: boolean; highlighted: boolean; hit: boolean };
type Probe = {
  revisionIds(): number[];
  lastFocused(): string | null;
  distance(): number;
  focusElements(elements: Identity[]): Promise<unknown>;
  inspect(element: Identity): Promise<Inspection | null>;
};

declare global {
  interface Window { __axiomViewer?: Probe }
}

const element = (revisionId: number, globalId: string): Identity => ({ revisionId, globalId });
const inspect = (page: Page, identity: Identity) => page.evaluate(
  (ref) => window.__axiomViewer?.inspect(ref), identity,
);
const revisions = (page: Page) => page.evaluate(() => window.__axiomViewer?.revisionIds());
const distance = (page: Page) => page.evaluate(() => window.__axiomViewer?.distance() ?? 0);
// focus/zoom transitions animate; read the distance once the camera stops moving
async function settled(page: Page) {
  let last = -1;
  await expect.poll(async () => { const d = await distance(page); const still = Math.abs(d - last) < 1e-6; last = d; return still; }).toBe(true);
  return last;
}

async function openProjectScene(page: Page) {
  await page.goto(projectUrl);
  await page.getByRole("button", { name: "Open project 3D" }).click();
  await page.getByRole("button", { name: "Fit model" }).waitFor({ timeout: 0 });
}

test("federates project revisions in one scene", async ({ page }) => {
  test.skip(!corpus, "Set AXIOM_CORPUS_DIR to the directory of the downloaded IFCs.");
  const deliveries = schemes.map(([name, file], i) => ({
    id: 101 + i, modelId: 1 + i, name, path: corpusFile(corpus!, file),
  }));
  const api = await viewerApi(page, { deliveries, latest: deliveries.map((d) => d.id) });
  await page.goto(projectUrl);
  const open = page.getByRole("button", { name: "Open project 3D" });
  await expect(open).toBeEnabled();
  expect(api.opened).toEqual([]);
  await open.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/site references differ or are missing/i)).toBeVisible();
  await dialog.getByRole("button", { name: "Fit model" }).waitFor({ timeout: 0 });
  expect(await revisions(page)).toEqual([101, 102, 103, 104, 105, 106]);
  expect([...api.opened].sort()).toEqual([101, 102, 103, 104, 105, 106]);
  for (const { name } of deliveries) await expect(dialog.getByText(name, { exact: true })).toBeVisible();
  await expect(dialog.getByText("Awaiting delivery")).toHaveCount(0);

  // GEELEN panel 215 / 201 sits above the Week 37 floor field #782156.
  // Independently measured from IFC world geometry; the viewer uses Y-up axes.
  const floor = await inspect(page, element(101, "3l8729s$T2yg1XNoV_O7le"));
  const panel = await inspect(page, element(106, "Q000021f5G1Cx7G02QSE00"));
  expect(floor?.inView).toBe(true);
  expect(panel?.inView).toBe(true);
  expect(panel!.center[0] - floor!.center[0]).toBeCloseTo(0, 1);
  expect(panel!.center[1] - floor!.center[1]).toBeCloseTo(0.0985, 1);
  expect(panel!.center[2] - floor!.center[2]).toBeCloseTo(-0.054, 1);
});

test("focuses both elements on the clash result revisions", async ({ page }) => {
  const api = await viewerApi(page, { clashes: true, geo: "fail" });
  await page.goto(projectUrl);
  await expect(page.getByText(/incompatible map conversions/i)).toBeVisible();
  await expect(page.getByRole("button", { name: "Open project 3D" })).toBeDisabled();
  const buttons = page.getByRole("button", { name: "View clash in 3D" });
  await buttons.first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/Georeferencing failed on the latest revisions/)).toBeVisible();
  await dialog.getByRole("button", { name: "Fit model" }).waitFor({ timeout: 0 }); // geometry load is slow while corpus specs run in parallel
  expect(await revisions(page)).toEqual([11, 12]);
  expect([...api.opened].sort()).toEqual([11, 12]);
  const a = await inspect(page, element(11, SHARED));
  const b = await inspect(page, element(12, SHARED));
  expect(a).toMatchObject({ highlighted: true, inView: true });
  expect(b).toMatchObject({ highlighted: true, inView: true });
  expect(b!.center[0] - a!.center[0]).toBeCloseTo(12);
  expect((await inspect(page, element(11, FAR)))?.highlighted).toBe(false);
  expect(await distance(page)).toBeLessThan(40); // excludes the unrelated 60 m box

  await dialog.getByRole("button", { name: "Close 3D viewer" }).click();
  await buttons.nth(1).click();
  await expect(dialog.getByRole("status").filter({ hasText: "B · Services" })).toContainText("no renderable geometry");
  expect(await inspect(page, element(11, SHARED))).toMatchObject({ highlighted: true, inView: true });
});

test("clips and resets the section box", async ({ page }) => {
  await viewerApi(page, { latest: [11], geo: "not_evaluated" });
  await openProjectScene(page);
  const near = element(11, SHARED);
  const far = element(11, FAR);
  expect(await inspect(page, near)).toMatchObject({ hit: true });
  expect(await inspect(page, far)).toMatchObject({ hit: true });

  await page.getByRole("toolbar", { name: "3D navigation" }).getByRole("button", { name: "Section box", exact: true }).click();
  await expect(page.getByRole("group", { name: "Recentred scene coordinates" })).toBeVisible();
  const face = page.getByRole("slider", { name: "Maximum X" });
  for (let i = 0; i < 5; i++) await face.press("ArrowLeft");
  await expect.poll(() => inspect(page, far)).toMatchObject({ hit: false });
  expect(await inspect(page, near)).toMatchObject({ hit: true });

  await page.getByRole("button", { name: "Reset section box" }).click();
  await expect(page.getByRole("slider", { name: "Maximum X" })).toHaveValue("100");
  await expect.poll(() => inspect(page, far)).toMatchObject({ hit: true });
});

test("fits both ends of Chesapeake", async ({ page }) => {
  test.skip(!corpus, "Set AXIOM_CORPUS_DIR to the directory of the downloaded IFCs.");
  await viewerApi(page, {
    deliveries: [{ id: 201, modelId: 1, name: "Bridge-tunnel", path: corpusFile(corpus!, "chesapeake_bay_bridge_tunnel_4x3.ifc") }],
    latest: [201], geo: "not_evaluated",
  });
  await openProjectScene(page);
  const ends = bridgeEnds.map((guid) => element(201, guid));
  await page.evaluate((ref) => window.__axiomViewer!.focusElements([ref]), ends[0]);
  expect(await inspect(page, ends[0])).toMatchObject({ inView: true });
  expect(await inspect(page, ends[1])).toMatchObject({ inView: false });

  await page.getByRole("button", { name: "Fit model" }).click();
  await expect.poll(async () => (await Promise.all(ends.map((ref) => inspect(page, ref)))).map((end) => end?.inView)).toEqual([true, true]);
});

test("preserves single-model navigation", async ({ page }) => {
  await viewerApi(page);
  await page.goto(explorerUrl(11));
  await page.getByRole("button", { name: /^Near box IfcBuildingElementProxy/ }).click();
  // the tree renders before the fragments finish loading; a loaded CI runner needs longer than the 5 s default
  await expect.poll(() => page.evaluate(() => window.__axiomViewer?.lastFocused()), { timeout: 60_000 }).toBe(SHARED);
  const viewport = page.getByRole("application");
  await expect.poll(() => distance(page)).toBeLessThan(5);
  const local = await settled(page);
  await viewport.press("-");
  await expect.poll(() => distance(page)).toBeGreaterThan(local * 1.22);
  const zoomedOut = await settled(page);
  await viewport.press("=");
  await expect.poll(() => distance(page)).toBeLessThan(zoomedOut * 0.95);
  await viewport.press("f");
  await expect.poll(() => distance(page)).toBeGreaterThan(local * 3);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await page.getByRole("button", { name: "Fit model" }).click();
  await expect.poll(() => distance(page)).toBeGreaterThan(local * 3);
});

// P25 W44-T5: switching workspace tabs must not rebuild the 3D view (the freeze the owner saw on big models).
// The IndexedDB cache hides re-downloads, so the check is the canvas node itself surviving the round trip.
test("Explorer → Quality → Explorer keeps the same viewer canvas", async ({ page }) => {
  await viewerApi(page);
  await page.goto(explorerUrl(11));
  await page.waitForFunction(() => (window as any).__axiomViewer, null, { timeout: 60_000 });
  await page.locator("#workspace-page canvas").first().evaluate((c) => c.setAttribute("data-kept", "1"));
  const go = (url: string) => page.evaluate((u) => {
    history.pushState({}, "", u);
    dispatchEvent(new PopStateEvent("popstate"));
  }, url);
  for (let trip = 0; trip < 2; trip++) {
    await go("/revisions/11/quality");
    await page.waitForURL(/\/quality$/);
    await expect(page.locator('#workspace-page canvas[data-kept="1"]')).toBeHidden();
    await go(explorerUrl(11));
    await page.waitForURL(/\/explorer$/);
    await expect(page.locator('#workspace-page canvas[data-kept="1"]')).toBeVisible();
  }
});
