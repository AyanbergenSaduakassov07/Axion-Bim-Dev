import assert from "node:assert/strict";
import { test } from "node:test";
import { propertyRows, valueText } from "./inspectorRows.ts";

const prop = (Name: string, extra: Record<string, unknown>) => ({ class: "IfcPropertySingleValue", global_id: "", step_id: 1, attributes: { Name, ...extra } });

test("formats refs, lists, floats and empties", () => {
  assert.equal(valueText({ class: "IfcLocalPlacement", step_id: 42 }), "IfcLocalPlacement #42");
  assert.equal(valueText([1, "a"]), "1, a");
  assert.equal(valueText(0.30000000000000004), "0.3");
  assert.equal(valueText(null), "—");
  assert.equal(valueText(false), "false");
});

test("reads property and quantity values and flattens complex properties", () => {
  const rows = propertyRows([
    prop("FireRating", { NominalValue: "EI60" }),
    prop("Length", { LengthValue: 3.2 }),
    prop("Range", { LowerBoundValue: 1, UpperBoundValue: 5 }),
    prop("Layer", { HasProperties: [prop("Thickness", { NominalValue: 0.2 })] }),
  ]);
  assert.deepEqual(rows, [["FireRating", "EI60"], ["Length", "3.2"], ["Range", "1 … 5"], ["Layer.Thickness", "0.2"]]);
});
