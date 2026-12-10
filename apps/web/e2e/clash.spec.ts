import { expect, test, type APIRequestContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import type { ClashResult, ClashRun } from "../src/api/client";
import { FAR, projectUrl, SHARED, viewerApi } from "./viewer-fixture";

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
    request.post(`${API}/models/${model.id}/revisions`, { multipart: { stage: "unknown", file: { name: file, mimeType: "application/octet-stream", buffer } } }),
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
  await expect(page.getByTestId("clash-compare")).toHaveText(/^Comparison unavailable: run #\d+ used different settings\.$/);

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

test("P20: triage clashes by pair, ignore rule, group, approve, compare runs", async ({ page, request }) => {
  test.setTimeout(240_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Clash Triage" } }));
  await upload(request, project.id, "Structure", "clash-structure.ifc");
  await upload(request, project.id, "MEP", "clash-mep.ifc");
  await upload(request, project.id, "Copy", "clash-structure.ifc");

  await page.goto(`/projects/${project.id}`);
  await expect(page.getByTestId("clash-ignore")).toContainText("IfcCovering"); // L4 defaults are shown
  const pairs = page.getByTestId("clash-pairs");
  await pairs.getByLabel("Structure × Copy", { exact: true }).uncheck();
  await pairs.getByLabel("MEP × Copy", { exact: true }).uncheck();
  await pairs.getByLabel("Structure × MEP · Responsible").fill("MEP team"); // T58 pair settings
  await expect(pairs.getByLabel("Structure × MEP · Insulation")).toBeChecked(); // W39 per-pair insulation
  await page.getByRole("button", { name: "Run clash check" }).click();
  const results = page.getByTestId("clash-results");
  await expect(results.locator("tbody tr")).toHaveCount(2, { timeout: 60_000 });
  await expect(page.getByTestId("clash-run")).toContainText("Model pairs: 1");
  await expect(page.getByTestId("clash-run")).toContainText("Structure × MEP: 10 mm · MEP team");
  await expect(page.getByTestId("clash-compare")).toHaveText("First run: 2 clashes, all first seen");
  await expect(page.getByTestId("clash-run-rules")).toContainText("IfcCovering × any class");
  await expect(results.getByText("First seen", { exact: true })).toHaveCount(2);

  await results.getByRole("button", { name: "Approve" }).first().click();
  await expect(results.getByText("Approved clash", { exact: true })).toHaveCount(1);
  await page.reload();
  await expect(results.getByText("Approved clash", { exact: true })).toHaveCount(1, { timeout: 30_000 });

  await page.getByLabel("Group by").selectOption("class_pair");
  const groups = page.getByTestId("clash-groups");
  await expect(groups.locator("tbody tr")).toHaveCount(2); // corpus: one clash per class pair
  await groups.getByRole("button", { name: "IfcBeam|IfcPipeSegment" }).click();
  await expect(page.getByTestId("clash-group")).toHaveText("IfcBeam|IfcPipeSegment");
  await expect(results.locator("tbody tr")).toHaveCount(1);
  await expect(results).toContainText("IfcBeam × IfcPipeSegment");
  await page.getByRole("button", { name: "All groups" }).click();
  await expect(groups).toBeVisible();

  // same pair again (the picker resets on reload): both clashes persist, approval carries over
  await pairs.getByLabel("Structure × Copy", { exact: true }).uncheck();
  await pairs.getByLabel("MEP × Copy", { exact: true }).uncheck();
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByTestId("clash-compare")).toContainText("0 new, 2 still active, 0 resolved", { timeout: 60_000 });
  await page.getByLabel("Group by").selectOption("none");
  await expect(results.getByText("Approved clash", { exact: true })).toHaveCount(1);

  // an ignore rule, written in the reverse orientation, hides the beam × pipe clash
  const ignore = page.getByTestId("clash-ignore");
  await ignore.getByLabel("Ignored class").fill("IfcPipeSegment");
  await ignore.getByLabel("Against class (* = any)").fill("IfcBeam");
  await ignore.getByRole("button", { name: "Add rule" }).click();
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByText("1 hidden by ignore rules")).toBeVisible({ timeout: 60_000 });
  await expect(results.locator("tbody tr")).toHaveCount(1);
  await expect(results).not.toContainText("IfcPipeSegment");
  await expect(page.getByTestId("clash-compare")).toHaveText(/^Comparison unavailable: run #\d+ used different settings\.$/);

  // Swap the selected pair while keeping the same pair count, tolerance and ignore rules.
  await pairs.getByLabel("MEP × Copy", { exact: true }).check();
  await pairs.getByLabel("Structure × MEP", { exact: true }).uncheck();
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByLabel("Run").locator("option")).toHaveCount(4, { timeout: 60_000 });
  await expect(page.getByTestId("clash-compare")).toHaveText(/^Comparison unavailable: run #\d+ used different settings\.$/);
});

test("T45: submit ordered zone models and optional globs, then show both result kinds", async ({ page }) => {
  await viewerApi(page);
  const projectId = Number(projectUrl.split("/").at(-1));
  const endpoint = `${API}${projectUrl}/clash-runs`;
  const run: ClashRun = {
    id: 22, project_id: projectId, created_at: "2026-01-02T00:00:00Z", status: "done",
    engine: "fixture", mode: "zones", zone_names: ["Lab*", "Plant?", "Office*"],
    tolerance_m: 0.01, clearance_m: null, duration_s: 0.1, reason: null,
    result_count: 2, ignored_count: 0, ignore_rules: [], skipped_count: 0, skipped: [],
    model_pairs: [[2, 1]], revision_ids: [12, 13], a_classes: [], b_classes: [],
  };
  const inside: ClashResult = {
    id: 1, clash_key: `2:${SHARED}|1:${SHARED}`, status: "new", kind: "soft", reason: "inside zone", depth_m: 0, distance_m: null, x: 0, y: 0, z: 0,
    a_revision_id: 12, a_model: "Services", a_ifc_class: "IfcSpace", a_global_id: SHARED, a_storey: null,
    b_revision_id: 13, b_model: "Structure", b_ifc_class: "IfcBeam", b_global_id: SHARED, b_storey: null,
    a_system: null, b_system: null,
    inflated_by_m: 0, insulation: "none",
  };
  const crossing: ClashResult = {
    ...inside, id: 2, clash_key: `2:${SHARED}|1:${FAR}`, kind: "hard", reason: "crosses zone boundary", b_global_id: FAR,
  };
  const allSpacesRun: ClashRun = { ...run, id: 23, zone_names: null, model_pairs: [[2, 2]], revision_ids: [12], result_count: 0 };
  const runs = [run, allSpacesRun];
  let posted = 0;
  await page.route(`**${endpoint}`, (route) => {
    if (route.request().method() === "POST") return route.fulfill({ json: { job_id: runs[posted++].id } });
    return route.fulfill({ json: runs.slice(0, posted).reverse() });
  });
  for (const current of runs) {
    await page.route(`**${API}/jobs/${current.id}`, (route) => route.fulfill({ json: { status: "done", result: { clash_run_id: current.id } } }));
    await page.route(`**${API}/clash-runs/${current.id}/results?*`, (route) => route.fulfill({
      json: { items: current.result_count ? [inside, crossing] : [], total: current.result_count, limit: 100, offset: 0 },
    }));
    await page.route(`**${API}/clash-runs/${current.id}/compare`, (route) => route.fulfill({
      json: { against_run_id: null, new: current.result_count, active: 0, resolved: 0 },
    }));
  }

  await page.goto(projectUrl);
  await page.getByLabel("Scope", { exact: true }).selectOption("1");
  await page.getByLabel("Classes A (empty = all)").fill("IfcBeam");
  await page.getByLabel("Check").selectOption({ label: "Spaces as zones" });
  for (const label of ["Scope", "Tolerance, mm", "Clearance, mm", "Classes A (empty = all)", "Classes B (empty = all)"]) {
    await expect(page.getByLabel(label, { exact: true })).toBeHidden();
  }
  await expect(page.getByTestId("clash-ignore")).toBeHidden();

  const zones = page.getByLabel("Zones from");
  const elements = page.getByRole("group", { name: "Elements from" });
  const globs = page.getByLabel(/^Zone name globs/);
  await zones.selectOption({ label: "Services" });
  await elements.getByLabel("Structure", { exact: true }).check();
  await globs.fill("  Lab*, Plant? Office*  ");

  const submit = async () => {
    const sent = page.waitForRequest((request) => request.method() === "POST" && new URL(request.url()).pathname === endpoint);
    await page.getByRole("button", { name: "Run clash check" }).click();
    return (await sent).postDataJSON();
  };
  expect(await submit()).toEqual({ mode: "zones", model_pairs: [[2, 1]], zone_names: ["Lab*", "Plant?", "Office*"] });
  await expect(page.getByTestId("clash-run")).toContainText("Zones · Lab*, Plant?, Office*");
  const results = page.getByTestId("clash-results");
  await expect(results.getByRole("cell", { name: "Inside zone" })).toBeVisible();
  await expect(results.getByRole("cell", { name: "Crosses boundary" })).toBeVisible();
  await results.getByRole("button", { name: `View clash in 3D: ${SHARED} / ${SHARED}` }).click();
  const viewer = page.getByRole("dialog", { name: "Clash in 3D" });
  await expect(viewer.getByText("Zone · Services", { exact: true })).toBeVisible();
  await expect(viewer.getByText("Inside zone · Structure", { exact: true })).toBeVisible();
  await viewer.getByRole("button", { name: "Close 3D viewer" }).click();

  await elements.getByLabel("Structure", { exact: true }).uncheck();
  await elements.getByLabel("Services", { exact: true }).check();
  await globs.clear();
  expect(await submit()).toEqual({ mode: "zones", model_pairs: [[2, 2]], zone_names: null });
  await expect(page.getByText("No clashes match.", { exact: true })).toBeVisible();
  await expect(page.getByTestId("clash-run").getByText("Zones", { exact: true })).toBeVisible();
});

test("T53: check door and window approaches with the filling model first", async ({ page }) => {
  await viewerApi(page);
  const endpoint = `${API}${projectUrl}/clash-runs`;
  const run: ClashRun = {
    id: 24, project_id: Number(projectUrl.split("/").at(-1)), created_at: "2026-01-02T00:00:00Z", status: "done",
    engine: "fixture", mode: "openings", tolerance_m: 0.01, clearance_m: null, duration_s: 0.1, reason: null,
    result_count: 2, ignored_count: 0, ignore_rules: [], skipped_count: 0, skipped: [],
    model_pairs: [[2, 1]], revision_ids: [12, 13], a_classes: [], b_classes: [],
  };
  const door: ClashResult = {
    id: 1, clash_key: `2:${SHARED}|1:${SHARED}`, status: "new", kind: "hard", reason: "blocks door approach", depth_m: 0,
    distance_m: null, x: 0, y: 0, z: 0, inflated_by_m: 0, insulation: "none",
    a_revision_id: 12, a_model: "Services", a_ifc_class: "IfcDoor", a_global_id: SHARED, a_storey: null,
    b_revision_id: 13, b_model: "Structure", b_ifc_class: "IfcBeam", b_global_id: SHARED, b_storey: null,
    a_system: null, b_system: null,
  };
  const window: ClashResult = {
    ...door, id: 2, clash_key: `2:${FAR}|1:${SHARED}`, reason: "blocks window", a_ifc_class: "IfcWindow", a_global_id: FAR,
  };
  let posted = false;
  await page.route(`**${endpoint}`, (route) => {
    if (route.request().method() !== "POST") return route.fulfill({ json: posted ? [run] : [] });
    posted = true;
    return route.fulfill({ json: { job_id: run.id } });
  });
  await page.route(`**${API}/jobs/${run.id}`, (route) => route.fulfill({ json: { status: "done", result: { clash_run_id: run.id } } }));
  await page.route(`**${API}/clash-runs/${run.id}/results?*`, (route) => route.fulfill({
    json: { items: [door, window], total: 2, limit: 100, offset: 0 },
  }));
  await page.route(`**${API}/clash-runs/${run.id}/compare`, (route) => route.fulfill({
    json: { against_run_id: null, new: 2, active: 0, resolved: 0 },
  }));

  await page.goto(projectUrl);
  await expect(page.getByLabel("Tolerance, mm")).toBeVisible();
  await page.getByLabel("Check").selectOption({ label: "Doors and windows" });
  for (const label of ["Scope", "Tolerance, mm", "Clearance, mm", "Zones from", /^Zone name globs/]) {
    await expect(page.getByLabel(label, { exact: true })).toBeHidden();
  }
  await expect(page.getByTestId("clash-ignore")).toBeHidden();
  await page.getByLabel("Doors and windows from").selectOption({ label: "Services" });
  await page.getByLabel("Elements from").selectOption({ label: "Structure" });

  const sent = page.waitForRequest((request) => request.method() === "POST" && new URL(request.url()).pathname === endpoint);
  await page.getByRole("button", { name: "Run clash check" }).click();
  expect((await sent).postDataJSON()).toEqual({ mode: "openings", model_pairs: [[2, 1]] });
  await expect(page.getByLabel("Run").locator("option:checked")).toContainText("Door and window approach");
  await expect(page.getByTestId("clash-run")).toContainText("Door and window approach");
  const results = page.getByTestId("clash-results");
  await expect(results.getByRole("cell", { name: "blocks door approach", exact: true })).toBeVisible();
  await expect(results.getByRole("cell", { name: "blocks window", exact: true })).toBeVisible();
  await results.getByRole("button", { name: `View clash in 3D: ${SHARED} / ${SHARED}` }).click();
  const viewer = page.getByRole("dialog", { name: "Clash in 3D" });
  await expect(viewer.getByText("A · Services", { exact: true })).toBeVisible();
  await expect(viewer.getByText("B · Structure", { exact: true })).toBeVisible();
});
