import { expect, test } from "@playwright/test";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const REV1 = path.join(ROOT, "apps/web/.e2e/rev1.ifc");
const IDS = path.join(ROOT, "examples/ids/structural-basic.ids");
const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo

test("upload rev1, wait for the job, Quality Center shows the golden findings", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Project name").fill("Smoke Tower");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(/\/projects\/\d+$/); // creating a project opens it
  const projectUrl = page.url();

  await page.getByLabel("Model name").fill("Structure");
  await page.getByRole("button", { name: "Create model" }).click();
  await page.getByRole("link", { name: "Upload revision" }).click();
  await page.waitForURL(/\/upload$/); // the overview has its own upload card for an empty model

  // the card can remount while the page's first queries settle; pick again until the name shows
  await expect(async () => {
    await page.getByLabel("IFC file").setInputFiles(REV1);
    await expect(page.getByText(/rev1\.ifc \(/)).toBeVisible({ timeout: 1_000 });
  }).toPass();
  await page.getByLabel("IDS requirements (optional)").selectOption("new"); // new file joins the project library
  await page.getByLabel("IDS file").setInputFiles(IDS);
  const submit = page.getByRole("button", { name: "Upload and audit" });
  await expect(submit).toBeDisabled();
  await page.getByRole("combobox", { name: "Stage", exact: true }).selectOption({ label: "Unknown (strict)" });
  await submit.click();
  await page.getByRole("link", { name: "Open findings" }).click({ timeout: 45_000 });

  // rev1 golden: 18 findings (was 4: MAT-001 and IDS STR-COL on C2, C3, before later rule ports)
  await expect(page.getByTestId("finding-count")).toHaveText("18 of 18 findings");
  await expect(page.getByTestId("mhi-score")).toHaveText("95.3"); // moved with the wave 17 bSI rule ports, not advisory rules
  await expect(page.getByTestId("gate-decision")).toHaveText("Findings, none blocking"); // open high findings, none critical
  await expect(page.getByText("Requirements checked: structural-basic")).toBeVisible(); // library name, not a hash

  const list = page.getByRole("list", { name: "Findings" });
  await list.getByRole("button", { expanded: false }).first().click();
  await list.getByRole("row").first().press("Enter");
  const detail = page.getByRole("region", { name: "Finding detail" });
  await expect(detail).toBeVisible();
  // issue history (D-41): a state change is recorded and listed with the name typed by the user
  await detail.getByLabel("Your name").fill("E2E reviewer");
  await detail.getByLabel("Your name").blur();
  // the name just typed enables the freeze button at once, with no other change in between (2026-11-11 user test)
  const certificate = page.getByTestId("certificate");
  await certificate.getByRole("button", { name: "Freeze check result" }).click();
  await expect(certificate).toContainText("by E2E reviewer: Findings, none blocking");
  await detail.getByRole("combobox", { name: "State", exact: true }).selectOption("disputed");
  await detail.getByText("History").press("Enter"); // keyboard: the toggle can sit below the side panel fold
  await expect(detail.getByText("State: open → disputed · E2E reviewer")).toBeVisible();
  await detail.getByRole("combobox", { name: "State", exact: true }).selectOption("open"); // restore: the rest of the test expects open findings
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/quality.png`, fullPage: true });

  // groups load their rows on expand; the search is an exact GlobalId filter on the server (P23 T27)
  // open one group only: the table caps open groups (MAX_OPEN_RULES), so expanding all of them never terminates
  await list.getByRole("button", { name: /^MAT-001/ }).click();
  const c3 = (await list.getByRole("row").filter({ hasText: "C3" }).first().getByRole("gridcell").nth(2).textContent())!.trim();
  await page.getByLabel("GlobalId", { exact: true }).fill(c3);
  await expect(page.getByTestId("finding-count")).toHaveText("2 of 2 findings");

  // finding row → viewer focuses the same GlobalId (dev-only hook)
  await page.waitForFunction(() => (window as any).__axiomViewer, null, { timeout: 60_000 });
  const row = list.getByRole("row").first();
  await row.click();
  const gid = (await row.getByRole("gridcell").nth(2).textContent())!.trim();
  await expect.poll(() => page.evaluate(() => (window as any).__axiomViewer.lastFocused())).toBe(gid);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/quality-3d.png`, fullPage: true });

  // navigation buttons + keys move the camera (trackpad users have no easy orbit/pan)
  const distance = () => page.evaluate(() => (window as any).__axiomViewer.distance() as number);
  const settled = async () => {
    // the focus transition from the row click may still be running; read once the camera stops moving
    let last = -1;
    await expect.poll(async () => { const d = await distance(); const still = Math.abs(d - last) < 1e-6; last = d; return still; }).toBe(true);
    return last;
  };
  const before = await settled();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(distance).toBeLessThan(before * 0.9);
  await page.getByRole("button", { name: "Fit model" }).click();
  await expect.poll(distance).toBeGreaterThan(before * 0.99); // fit transition done
  await page.getByRole("application").press("-");
  await expect.poll(distance).toBeGreaterThan(before * 1.1);

  // Explorer: tree pick shows the properties palette with its findings
  await page.getByRole("tab", { name: "Model", exact: true }).click();
  await page.getByRole("tabpanel", { name: "Model", exact: true }).getByRole("link", { name: "3D view", exact: true }).click();
  await page.getByRole("button", { name: /^C3 IfcColumn/ }).click();
  const properties = page.getByRole("complementary", { name: "Properties" });
  await expect(properties.getByText(gid, { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(properties.getByText("Findings (2)", { exact: true })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => (window as any).__axiomViewer?.lastFocused()), { timeout: 60_000 })
    .toBe(gid); // a pick made while the viewer loads is applied once it is ready
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/explorer.png`, fullPage: true });

  // P22 T2: two picks on the focused column give a point-to-point distance; Esc leaves measure mode
  const probe = () => page.evaluate((g) => (window as any).__axiomViewer.inspect({ revisionId: -1, globalId: g }), gid);
  await expect.poll(async () => (await probe())?.inView, { timeout: 20_000 }).toBe(true); // any surface under the column centre will do
  const spot = await probe();
  const toolbar = page.getByRole("toolbar", { name: "3D navigation" });
  await expect(toolbar.getByRole("button", { name: "Fit model" })).toBeVisible();
  await toolbar.getByRole("button", { name: "Measure" }).click();
  await page.mouse.click(spot.mouse[0], spot.mouse[1]);
  await expect(page.getByText("Click two points on the model. Esc stops.")).toBeVisible();
  await page.mouse.click(spot.mouse[0], spot.mouse[1] + 6);
  const result = page.getByTestId("measure-result");
  await expect(result).toContainText(/Distance\s*\d+\.\d{3} m/);
  expect(Number((await result.locator("dd").first().textContent())!.replace(/[^\d.]/g, ""))).toBeGreaterThan(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/measure.png`, fullPage: true });
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Measure" })).toHaveAttribute("aria-pressed", "false");

  // project page: decision per timeline row and for the whole project (D-38, D-39)
  await page.goto(projectUrl);
  await expect(page.getByTestId("timeline-decision")).toHaveText("Findings, none blocking");
  await expect(page.getByTestId("project-decision")).toHaveText("Findings, none blocking");
  if (SHOTS) {
    await expect(page.getByText("Elements by class")).toBeVisible();
    await page.screenshot({ path: `${SHOTS}/overview.png`, fullPage: true });
  }
});
