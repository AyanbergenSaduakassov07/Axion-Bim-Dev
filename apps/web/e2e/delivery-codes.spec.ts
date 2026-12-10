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
  const check = () => schedule.getByRole("button", { name: "Check", exact: true }).click();
  await schedule.getByLabel("Schedule text").fill("number,name,area_m2\n101,Office,20\n");
  await check();
  const row = page.getByRole("row").filter({ hasText: "101" });
  await expect(row.getByRole("cell", { name: "Missing in model" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Missing in schedule" })).toHaveCount(0);

  // W40: a semicolon text file loads into the text box; .xlsx and .pdf go to their upload routes
  const file = schedule.getByLabel(/^Schedule file/);
  await file.setInputFiles({ name: "rooms.txt", mimeType: "text/plain", buffer: Buffer.from("number;name;area_m2\n202;Lab;30\n") });
  await expect(schedule.getByLabel("Schedule text")).toHaveValue(/202;Lab/);
  await check();
  await expect(page.getByRole("row").filter({ hasText: "202" }).getByRole("cell", { name: "Missing in model" })).toBeVisible();
  for (const name of ["rooms.xlsx", "rooms.pdf"]) {
    const sent = page.waitForResponse((r) => r.url().endsWith(`/schedule-check/${name.split(".")[1]}`));
    await file.setInputFiles({ name, mimeType: "application/octet-stream", buffer: Buffer.from("not a schedule") });
    await expect(schedule.getByLabel("Schedule text")).toBeHidden();
    await check();
    expect((await sent).status()).toBe(400);
    await expect(schedule.getByRole("alert")).toBeVisible();
    await schedule.getByRole("button", { name: "Clear schedule file" }).click();
  }
});
