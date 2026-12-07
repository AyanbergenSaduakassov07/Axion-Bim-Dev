import { expect, test, type APIRequestContext } from "@playwright/test";
import path from "node:path";

// G-16 end to end: the Overview TIDP/MIDP panel compares a plan CSV with the project's latest deliveries.
const REV1 = path.resolve(import.meta.dirname, "../.e2e/rev1.ifc");
const API = "/api/v1";

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

test("delivery plan check marks delivered, unmet, missing and unplanned containers", async ({ page, request }) => {
  test.setTimeout(120_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Plan Tower" } }));
  const arch = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Architecture" } }));
  // Structure has no upload, so it counts as missing
  await json(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));

  await page.goto(`/models/${arch.id}/upload`);
  await page.getByLabel("IFC file").setInputFiles(REV1);
  await page.getByRole("combobox", { name: "Stage", exact: true }).selectOption({ label: "Design" });
  await page.getByLabel(/Suitability code/).fill("S2");
  await page.getByLabel(/Revision code/).fill("P01");
  await page.getByRole("button", { name: "Upload and audit" }).click();
  await expect(page.getByRole("link", { name: "Open Quality Center" })).toBeVisible({ timeout: 60_000 });

  await page.goto(`/projects/${project.id}`);
  const form = page.locator("form").filter({ hasText: "TIDP/MIDP CSV" });
  const csv = form.getByLabel("TIDP/MIDP CSV");

  // A bad header surfaces the API's 422 message instead of a result table
  await csv.fill("name,suitability\nArchitecture,S2\n");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  await expect(form.getByText(/invalid header/)).toBeVisible();

  await csv.fill("container,suitability,due_stage\narchitecture,S2,design\nStructure,S2,design\nMEP,,\n");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  const row = (name: string) => page.getByRole("row").filter({ has: page.getByRole("cell", { name, exact: true }) });
  await expect(row("architecture").getByRole("cell", { name: "Delivered" })).toBeVisible();
  await expect(row("Structure").getByRole("cell", { name: "Missing container" })).toBeVisible();
  await expect(row("MEP").getByRole("cell", { name: "Missing container" })).toBeVisible();

  // A1 (published) needs a higher CDE state than S2 (shared): unmet
  await csv.fill("container,suitability,due_stage\nArchitecture,A1,construction\n");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  await expect(row("Architecture").getByRole("cell", { name: "Suitability requirement unmet" })).toBeVisible();

  // A BEP order ranks codes within one CDE state: S2 no longer meets a planned S3
  await csv.fill("container,suitability,due_stage\nArchitecture,S3,design\n");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  await expect(row("Architecture").getByRole("cell", { name: "Delivered" })).toBeVisible();
  await form.getByLabel(/Suitability order from the BEP/).fill("S1, S2, S3, S4");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  await expect(row("Architecture").getByRole("cell", { name: "Suitability requirement unmet" })).toBeVisible();
  await form.getByLabel(/Suitability order from the BEP/).fill("");

  // A delivered model left out of the plan is unplanned
  await csv.fill("container,suitability,due_stage\nStructure,S2,design\n");
  await form.getByRole("button", { name: "Check", exact: true }).click();
  await expect(row("Architecture").getByRole("cell", { name: "Unplanned container" })).toBeVisible();
});
