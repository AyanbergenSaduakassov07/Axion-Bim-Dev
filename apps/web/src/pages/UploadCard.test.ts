import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { zipSync } from "three/addons/libs/fflate.module.js";
import { runnerImport } from "vite";
import type { Gate, Job, Model } from "../api/client";

const t = (text: string) => text;

const model: Model = {
  id: 4, project_id: 1, name: "Structure", section: null, created_at: "", concept: false,
};
const job: Job = {
  id: 17, kind: "pipeline", status: "done", progress: 1, error_message: null, error_code: null,
  created_at: "", started_at: null, finished_at: null,
  result: { revision_id: 23, audit_run_id: 42, created: false, comparison_id: 11 },
};

function loadUploadCard() {
  return runnerImport<typeof import("./UploadCard")>(
    fileURLToPath(new URL("UploadCard.tsx", import.meta.url)), { configFile: false },
  );
}

function render(client: QueryClient, child: ReactNode) {
  return renderToStaticMarkup(createElement(QueryClientProvider, {
    client, children: createElement(MemoryRouter, null, child),
  }));
}

test("completed uploads show the job's gate decision and its blocking count", async () => {
  const { module: { JobStatus } } = await runnerImport<typeof import("./Upload")>(
    fileURLToPath(new URL("Upload.tsx", import.meta.url)), { configFile: false },
  );
  const client = new QueryClient();
  client.setQueryData(["job", job.id], job);
  client.setQueryData(["revision", 23], { latest_audit_id: 99 });
  const cases: [Gate["decision"], string, number][] = [
    ["accepted", "No blocking findings", 0],
    ["accepted_with_comments", "Findings, none blocking", 0],
    ["rejected", "Blocking findings", 2],
    ["undecided", "Not enough data to assess", 0],
  ];
  for (const [decision, label, count] of cases) {
    client.setQueryData(["gate", 42], {
      decision, reasons: [
        { code: "open_findings", n: 5 },
        ...(count ? [{ code: "blocking_findings", n: count }] : []),
      ],
    });
    const html = render(client, createElement(JobStatus, { jobId: job.id, modelId: model.id, showAudit: true }));
    assert.match(html, new RegExp(`>${label}</span>`));
    assert.match(html, new RegExp(`Blocking findings: ${count}`));
    assert.match(html, /href="\/revisions\/23\/quality"[^>]*>Open findings<\/a>/);
    assert.match(html, /href="\/revisions\/23\/explorer"[^>]*>Open in 3D<\/a>/);
    assert.match(html, /existing revision reused/);
  }
});

test("running uploads show progress before revealing the result", async () => {
  const { module: { JobStatus } } = await runnerImport<typeof import("./Upload")>(
    fileURLToPath(new URL("Upload.tsx", import.meta.url)), { configFile: false },
  );
  const client = new QueryClient();
  client.setQueryData(["job", job.id], { ...job, status: "running", progress: 0.4 });

  const html = render(client, createElement(JobStatus, { jobId: job.id, modelId: model.id, showAudit: true }));

  assert.match(html, /Extracting, auditing and comparing…/);
  assert.match(html, /<progress[^>]*value="0.4"/);
  assert.doesNotMatch(html, /Blocking findings|Open findings|Open in 3D/);
});

test("the inline first upload shows export guidance, supported files and canonical delivery stages", async () => {
  const { module: { UploadCard } } = await loadUploadCard();
  const client = new QueryClient();
  client.setQueryData(["revisions", model.id], []);
  const inline = createElement(UploadCard, { model, firstRevisionOnly: true });

  const html = render(client, inline);

  assert.match(html, /IFC4 Reference View in Revit or the IFC4 Reference View translator in Archicad/);
  assert.match(html, /accept="\.ifc,\.ifczip"/);
  assert.deepEqual(Array.from(html.matchAll(/<option value="([^"]+)"[^>]*>([^<]+)<\/option>/g), ([, value, label]) => [value, label]).slice(0, 5), [
    ["concept", "Concept"], ["design", "Design"], ["working", "Working documentation"],
    ["as_built", "As-built"], ["unknown", "Unknown (strict)"],
  ]);
  client.setQueryData(["revisions", model.id], [{ id: 23 }]);
  assert.doesNotMatch(render(client, inline), /Upload and audit/);
});

test("IFCZIP prepares the contained STEP file for the existing IFC upload endpoint", async () => {
  const { module: { prepareIfcFile } } = await loadUploadCard();
  const step = "ISO-10303-21;\nEND-ISO-10303-21;";
  const bytes = new TextEncoder().encode(step);
  const ifc = new File([bytes], "structure.IFC");
  const zip = new File([zipSync({ "export/structure.IFC": bytes, "readme.txt": bytes }).slice().buffer], "structure.ifczip");

  assert.equal(await prepareIfcFile(ifc, t), ifc);
  const extracted = await prepareIfcFile(zip, t);
  assert.equal(extracted.name, "structure.IFC");
  assert.equal(await extracted.text(), step);
});

test("IFCZIP rejects corrupt archives and archives without exactly one IFC", async () => {
  const { module: { prepareIfcFile } } = await loadUploadCard();
  const bytes = new TextEncoder().encode("ISO-10303-21;");
  const zip = (entries: Record<string, Uint8Array>) => new File([zipSync(entries).slice().buffer], "structure.ifczip");

  await assert.rejects(prepareIfcFile(new File([bytes], "structure.ifczip"), t), /Could not read/);
  await assert.rejects(prepareIfcFile(zip({ "readme.txt": bytes }), t), /exactly one/);
  await assert.rejects(prepareIfcFile(zip({ "one.ifc": bytes, "two.ifc": bytes }), t), /exactly one/);
});

test("an oversized IFCZIP is refused before the browser reads it", async () => {
  const { module: { prepareIfcFile } } = await loadUploadCard();
  const file = new File([], "oversized.ifczip");
  Object.defineProperty(file, "size", { value: 501 * 1024 * 1024 });

  await assert.rejects(prepareIfcFile(file, t), /exceeds 500 MiB/);
  await assert.rejects(prepareIfcFile(new File([], "model.rvt"), t), /Choose an .ifc or .ifczip/);
});
