/** Pure helpers for the P17 edit panel. Types mirror docs/p17/contract.md §3 until the API client is regenerated. */
export type EditState = "proposed" | "approved" | "applied" | "rejected" | "stale" | "failed";
export type FieldValue = string | number | boolean | null;

export type FieldDiff = { step_id: number; global_id: string; path: string; before: FieldValue; after: FieldValue };

export type EditAction = {
  id: number;
  model_id: number;
  state: EditState;
  base_revision_id: number;
  result_revision_id: number | null;
  preview: FieldDiff;
  preview_digest: string;
  proposed_by: string;
  undo_of: number | null;
  error_code: string | null;
  created_at: string;
  approved_at: string | null;
  applied_at: string | null;
};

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
