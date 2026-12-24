import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

// One audit, one delivery decision: the revision list, MHI card, gate, HTML report and certificate must agree (W62 exit gate 2).
const ROOT = path.resolve(import.meta.dirname, "../../..");
const E2E = path.join(ROOT, "apps/web/.e2e");
const CASES = path.join(E2E, "evidence-cases.json"); // written by scripts/e2e_seed_evidence.py
const API = "/api/v1";

type Decision = "accepted" | "accepted_with_comments" | "rejected" | "undecided";
const LABEL: Record<Decision, string> = {
  accepted: "No blocking findings",
  accepted_with_comments: "Findings, none blocking",
  rejected: "Blocking findings",
  undecided: "Not enough data to assess",
};
// Exact HTML report banner wording: tok(decision)|capitalize in report.html.j2, same wording as the UI.
const BANNER: Record<Decision, string> = {
  accepted: "No blocking findings",
  accepted_with_comments: "Findings, none blocking",
  rejected: "Blocking findings",
  undecided: "Not enough data to assess",
};

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/** Fresh project + model + one revision of `file` under a permissive-but-explicit gate policy. */
async function deliver(request: APIRequestContext, name: string, file: string, policy: object, withIds = false) {
  const ids = withIds
    ? await json<{ ids_hash: string }>(request.post(`${API}/ids`, { multipart: { file: { name: "structural-basic.ids", mimeType: "application/xml", buffer: readFileSync(path.join(ROOT, "examples/ids/structural-basic.ids")) } } }))
    : null;
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name } }));
  await json(request.put(`${API}/projects/${project.id}/gate-policy`, { data: policy }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  const upload = { name: `${file}.ifc`, mimeType: "application/octet-stream", buffer: readFileSync(path.join(E2E, `${file}.ifc`)) };
  const { job_id } = await json<{ job_id: number }>(request.post(`${API}/models/${model.id}/revisions`, { multipart: { file: upload, stage: "unknown", ...(ids && { ids_hash: ids.ids_hash }) } }));
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 }).toBe("done");
  const [rev] = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));
  return { projectId: project.id, modelId: model.id, revisionId: rev.id };
}

/** Read the decision off every surface for one revision and assert they all equal `expected`. */
async function expectOneVerdict(page: Page, request: APIRequestContext, ids: { projectId: number; modelId: number; revisionId: number }, expected: Decision) {
  const label = LABEL[expected];
  const [list, audits] = await Promise.all([
    json<{ id: number; decision: Decision; score: number | null }[]>(request.get(`${API}/models/${ids.modelId}/revisions`)),
    json<{ id: number }[]>(request.get(`${API}/revisions/${ids.revisionId}/audits`)),
  ]);
  const auditId = audits[0].id;
  // revision list (API)
  expect(list.find((r) => r.id === ids.revisionId)?.decision).toBe(expected);
  // revision list (UI timeline)
  await page.goto(`/projects/${ids.projectId}?model=${ids.modelId}`);
  await expect(page.getByTestId("timeline-decision")).toHaveText(label);
  // MHI card and gate block live on the quality page; the card's score must be the list's score
  await page.goto(`/revisions/${ids.revisionId}/quality`);
  const gateUi = page.getByTestId("gate-decision");
  await expect(gateUi).toHaveText(label);
  const score = list.find((r) => r.id === ids.revisionId)?.score;
  await expect(page.getByTestId("mhi-score")).toHaveText(score == null ? "—" : score.toFixed(1));
  // gate (API)
  expect((await json<{ decision: Decision }>(request.get(`${API}/audits/${auditId}/gate`))).decision).toBe(expected);
  // MHI card must never imply an acceptance the gate withholds: "Critical findings" only when it is not accepted
  if (expected === "accepted") await expect(page.getByText(/Critical findings:/)).toHaveCount(0);
  // HTML report
  const html = await (await request.post(`${API}/audits/${auditId}/reports?format=html`)).text();
  const banner = /<h2>Automated information check result[^<]*<\/h2>\s*<div class="banner"><b>([^<]*)<\/b>/.exec(html)?.[1];
  expect(banner).toBe(BANNER[expected]);
  // certificate: frozen payload and the UI line after issuing
  if (expected === "undecided") {
    // an undecided gate is not a delivery decision: nothing to certify (409)
    expect((await request.post(`${API}/audits/${auditId}/certificates`, { data: { issued_by: "verdict-e2e" } })).status()).toBe(409);
    return;
  }
  const cert = await json<{ payload: { decision: Decision } }>(request.post(`${API}/audits/${auditId}/certificates`, { data: { issued_by: "verdict-e2e" } }));
  expect(cert.payload.decision).toBe(expected);
  await page.reload();
  await expect(page.getByTestId("certificate")).toContainText(`verdict-e2e: ${label}`);
}

test("failing delivery: rejected on every surface", async ({ page, request }) => {
  test.setTimeout(120_000);
  const ids = await deliver(request, "Verdict fail", "rev3", { min_score: 0, block_severity: "low", require_ids: true }, true);
  await expectOneVerdict(page, request, ids, "rejected");
});

test("missing input: undecided on every surface, never accepted", async ({ page, request }) => {
  const cases = JSON.parse(readFileSync(CASES, "utf8")) as { incomplete: number };
  const rev = await json<{ model_id: number }>(request.get(`${API}/revisions/${cases.incomplete}`));
  const model = await json<{ project_id: number }>(request.get(`${API}/models/${rev.model_id}`));
  await expectOneVerdict(page, request, { projectId: model.project_id, modelId: rev.model_id, revisionId: cases.incomplete }, "undecided");
});

test("clean delivery: accepted on every surface", async ({ page, request }) => {
  test.setTimeout(120_000);
  const ids = await deliver(request, "Verdict pass", "models/clean", { min_score: 0, block_severity: "critical", require_ids: false });
  await expectOneVerdict(page, request, ids, "accepted");
});

test("accepted with comments: same decision on every surface", async ({ page, request }) => {
  test.setTimeout(120_000);
  // rev1 keeps open findings below the block threshold and has no IDS attached (not required by policy)
  const ids = await deliver(request, "Verdict comments", "rev1", { min_score: 0, block_severity: "critical", require_ids: false });
  await expectOneVerdict(page, request, ids, "accepted_with_comments");
});
