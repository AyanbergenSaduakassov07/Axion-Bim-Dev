import assert from "node:assert/strict";
import { test } from "node:test";
import { carryContext, commandPath, parseCommand, routeContext, sectionCut, suggest } from "./commands.ts";

const id = (text: string) => parseCommand(text)?.command.id ?? null;

test("reads AutoCAD aliases regardless of case and spacing", () => {
  assert.equal(id("FIT"), "fit");
  assert.equal(id("z e"), "fit");
  assert.equal(id("  Z   E "), "fit");
  assert.equal(id("ze"), "fit");
  assert.equal(id("di"), "measure");
  assert.equal(id("DIST"), "measure");
  assert.equal(id("qto"), "qto");
  assert.equal(id("rev"), "rev");
});

test("longest alias wins and the rest is the argument", () => {
  assert.equal(id("UNISO"), "unisolate");
  assert.equal(id("ISO"), "isolate");
  assert.deepEqual(
    { id: id("hide IfcSlab"), arg: parseCommand("hide IfcSlab")?.arg },
    { id: "hide", arg: "IfcSlab" },
  );
  assert.equal(parseCommand("section 40")?.arg, "40");
});

test("unknown text and partial words are not commands", () => {
  assert.equal(id("FITX"), null);
  assert.equal(id(""), null);
  assert.equal(id("explode"), null);
});

test("route context and navigation targets", () => {
  assert.deepEqual(routeContext("/revisions/7/explorer"), { revisionId: 7, projectId: undefined, modelId: undefined });
  assert.equal(routeContext("/projects/3/members").projectId, 3);
  assert.equal(routeContext("/models/5/upload").modelId, 5);
  assert.equal(commandPath("qto", { revisionId: 7 }), "/revisions/7/quantities");
  assert.equal(commandPath("clash", {}), null);
  assert.equal(commandPath("rev", { modelId: 5 }), "/models/5/revisions");
});

test("section argument and suggestions", () => {
  assert.equal(sectionCut(""), 50);
  assert.equal(sectionCut("off"), "off");
  assert.equal(sectionCut("30%"), 30);
  assert.equal(sectionCut("150"), null);
  assert.deepEqual(suggest("q").map((c) => c.id), ["quality", "query", "qto"]);
});

test("the open revision carries over pages of the same model or project", () => {
  const open = { revisionId: 7, modelId: 5, projectId: 3 };
  assert.deepEqual(carryContext(open, {}), open);
  assert.deepEqual(carryContext(open, { modelId: 5 }), open);
  assert.deepEqual(carryContext(open, { projectId: 3 }), open);
  assert.deepEqual(carryContext(open, { modelId: 6 }), { modelId: 6 });
  assert.deepEqual(carryContext(open, { projectId: 4 }), { projectId: 4 });
  assert.deepEqual(carryContext(open, { revisionId: 8, modelId: 9, projectId: 3 }), { revisionId: 8, modelId: 9, projectId: 3 });
});
