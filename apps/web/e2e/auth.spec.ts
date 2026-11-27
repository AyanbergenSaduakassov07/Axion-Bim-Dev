import { expect, test } from "@playwright/test";

// The e2e server runs with auth off; these routes stand in for an auth-on server (backend auth: tests/test_api_auth.py).
const TOKEN = "axm_e2e-token";
const error = (code: string, message: string) => JSON.stringify({ error: { code, message } });

test("P18: a 401 shows sign-in; the token is kept per tab and sent as a bearer header", async ({ page }) => {
  const seen: (string | null)[] = [];
  await page.route("**/api/v1/projects", (route) => {
    const header = route.request().headers()["authorization"] ?? null;
    seen.push(header);
    if (header === `Bearer ${TOKEN}`) return route.continue();
    return route.fulfill({ status: 401, contentType: "application/json", body: error("unauthenticated", "valid bearer token required") });
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByRole("button", { name: "Use an API token" }).click();
  await page.getByLabel("Access token").fill("axm_wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("The token was not accepted.")).toBeVisible();

  await page.getByLabel("Access token").fill(TOKEN);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByLabel("Project name")).toBeVisible();
  expect(seen).toContain(`Bearer ${TOKEN}`);
  expect(await page.evaluate(() => sessionStorage.getItem("axiom.token"))).toBe(TOKEN);

  await page.reload(); // same tab keeps the token
  await expect(page.getByLabel("Project name")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  expect(await page.evaluate(() => sessionStorage.getItem("axiom.token"))).toBeNull();
});

test("P18: a 403 says the role does not allow the action", async ({ page, request }) => {
  const project = (await (await request.post("/api/v1/projects", { data: { name: "Viewer Tower" } })).json()) as { id: number };
  await page.route("**/api/v1/projects/*/clash-runs", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 403, contentType: "application/json", body: error("forbidden", "project role does not allow this action") })
      : route.continue(),
  );
  await page.goto(`/projects/${project.id}`);
  await page.getByRole("button", { name: "Run clash check" }).click();
  await expect(page.getByRole("alert")).toHaveText("Your role in this project does not allow this.");
});
