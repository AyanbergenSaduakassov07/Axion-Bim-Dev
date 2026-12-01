import { expect, test, type APIResponse } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const API = "/api/v1";
const CASES = path.resolve(import.meta.dirname, "../.e2e/evidence-cases.json");

async function json<T>(response: Promise<APIResponse>): Promise<T> {
  const res = await response;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

test("uploading a BCF on Quality displays the imported topic on its finding", async ({ page, request }) => {
  // The seeded rev1 audit has a missing-material finding on column C2.
  const { legacy: revisionId } = JSON.parse(readFileSync(CASES, "utf8")) as { legacy: number };
  const { latest_audit_id: auditId } = await json<{ latest_audit_id: number }>(
    request.get(`${API}/revisions/${revisionId}`),
  );
  const findings = await json<{ element_name: string; identity_key: string }[]>(
    request.get(`${API}/audits/${auditId}/findings?rule=MAT-001&status=fail`),
  );
  const finding = findings.find((item) => item.element_name === "C2");
  if (!finding) throw new Error("Expected the seeded MAT-001 finding on C2");
  const archive = await request.post(`${API}/audits/${auditId}/reports?format=bcf`);
  expect(archive.ok(), `${archive.url()} → ${archive.status()}`).toBeTruthy();

  await page.goto(`/revisions/${revisionId}/quality?finding=${encodeURIComponent(finding.identity_key)}`);
  const issue = page.getByRole("region", { name: "Finding detail" });
  const note = issue.getByRole("textbox", { name: "Note", exact: true });
  await expect(note).toHaveValue("");

  await page.getByLabel("Import BCF", { exact: true }).setInputFiles({
    name: "audit.bcf",
    mimeType: "application/zip",
    buffer: await archive.body(),
  });

  await expect(page.getByRole("status").filter({ hasText: "BCF imported:" })).toContainText(
    /0 new, [1-9]\d* updated/,
  );
  await issue.getByText("History", { exact: true }).click();
  await expect(issue.getByRole("listitem").filter({ hasText: "MAT-001 · C2:" })).toBeVisible();
});
