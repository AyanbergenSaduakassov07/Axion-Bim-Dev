import { expect, test, type APIRequestContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const API = "/api/v1";

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

async function upload(request: APIRequestContext, projectId: number, name: string, file: string) {
  const model = await json<{ id: number }>(request.post(`${API}/projects/${projectId}/models`, { data: { name } }));
  const buffer = readFileSync(path.join(ROOT, "apps/web/.e2e", file));
  const { job_id } = await json<{ job_id: number }>(
    request.post(`${API}/models/${model.id}/revisions`, { multipart: { file: { name: file, mimeType: "application/octet-stream", buffer } } }),
  );
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 }).toBe("done");
}

test("P18: run a clash check across two models, page results, download BCF, open an element", async ({ page, request }) => {
  test.setTimeout(180_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Clash Tower" } }));
  await upload(request, project.id, "Structure", "clash-structure.ifc");
  await upload(request, project.id, "MEP", "clash-mep.ifc");

  await page.goto(`/projects/${project.id}`);
  await expect(page.getByLabel("Tolerance, mm")).toHaveValue("10");
  await page.getByRole("button", { name: "Run clash check" }).click();
  const results = page.getByTestId("clash-results");
  await expect(results.locator("tbody tr")).toHaveCount(2, { timeout: 60_000 }); // corpus: deep + contained
  await expect(page.getByTestId("clash-run")).toContainText("Tolerance 10 mm");
  await expect(results).toContainText("IfcBeam × IfcPipeSegment");

  const [bcf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download BCF" }).click()]);
  expect(bcf.suggestedFilename()).toMatch(/^axiom-clash-\d+\.bcf$/);

  // above every depth in the corpus: a second run with no clashes becomes the selected run
  await page.getByLabel("Tolerance, mm").fill("500");
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByText("No hard clashes deeper than the tolerance.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByLabel("Run").locator("option")).toHaveCount(2);

  // P18b clearance: everything closer than 50 mm (deep, shallow, touching, gap, contained, near; far is 100 mm)
  await page.getByLabel("Check").selectOption("clearance");
  await expect(page.getByLabel("Clearance, mm")).toHaveValue("50");
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByTestId("clash-run")).toContainText("Clearance 50 mm", { timeout: 60_000 });
  await expect(results.locator("tbody tr")).toHaveCount(6);
  await expect(results.locator("thead")).toContainText("Gap, mm");
  for (const gap of ["1.0", "30.0"]) await expect(results.getByRole("cell", { name: gap, exact: true })).toHaveCount(1); // gap, near
  await expect(results.getByRole("cell", { name: "0.0", exact: true })).toHaveCount(4); // deep, shallow, touching, contained
  await expect(page.getByLabel("Run").locator("option")).toHaveCount(3);

  await page.getByLabel("Run").selectOption({ index: 2 }); // oldest: the 10 mm hard run
  await expect(results.locator("thead")).toContainText("Depth, mm");
  await results.getByRole("link").first().click();
  await expect(page).toHaveURL(/\/revisions\/\d+\/explorer\?focus=/);
});
