import { ApiError, type Predicate, type QueryRefusal, type VocabField } from "../api/client.ts";
import type { Lang } from "../i18n";

export function packLabel(entry: Pick<VocabField, "id" | "labels">, lang: Lang): string {
  return entry.labels[lang]?.[0] ?? entry.labels.en?.[0] ?? entry.id;
}

export function buildPredicate(field: Pick<VocabField, "id" | "value_type">, op: Predicate["op"], raw: string): Predicate {
  if (op === "missing" || op === "present") return { field: field.id, op };
  const value = field.value_type === "number" ? Number(raw) : field.value_type === "boolean" ? raw === "true" : raw;
  return { field: field.id, op, value };
}

export function queryRefusal(error: unknown): QueryRefusal["unverified"] | null {
  if (!(error instanceof ApiError) || error.status !== 409 || error.code !== "query_refused") return null;
  const details = error.details;
  if (!details || typeof details !== "object" || !("unverified" in details)) return null;
  const ids = details.unverified;
  return Array.isArray(ids) && ids.length > 0 && ids.every((id) => typeof id === "string") ? ids : null;
}
