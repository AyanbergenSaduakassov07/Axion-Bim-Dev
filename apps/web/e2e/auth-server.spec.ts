import { expect, test, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { AUTH_DB_URL } from "../playwright.config";

// Runs against the real auth-on server (playwright project "auth-on", seed: scripts/e2e_auth_seed.py).
type Seed = { project_id: number; midsession_id: number } & Record<"owner" | "viewer" | "outsider" | "revoked" | "midsession", string>;
const ROOT = path.resolve(import.meta.dirname, "../../..");
const seed = (): Seed => JSON.parse(readFileSync(path.join(ROOT, ".e2e-auth/data/tokens.json"), "utf8")) as Seed;

async function signIn(page: Page, token: string) {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByRole("button", { name: "Use an API token" }).click();
  await page.getByLabel("Access token").fill(token);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("P18b: no token or a revoked token stays on sign-in", async ({ page }) => {
  await signIn(page, seed().revoked);
  await expect(page.getByText("The token was not accepted.")).toBeVisible();
});

test("P18b: the owner sees the project and can start a clash run", async ({ page }) => {
  const { owner, project_id } = seed();
  await signIn(page, owner);
  await expect(page.getByRole("link", { name: "Auth Tower" })).toBeVisible();
  await page.goto(`/projects/${project_id}`);
  await page.getByRole("button", { name: "Run clash check" }).click();
  // no models yet: the run is accepted and recorded as not evaluated
  await expect(page.getByTestId("clash-run")).toContainText("at least two models", { timeout: 30_000 });
});

test("P18b: a viewer reads the project but may not start a clash run", async ({ page }) => {
  const { viewer, project_id } = seed();
  await signIn(page, viewer);
  await page.goto(`/projects/${project_id}`);
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByRole("alert")).toHaveText("Your role in this project does not allow this.");  await expect(page.getByRole("form", { name: "New concept model" })).toHaveCount(0); // editor-only (P19/R7)
});

test("P18b: revoking the token of a signed-in session returns it to sign-in", async ({ page }) => {
  const { midsession, midsession_id } = seed();
  await signIn(page, midsession);
  await expect(page.getByRole("link", { name: "Auth Tower" })).toBeVisible();
  execFileSync("uv", ["run", "axiom", "user", "revoke", String(midsession_id)], {
    cwd: ROOT,
    env: { ...process.env, AXIOM_DATA_DIR: ".e2e-auth/data", AXIOM_DB_URL: AUTH_DB_URL },
  });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("P18b: an outsider gets not-found for the project", async ({ page }) => {
  const { outsider, project_id } = seed();
  await signIn(page, outsider);
  await expect(page.getByRole("link", { name: "Auth Tower" })).toHaveCount(0);
  const res = await page.request.get(`/api/v1/projects/${project_id}/models`, { headers: { authorization: `Bearer ${outsider}` } });
  expect(res.status()).toBe(404);
  await page.goto(`/projects/${project_id}`);
  await expect(page.getByText(/not found/i).first()).toBeVisible();
});

test("P19/R6: a viewer sees the beam check but may not run it", async ({ page }) => {
  test.setTimeout(120_000);
  const { owner, viewer, project_id } = seed();
  const auth = { authorization: `Bearer ${owner}` };
  const model = await (await page.request.post(`/api/v1/projects/${project_id}/models`, { headers: auth, data: { name: "Beams" } })).json();
  const buffer = readFileSync(path.join(ROOT, "apps/web/.e2e/rev1.ifc"));
  const up = await page.request.post(`/api/v1/models/${model.id}/revisions`, { headers: auth, multipart: { stage: "unknown", file: { name: "rev1.ifc", mimeType: "application/octet-stream", buffer } } });
  const { job_id } = await up.json();
  await expect.poll(async () => (await (await page.request.get(`/api/v1/jobs/${job_id}`, { headers: auth })).json()).status, { timeout: 60_000 }).toBe("done");
  const [rev] = await (await page.request.get(`/api/v1/models/${model.id}/revisions`, { headers: auth })).json();
  const { items } = await (await page.request.get(`/api/v1/revisions/${rev.id}/elements?limit=500`, { headers: auth })).json();
  const b1 = items.find((e: { name: string }) => e.name === "B1").global_id;

  await signIn(page, viewer);
  await expect(page.getByRole("link", { name: "Auth Tower" })).toBeVisible();
  await page.goto(`/revisions/${rev.id}/explorer?focus=${encodeURIComponent(b1)}`);
  await page.getByRole("button", { name: "Run beam check" }).click();
  await expect(page.getByRole("alert")).toHaveText("Your role in this project does not allow this.");
});
