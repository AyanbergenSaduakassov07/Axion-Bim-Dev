/** Pure helpers for the P17 edit panel. Types come from the generated API schema. */
import type { components } from "../api/schema";

export type EditAction = components["schemas"]["EditActionOut"];
export type EditState = EditAction["state"];
export type FieldDiff = EditAction["preview"];
export type FieldValue = FieldDiff["before"];

export function fieldLabel(path: string): { kind: "property" | "classification"; label: string } {
  const m = /^(property|classification):(.+)$/.exec(path);
  if (!m) throw new Error(`unknown edit path: ${path}`);
  return { kind: m[1] as "property" | "classification", label: m[2] };
}

export const formatValue = (v: FieldValue): string => (v === null ? "—" : String(v));

export const shortDigest = (d: string): string => d.slice(0, 12);

export const canApprove = (a: EditAction, head: number) => a.state === "proposed" && a.base_revision_id === head;
export const canApply = (a: EditAction, head: number) => a.state === "approved" && a.base_revision_id === head;
export const canUndo = (a: EditAction, head: number) => a.state === "applied" && a.result_revision_id === head;
export const canReject = (a: EditAction) => a.state === "proposed" || a.state === "approved";
export const isStaleFor = (a: EditAction, head: number) => canReject(a) && a.base_revision_id !== head;

export type SetPropertyOp = components["schemas"]["SetProperty"];

/** Only string and number values are editable (contract "Open": bool/enum deferred). A numeric current value keeps the new value numeric. */
export const editable = (v: unknown): v is string | number | null => v === null || typeof v === "string" || typeof v === "number";

export function propertyOp(
  el: { step_id: number; global_id: string }, p: { pset: string; name: string; value: string | number | null }, raw: string,
): SetPropertyOp {
  const text = raw.trim();
  if (!text) throw new Error("empty value");
  const value = typeof p.value === "number" ? Number(text) : text;
  if (typeof value === "number" && !Number.isFinite(value)) throw new Error("not a number");
  return { kind: "set_property", step_id: el.step_id, global_id: el.global_id, pset: p.pset, name: p.name, value, expected: p.value };
}
