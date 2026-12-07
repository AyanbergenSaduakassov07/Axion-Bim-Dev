import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const API = "/api/v1";
const SHOTS = process.env.AXIOM_SHOTS;

/** Click a download control and return the saved file's name and bytes. */
async function grab(page: Page, click: () => Promise<void>): Promise<{ name: string; bytes: Buffer }> {
  const [dl] = await Promise.all([page.waitForEvent("download"), click()]);
  const file = await dl.path();
  return { name: dl.suggestedFilename(), bytes: readFileSync(file!) };
}

/** An XLSX is a zip whose central directory names the workbook part in plain text. */
function expectXlsx(f: { name: string; bytes: Buffer }) {
  expect(f.name).toMatch(/\.xlsx$/);
  expect(f.bytes.subarray(0, 2).toString()).toBe("PK");
  expect(f.bytes.includes("xl/workbook.xml")).toBeTruthy();
}

test("T37/T40: required sections, model section tag, quantities and findings XLSX", async ({ page, request }) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const res = await request.post(`${API}/projects`, { data: { name: `Sections ${Date.now()}` } });
  expect(res.ok()).toBeTruthy();
  const { id } = (await res.json()) as { id: number };

  // required sections from the ИТЗ
  await page.goto(`/projects/${id}`);
  await expect(page.getByText("No required sections configured")).toBeVisible();
  await page.getByText("Choose required sections from the project's EIR").click();
  await page.getByRole("checkbox", { name: "АР", exact: true }).check();
  await page.getByRole("checkbox", { name: "КР", exact: true }).check();
  await page.locator("details").getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("АР, КР", { exact: true })).toBeVisible();

  // a model created with a section; the coordination check names the missing one
  const create = page.locator("form").filter({ has: page.getByLabel("Model name") });
  await create.getByLabel("Project section").selectOption("АР");
  await page.getByLabel("Model name").fill("Architecture");
  await page.getByRole("button", { name: /create model/i }).click();
  await expect(page.locator("[aria-selected]", { hasText: "Architecture" })).toContainText("АР");
  await expect(page.getByText("Model sections")).toBeVisible();
  await expect(page.getByText("Missing sections: КР")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/sections.png`, fullPage: true });

  // retag the model through Model settings
  const settings = page.locator("form").filter({ has: page.getByLabel("Project section") }).filter({ hasNot: page.getByLabel("Model name") });
  await settings.getByLabel("Project section").selectOption("КР");
  await settings.getByRole("button", { name: "Save" }).click();
  await expect(page.locator("[aria-selected]", { hasText: "Architecture" })).toContainText("КР");

  // upload a revision, then the XLSX downloads
  const models = (await (await request.get(`${API}/projects/${id}/models`)).json()) as { id: number }[];
  const file = { name: "rev1.ifc", mimeType: "application/octet-stream", buffer: readFileSync(path.join(ROOT, "apps/web/.e2e/rev1.ifc")) };
  const up = await request.post(`${API}/models/${models[0].id}/revisions`, { multipart: { file, stage: "unknown" } });
  expect(up.ok()).toBeTruthy();
  const { job_id } = (await up.json()) as { job_id: number };
  await expect.poll(async () => ((await (await request.get(`${API}/jobs/${job_id}`)).json()) as { status: string }).status, { timeout: 60_000 }).toBe("done");
  const [rev] = (await (await request.get(`${API}/models/${models[0].id}/revisions`)).json()) as { id: number }[];

  await page.goto(`/revisions/${rev.id}/quantities`);
  expectXlsx(await grab(page, () => page.getByRole("button", { name: "Download XLSX" }).click()));
  await page.goto(`/revisions/${rev.id}/quantities?by=property`);
  await page.getByLabel("Property set").fill("Pset_WallCommon");
  await page.getByLabel("Property name").fill("IsExternal");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/pset=Pset_WallCommon/);
  expectXlsx(await grab(page, () => page.getByRole("button", { name: "Download XLSX" }).click()));

  await page.goto(`/revisions/${rev.id}/quality`);
  await page.getByText("Export report").click();
  await expect(page.getByRole("link", { name: "Submission package" })).toHaveAttribute(
    "href", /^\/api\/v1\/audits\/\d+\/submission\?lang=en$/,
  );
  expectXlsx(await grab(page, () => page.getByRole("button", { name: "Findings XLSX (Excel)" }).click()));
});
