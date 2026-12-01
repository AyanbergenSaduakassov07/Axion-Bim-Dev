import { expect, test, type APIRequestContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const IFC = (name: string) => path.join(ROOT, `apps/web/.e2e/${name}.ifc`);
const IDS = path.join(ROOT, "examples/ids/structural-basic.ids");
const SHOTS = process.env.AXIOM_SHOTS;
const API = "/api/v1";

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/** Upload one revision through the API and wait for its pipeline (ingest → audit → compare) to finish. */
async function upload(request: APIRequestContext, modelId: number, name: string, idsHash?: string): Promise<void> {
  const file = { name: `${name}.ifc`, mimeType: "application/octet-stream", buffer: readFileSync(IFC(name)) };
  const { job_id } = await json<{ job_id: number }>(
    request.post(`${API}/models/${modelId}/revisions`, { multipart: { file, stage: "unknown", ...(idsHash && { ids_hash: idsHash }) } }),
  );
  await expect
    .poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 })
    .toBe("done");
}

test("r2 → r3: recurring MAT-001 on C2 is listed and focuses C2 in the viewer", async ({ page, request }) => {
  test.setTimeout(180_000); // three pipeline jobs + viewer load
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Revision Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  const ids = { name: "structural-basic.ids", mimeType: "application/xml", buffer: readFileSync(IDS) };
  const { ids_hash } = await json<{ ids_hash: string }>(request.post(`${API}/ids`, { multipart: { file: ids } }));
  for (const name of ["rev1", "rev2", "rev3"]) await upload(request, model.id, name, ids_hash);

  const revs = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));
  const [r2, r3] = revs.slice(-2).map((r) => r.id);
  const [cmp] = await json<{ id: number; base_revision_id: number }[]>(request.get(`${API}/revisions/${r3}/comparisons`));
  const events = await json<{ event: string; rule_id: string; element_name: string; global_id: string }[]>(
    request.get(`${API}/comparisons/${cmp.id}/events`),
  );
  // revisions.yaml rev2_rev3: MAT-001 {C2: recurring}
  const c2 = events.find((e) => e.event === "recurring" && e.rule_id === "MAT-001" && e.element_name === "C2")!;
  expect(c2).toBeTruthy();

  await page.goto(`/models/${model.id}/revisions?base=${r2}&head=${r3}`);
  const recurring = page.getByRole("region", { name: "recurring findings" });
  await expect(recurring).toBeVisible();
  await page.waitForFunction(() => (window as any).__axiomViewer, null, { timeout: 60_000 });
  await recurring.getByRole("button", { name: /recurring MAT-001 C2/ }).click();
  await expect
    .poll(() => page.evaluate(() => (window as any).__axiomViewer.lastFocused()), { timeout: 60_000 })
    .toBe(c2.global_id);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/revisions.png`, fullPage: true });

  await page.goto(`/revisions/${r3}/quantities`);
  await expect(page.getByRole("columnheader", { name: "Δ vs r2" })).toBeVisible();
  const height = page.getByRole("row").filter({ hasText: "Qto_WallBaseQuantities.Height" });
  await expect(height.getByRole("cell", { name: "3.00", exact: true })).toBeVisible();
  await expect(height.getByRole("cell").last()).toHaveText("—");
});

test("re-exported C1: an editor confirms the suggested match and the re-compare shows it as modified", async ({ page, request }) => {
  test.setTimeout(150_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Reexport Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  await upload(request, model.id, "rev1");
  await upload(request, model.id, "rev1-reexport");
  const [r1, r2] = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));

  await page.goto(`/models/${model.id}/revisions?base=${r1.id}&head=${r2.id}`);
  const panel = page.getByRole("region", { name: "Possible re-exported elements" });
  const row = panel.getByRole("row").filter({ hasText: "IfcColumn" });
  await expect(row).toContainText("same position");
  await expect(page.getByText("+1 added · −1 removed · 0 modified")).toBeVisible();
  const recompare = panel.getByRole("button", { name: "Re-compare with confirmed matches" });
  await expect(recompare).toBeDisabled(); // nothing confirmed yet
  await row.getByRole("button", { name: /^Confirm / }).click();
  await expect(row).toContainText("Confirmed");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/identity-matches.png`, fullPage: true });
  await recompare.click();
  await expect(page.getByText("+0 added · −0 removed · 1 modified")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("cell", { name: "identity", exact: true })).toBeVisible(); // property change row for the pair
});

test("query reads a selected revision and requires opt-in to unverified evidence", async ({ page, request }) => {
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Query Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  await upload(request, model.id, "rev1");
  await upload(request, model.id, "rev2");
  const [r1, r2] = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));

  await page.goto(`/revisions/${r1.id}/quantities`);
  await page.getByRole("tab", { name: "Model", exact: true }).click();
  await page.getByRole("tabpanel", { name: "Model", exact: true }).getByRole("link", { name: "Model query", exact: true }).click();
  await page.getByRole("combobox", { name: "Revision", exact: true }).selectOption(String(r2.id));
  await page.getByRole("combobox", { name: "Vocabulary pack" }).selectOption("synthetic-structural@1.0.0"); // the bSI pack sorts first
  await page.getByRole("checkbox", { name: "material", exact: true }).check();
  await page.getByRole("button", { name: "Add filter" }).click();
  await page.getByLabel("Value", { exact: true }).fill("C1");
  await page.getByRole("button", { name: "Run query" }).click();
  await expect(page.getByRole("row").filter({ hasText: "C1" })).toContainText("S355");
  await expect(page.getByText("synthetic-structural@1.0.0", { exact: true })).toBeVisible();

  await page.getByRole("checkbox", { name: "load bearing", exact: true }).check();
  await page.getByRole("button", { name: "Run query" }).click();
  await expect(page.getByRole("alert")).toContainText("Mapping not verified");
  await expect(page.getByRole("alert")).toContainText("column_load_bearing");
  await page.getByRole("checkbox", { name: "Include unverified (non-authoritative)" }).click(); // the rerun remounts the box; check() would re-read a detached node
  await expect(page.getByText("Non-authoritative", { exact: true })).toBeVisible();
  await expect(page.getByText("Pset_ColumnCommon.LoadBearing", { exact: true })).toBeVisible();
});
