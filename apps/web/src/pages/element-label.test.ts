import assert from "node:assert/strict";
import { test } from "node:test";
import { elementLabel } from "./element-label.ts";

const t = (text: string, vars?: Record<string, string | number>) =>
  text === "axes {axes}" ? `оси ${vars?.axes}` : text;

test("uses the element name and storey", () => {
  assert.equal(elementLabel(t, { name: "Стена В-2", ifcClass: "IfcWall", storey: "ЭТ-3" }), "Стена В-2, ЭТ-3");
});

test("uses a readable IFC class when the name is blank and omits a missing storey", () => {
  assert.equal(elementLabel(t, { name: " ", ifcClass: "IfcPipeSegment", storey: null }), "Pipe Segment");
});

test("includes localized axes when supplied", () => {
  assert.equal(elementLabel(t, { name: "Стена В-2", storey: "ЭТ-3", axes: "4/Б" }), "Стена В-2, ЭТ-3, оси 4/Б");
});
