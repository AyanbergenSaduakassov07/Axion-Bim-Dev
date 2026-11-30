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

test("P19/R6: beam check on B1 gives the known answer, flagged not for design", async ({ page, request }) => {
  test.setTimeout(180_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Beam Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  const file = { name: "rev1.ifc", mimeType: "application/octet-stream", buffer: readFileSync(path.join(ROOT, "apps/web/.e2e/rev1.ifc")) };
  const { job_id } = await json<{ job_id: number }>(request.post(`${API}/models/${model.id}/revisions`, { multipart: { file, stage: "unknown" } }));
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 }).toBe("done");
  const [rev] = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));
  const { items } = await json<{ items: { name: string; global_id: string }[] }>(request.get(`${API}/revisions/${rev.id}/elements?limit=500`));
  const b1 = items.find((e) => e.name === "B1")!.global_id;

  await page.goto(`/revisions/${rev.id}/explorer?focus=${encodeURIComponent(b1)}`);
  await expect(page.getByRole("note").filter({ hasText: "Not for design — unverified analysis" })).toBeVisible();

  // nothing entered: recorded as insufficient data with the missing fields named
  await page.getByRole("button", { name: "Run beam check" }).click();
  const run = page.getByTestId("analysis-run");
  await expect(run).toContainText("Insufficient data", { timeout: 60_000 });
  await expect(run).toContainText("e_pa");

  await page.getByLabel("E, GPa").fill("200");
  await page.getByLabel("I, cm⁴").fill("8000");
  await page.getByLabel("Uniform load, kN/m").fill("12");
  await page.getByLabel("Load factor").fill("1");
  await page.getByLabel("The axis endpoints in the IFC are the support centres.").check();
  await page.getByRole("button", { name: "Run beam check" }).click();
  await expect(run).toContainText("Calculated", { timeout: 60_000 });
  for (const [label, value] of [["Span, m", "6"], ["Reaction at each support, kN", "36"], ["Max moment, kN·m", "54"], ["Max deflection, mm", "12.656"]])
    await expect(run.getByRole("definition").filter({ hasText: value }).first(), label).toBeVisible();
});
