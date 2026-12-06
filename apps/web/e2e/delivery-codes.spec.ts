import { expect, test, type APIRequestContext } from "@playwright/test";
import path from "node:path";

// Wave 18 UI end to end: ISO 19650 codes on upload (G-16) and the drawing-schedule cross-check (G-12).
const REV1 = path.resolve(import.meta.dirname, "../.e2e/rev1.ifc");
const API = "/api/v1";

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

test("upload stores suitability and revision codes; schedule check flags a room missing in the model", async ({ page, request }) => {
  test.setTimeout(120_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Codes Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Architecture" } }));

  await page.goto(`/models/${model.id}/upload`);
  await page.getByLabel("IFC file").setInputFiles(REV1);
  await page.getByRole("combobox", { name: "Stage", exact: true }).selectOption({ label: "Design" });
  await page.getByLabel(/Suitability code/).fill("S2");
  await page.getByLabel(/Revision code/).fill("P01");
  await page.getByRole("button", { name: "Upload and audit" }).click();
  await expect(page.getByRole("link", { name: "Open Quality Center" })).toBeVisible({ timeout: 60_000 });

  const [revision] = await json<{ id: number; stage: string; suitability: string; revision_code: string }[]>(
    request.get(`${API}/models/${model.id}/revisions`),
  );
  expect(revision).toMatchObject({ stage: "design", suitability: "S2", revision_code: "P01" });

  // rev1 has no IfcSpace, so a scheduled room is missing in the model and nothing is missing in the schedule
  await page.goto(`/revisions/${revision.id}/rooms`);
  const schedule = page.locator("form").filter({ hasText: "Cross-check with drawing schedules" });
  await schedule.getByLabel("Schedule CSV").fill("number,name,area_m2\n101,Office,20\n");
  await schedule.getByRole("button", { name: "Check", exact: true }).click();
  const row = page.getByRole("row").filter({ hasText: "101" });
  await expect(row.getByRole("cell", { name: "Missing in model" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Missing in schedule" })).toHaveCount(0);
});
