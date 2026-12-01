import type { EntityData } from "../api/client";

type Attrs = Record<string, unknown>;
const isRef = (v: unknown): v is { class: string; step_id: number; global_id?: string } =>
  typeof v === "object" && v !== null && "class" in v && "step_id" in v;

/** One IFC attribute value as text: entity refs read `IfcClass #step`, lists join, empty is a dash. */
export function valueText(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (Array.isArray(v)) return v.length ? v.map(valueText).join(", ") : "—";
  if (isRef(v)) return `${v.class} #${v.step_id}`;
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(Number(v.toPrecision(10)));
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

// the attribute that carries a property's or quantity's value, in IFC's own names
const VALUE_KEYS = ["NominalValue", "LengthValue", "AreaValue", "VolumeValue", "CountValue", "WeightValue", "TimeValue", "EnumerationValues", "ListValues"];

function memberValue(a: Attrs): string {
  const key = VALUE_KEYS.find((k) => a[k] !== undefined && a[k] !== null);
  if (key) return valueText(a[key]);
  if ("LowerBoundValue" in a || "UpperBoundValue" in a) return `${valueText(a.LowerBoundValue)} … ${valueText(a.UpperBoundValue)}`;
  return "—";
}

/** Name/value rows for a pset or qto; complex properties flatten to `Parent.Child`. */
export function propertyRows(members: EntityData[], prefix = ""): [string, string][] {
  return members.flatMap((m) => {
    const name = prefix + String(m.attributes.Name ?? m.class);
    const children = m.attributes.HasProperties ?? m.attributes.HasQuantities;
    return Array.isArray(children) ? propertyRows(children as EntityData[], `${name}.`) : [[name, memberValue(m.attributes)] as [string, string]];
  });
}
