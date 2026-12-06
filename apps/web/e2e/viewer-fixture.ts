import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import type { ClashResult, ClashRun, Coordination, RevisionSummary, SpatialTree } from "../src/api/client";

const PROJECT = 294;
export const SHARED = "0000000000000000000001";
export const FAR = "0000000000000000000002";
const MISSING = "0000000000000000000003";

type Item = { guid: string; x?: number; name: string };

// Metre units. Put each solid in its own IfcLocalPlacement so recentering models
// independently would move the two revisions' shared GlobalId to the same place.
function boxes(items: Item[]): string {
  const products = items.map(({ guid, x, name }, index) => {
    const n = 20 + 10 * index;
    if (x == null) return `#${n}=IFCBUILDINGELEMENTPROXY('${guid}',$,'${name}',$,$,$,$,$,.NOTDEFINED.);`;
    return `#${n}=IFCCARTESIANPOINT((${x}.,0.,0.));
#${n + 1}=IFCAXIS2PLACEMENT3D(#${n},$,$);
#${n + 2}=IFCLOCALPLACEMENT($,#${n + 1});
#${n + 3}=IFCEXTRUDEDAREASOLID(#9,#2,#10,2.);
#${n + 4}=IFCSHAPEREPRESENTATION(#3,'Body','SweptSolid',(#${n + 3}));
#${n + 5}=IFCPRODUCTDEFINITIONSHAPE($,$,(#${n + 4}));
#${n + 6}=IFCBUILDINGELEMENTPROXY('${guid}',$,'${name}',$,$,#${n + 2},#${n + 5},$,.NOTDEFINED.);`;
  });
  return `ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');
FILE_NAME('viewer.ifc','2026-01-01T00:00:00',('Axiom'),('Axiom'),'Axiom','Axiom','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
#2=IFCAXIS2PLACEMENT3D(#1,$,$);
#3=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-5,#2,$);
#4=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);
#5=IFCUNITASSIGNMENT((#4));
#6=IFCPROJECT('0000000000000000000000',$,'Viewer fixture',$,$,$,$,(#3),#5);
#7=IFCCARTESIANPOINT((0.,0.));
#8=IFCAXIS2PLACEMENT2D(#7,$);
#9=IFCRECTANGLEPROFILEDEF(.AREA.,$,#8,2.,2.);
#10=IFCDIRECTION((0.,0.,1.));
${products.join("\n")}
ENDSEC;
END-ISO-10303-21;
`;
}

const synthetic = [
  { id: 11, modelId: 1, name: "Structure", body: boxes([
    { guid: SHARED, x: 0, name: "Near box" },
    { guid: FAR, x: 60, name: "Far box" },
  ]) },
  { id: 12, modelId: 2, name: "Services", body: boxes([
    { guid: SHARED, x: 12, name: "Clash box" },
    { guid: MISSING, name: "No shape" },
  ]) },
  { id: 13, modelId: 1, name: "Structure", seq: 2, body: boxes([{ guid: SHARED, x: 400, name: "New delivery" }]) },
];

type Delivery = { id: number; modelId: number; name: string; seq?: number } & ({ path: string } | { body: string });

export const projectUrl = `/projects/${PROJECT}`;
export const explorerUrl = (revision: number) => `/revisions/${revision}/explorer`;

function result(id: number, bGlobalId: string): ClashResult {
  return {
    id, clash_key: `1:${SHARED}|2:${bGlobalId}`, status: "new", kind: "hard", reason: null, depth_m: 0.1, distance_m: null, x: 0, y: 0, z: 0,
    a_revision_id: 11, a_model: "Structure", a_ifc_class: "IfcBuildingElementProxy", a_global_id: SHARED, a_storey: null, inflated_by_m: 0, insulation: "none", issue_key: null, issue_state: null, issue_assignee: null, issue_due_date: null,
    b_revision_id: 12, b_model: "Services", b_ifc_class: "IfcBuildingElementProxy", b_global_id: bGlobalId, b_storey: null,
    a_system: null, b_system: null,
  };
}

