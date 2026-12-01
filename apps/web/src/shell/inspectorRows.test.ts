import assert from "node:assert/strict";
import { test } from "node:test";
import { propertyRows, quantityRows, valueText } from "./inspectorRows.ts";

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

test("adds units and methods to the indexed quantity without mislabeling a type QTO", () => {
  const occurrence = {
    class: "IfcElementQuantity", step_id: 12, source: "occurrence" as const,
    attributes: { Name: "Qto_WallBaseQuantities" },
    members: [prop("Height", { LengthValue: 3200 }), prop("Width", { LengthValue: 300 })],
  };
  const type = { ...occurrence, step_id: 13, source: "type" as const };
  const sets = [occurrence, type];
  const quantities = [{ qto: "Qto_WallBaseQuantities", name: "Height", value: 3200, unit: "MILLIMETRE", si_value: 3.2, method: "qto" }];
  const format = (q: { unit: string | null; method: string }, value: string) => `${value} ${q.unit} · ${q.method}`;

  assert.deepEqual(quantityRows(occurrence, sets, quantities, format), [["Height", "3200 MILLIMETRE · qto"], ["Width", "300"]]);
  assert.deepEqual(quantityRows(type, sets, quantities, format), [["Height", "3200"], ["Width", "300"]]);
});
