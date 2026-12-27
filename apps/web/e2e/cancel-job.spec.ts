import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  const revisions = [1, 2, 3].map(id => ({ id, seq: id, model_id: 1, created_at: "2026-01-01" }));
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.route("**/api/v1/**", route => {
    const path = new URL(route.request().url()).pathname.slice("/api/v1".length);
    const data: Record<string, unknown> = {
      "/models/1/revisions": revisions,
      "/models/1": { id: 1, project_id: 1 },
      "/revisions/3": revisions[2],
      "/comparisons": { job_id: 42 },
      "/jobs/42": { id: 42, status: "queued" },
    };
    return route.fulfill({ json: data[path] ?? [] });
  });
  await page.goto("/models/1/revisions?base=2&head=3");
  await page.getByRole("button", { name: "Compare r2" }).click();
  await expect(page.getByRole("button", { name: "Cancel job" })).toBeVisible();
});

test("switching base detaches the queued comparison", async ({ page }) => {
  await page.getByLabel("Base (older)").selectOption("1");
  await expect(page.getByRole("button", { name: "Compare r1" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Cancel job" })).toHaveCount(0);
});

test("cancel replaces the queued job even when polls still return queued", async ({ page }) => {
  await page.route("**/jobs/42/cancel", route => {
    expect(route.request().method()).toBe("POST");
    return route.fulfill({ json: { id: 42, status: "cancelled" } });
  });
  await page.getByRole("button", { name: "Cancel job" }).click();
  await expect(page.getByText("The job was cancelled.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Cancel job" })).toHaveCount(0);
});

test("409 refreshes the running job and clears the error on completion", async ({ page }) => {
  let status = "queued";
  await page.route("**/jobs/42", route => route.fulfill({ json: { id: 42, status } }));
  await page.route("**/jobs/42/cancel", route => {
    status = "running";
    return route.fulfill({ status: 409, json: { detail: "Worker started" } });
  });
  await page.getByRole("button", { name: "Cancel job" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("button", { name: "Cancel job" })).toHaveCount(0);
  status = "done";
  await expect(page.getByRole("button", { name: "Compare r2" })).toBeEnabled();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a lost cancel response leaves only the confirmed cancellation", async ({ page }) => {
  await page.route("**/jobs/42/cancel", async route => {
    await page.route("**/jobs/42", poll => poll.fulfill({ json: { id: 42, status: "cancelled" } }));
    await route.abort();
  });
  await page.getByRole("button", { name: "Cancel job" }).click();
  await expect(page.getByText("The job was cancelled.")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
