import type { components } from "../../api/schema";

type ClashPairSetting = components["schemas"]["ClashPairSetting"];
export type Pair = [number, number];
export type PairMode = "hard" | "clearance";
export type PairOverride = { toleranceMm?: string; clearanceMm?: string; responsible?: string; insulation?: boolean };
export type PairOverrides = Partial<Record<string, PairOverride>>;

export const DEFAULT_TOLERANCE_MM = 10;
export const MAX_TOLERANCE_MM = 500;
export const MIN_CLEARANCE_MM = 0.1;
export const MAX_CLEARANCE_MM = 2000;

export const pairKey = ([a, b]: Pair): string => `${Math.min(a, b)}-${Math.max(a, b)}`;

export function buildPairSettings(
  pairs: readonly Pair[],
  overrides: PairOverrides,
  mode: PairMode,
  toleranceM: number,
): ClashPairSetting[] | undefined {
  const settings = new Map<string, ClashPairSetting>();
  for (const pair of pairs) {
    const key = pairKey(pair);
    const override = overrides[key];
    if (!override || settings.has(key)) continue;

    const thresholdMm = mode === "hard" ? override.toleranceMm : override.clearanceMm;
    const thresholdM = thresholdMm ? Number(thresholdMm) / 1000 : undefined;
    const responsible = override.responsible?.trim();
    const insulationOff = mode === "hard" && override.insulation === false;
    if (thresholdM == null && !responsible && !insulationOff) continue;

    settings.set(key, {
      a_model_id: Math.min(...pair),
      b_model_id: Math.max(...pair),
      tolerance_m: mode === "hard" ? thresholdM ?? toleranceM : toleranceM,
      ...(mode === "clearance" && thresholdM != null && { clearance_m: thresholdM }),
      ...(responsible && { responsible }),
      ...(insulationOff && { insulation: false }),
    });
  }
  return settings.size ? [...settings.values()] : undefined;
}
