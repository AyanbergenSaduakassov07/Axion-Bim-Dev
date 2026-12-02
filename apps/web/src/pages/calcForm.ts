import type { CalcStatus, CalculationResult } from "../api/client";

/** GlobalIds pasted as a list: any whitespace, comma or semicolon separates them; duplicates drop. */
export function parseGlobalIds(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).filter(Boolean))];
}

/** `?calc=<id>` from an `@calc:<id>` mention: a positive whole number, otherwise null (no deep link). */
export function parseCalcParam(param: string | null): number | null {
  return param != null && /^[1-9]\d*$/.test(param) ? Number(param) : null;
}

/** A result value stays a number when the engineer typed one, so units and sorting keep working. */
export function resultValue(text: string): CalculationResult["value"] {
  const s = text.trim().replace(",", ".");
  return s !== "" && Number.isFinite(Number(s)) ? Number(s) : text.trim();
}

/** The only forward move the API accepts from each status (draft → checked → approved). */
export const NEXT_STATUS: Record<CalcStatus, CalcStatus | null> = { draft: "checked", checked: "approved", approved: null };
