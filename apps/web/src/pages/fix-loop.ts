export type GuidanceSection = { key: string; lines: string[] };

const lines = (v: unknown): string[] =>
  (Array.isArray(v) ? v : [v]).filter((x): x is string => typeof x === "string" && x.trim() !== "");

/** A finding's optional `fix_guidance`: plain text, or an object of texts and text lists. */
export function guidanceSections(value: unknown): GuidanceSection[] {
  const entries: [string, unknown][] = typeof value === "string" ? [["", value]]
    : value && typeof value === "object" ? Object.entries(value).filter(([key]) => key !== "rule_id") : [];
  return entries.map(([key, v]) => ({ key, lines: lines(v) })).filter((s) => s.lines.length > 0);
}

/** How the previous revision's findings ended up. `uncertain` and `withdrawn` (element removed) are not fixes. */
export function revisionOutcome(events: readonly { event: string }[]) {
  const n = (...kinds: string[]) => events.filter((e) => kinds.includes(e.event)).length;
  return {
    resolved: n("resolved"), stillOpen: n("persistent", "changed"), added: n("new", "recurring"),
    uncertain: n("uncertain"), withdrawn: n("withdrawn"),
  };
}