export async function viewerApi(page: Page, {
  deliveries = synthetic as Delivery[], latest = [13, 12], geo = "warning", clashes = false,
}: {
  deliveries?: Delivery[];
  latest?: number[];
  geo?: Coordination["checks"][number]["status"];
  clashes?: boolean;
} = {}) {
  const endpoint = `/api/v1/projects/${PROJECT}`;
  const opened: number[] = [];
  const coord: Coordination = {
    project_id: PROJECT, decision: "undecided",
    models: deliveries.filter((d) => latest.includes(d.id)).map((d) => ({
      model_id: d.modelId, name: d.name, revision_id: d.id, seq: d.seq ?? 1, decision: null,
    })),
    checks: [{
      check: "georeferencing", status: geo, actual: {},
      offsets: { Services: { dE_m: 200, dN_m: -12, rotation_deg: 20 } },
    }],
  };
  coord.models.push({ model_id: 99, name: "Awaiting delivery", revision_id: null, seq: null, decision: null });
  const run: ClashRun = {
    id: 21, project_id: PROJECT, created_at: "2026-01-01T00:00:00Z", status: "done",
    engine: "fixture", mode: "hard", tolerance_m: 0.01, clearance_m: null, duration_s: 0.1, reason: null,
    result_count: 2, ignored_count: 0, ignore_rules: [], skipped_count: 0, skipped: [],
    model_pairs: [[1, 2]], revision_ids: [11, 12], a_classes: [], b_classes: [],
  };
  const tree: SpatialTree = {
    nodes: [{ global_id: "level", ifc_class: "IfcBuildingStorey", name: "Ground", parent_global_id: null, elevation_m: 0 }],
    elements: [
      { global_id: SHARED, step_id: 26, name: "Near box", ifc_class: "IfcBuildingElementProxy", container_global_id: "level", has_geometry: true },
      { global_id: FAR, step_id: 36, name: "Far box", ifc_class: "IfcBuildingElementProxy", container_global_id: "level", has_geometry: true },
    ],
  };
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.route(`**${endpoint}/coordination`, (route) => route.fulfill({ json: coord }));
  await page.route(`**${endpoint}/clash-runs`, (route) => route.fulfill({ json: clashes ? [run] : [] }));
  await page.route("**/api/v1/clash-runs/21/results?*", (route) => route.fulfill({
    json: { items: [result(1, SHARED), result(2, MISSING)], total: 2, limit: 100, offset: 0 },
  }));
  await page.route("**/api/v1/clash-runs/21/compare", (route) => route.fulfill({
    json: { against_run_id: null, new: 2, active: 0, resolved: 0 },
  }));
  await page.route("**/api/v1/revisions/11/tree", (route) => route.fulfill({ json: tree }));
  await page.route(`**/api/v1/revisions/11/elements/${SHARED}`, (route) => route.fulfill({
    json: { name: "Near box", ifc_class: "IfcBuildingElementProxy", global_id: SHARED, quantities: [], properties: [], materials: [] },
  }));
  for (const d of deliveries) {
    const url = `**/api/v1/revisions/${d.id}`;
    const summary: RevisionSummary = {
      id: d.id, seq: d.seq ?? 1, model_id: d.modelId, model_name: d.name, project_id: PROJECT, project_name: "Viewer QA",
      file_sha256: createHash("sha256").update("path" in d ? d.path : d.body).digest("hex"),
      file_size: 0, status: "done", schema_name: "IFC4", metadata: {}, class_counts: {}, latest_audit_id: null,
    };
    await page.route(url, (route) => route.fulfill({ json: summary }));
    await page.route(`${url}/file`, (route) => {
      opened.push(d.id);
      return route.fulfill({ contentType: "application/octet-stream", ...("path" in d ? { path: d.path } : { body: d.body }) });
    });
  }
  return { opened, coord };
}

export function corpusFile(root: string, name: string): string {
  const flat = path.join(root, name);
  return existsSync(flat) ? flat : path.join(root, "real", name);
}
