import type { components } from "../../api/schema";
import { DEFAULT_TOLERANCE_MM, type Pair } from "./pairSettings.ts";

export type ZoneElementGlobs = Partial<Record<number, string>>;

type PairSetting = components["schemas"]["ClashPairSetting"];
type ZoneRun = Pick<components["schemas"]["ClashRunOut"], "model_pairs" | "pair_settings" | "zone_names">;

export const splitPatterns = (value: string): string[] => value.split(/[\s,]+/).filter(Boolean);

export function buildZoneRun(
  source: number | undefined,
  elementIds: readonly number[],
  elementGlobs: ZoneElementGlobs,
  runGlobs: string,
): (ZoneRun & { mode: "zones" }) | undefined {
  if (source == null) return undefined;
  const model_pairs: Pair[] = [];
  const pair_settings: PairSetting[] = [];
  for (const element of elementIds) {
    const globs = elementGlobs[element];
    if (element === source || globs == null) continue;
    model_pairs.push([source, element]);
    const zone_names = splitPatterns(globs);
    if (zone_names.length) {
      pair_settings.push({ a_model_id: source, b_model_id: element, tolerance_m: DEFAULT_TOLERANCE_MM / 1000, zone_names });
    }
  }
  if (!model_pairs.length) return undefined;
  const zone_names = splitPatterns(runGlobs);
  return {
    mode: "zones", model_pairs, zone_names: zone_names.length ? zone_names : null,
    ...(pair_settings.length > 0 && { pair_settings }),
  };
}

export function zoneSettingsKey(run: ZoneRun): string {
  const sortedGlobs = (globs?: string[] | null) => globs == null ? null : [...new Set(globs)].sort();
  const overrides = (run.pair_settings ?? []).flatMap(({ a_model_id, b_model_id, zone_names }) => (
    zone_names == null ? [] : [JSON.stringify([a_model_id, b_model_id, sortedGlobs(zone_names)])]
  ));
  return JSON.stringify([run.model_pairs.map(([a, b]) => `${a}:${b}`).sort(), sortedGlobs(run.zone_names), overrides.sort()]);
}
