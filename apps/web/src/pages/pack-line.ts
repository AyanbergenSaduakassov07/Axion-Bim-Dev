import type { AuditSummary } from "../api/client";
import type { T } from "../i18n";

type Pack = NonNullable<AuditSummary["packs"]>[number];

/** The pack as the audit recorded it; flags a pack file that has moved on since (P11). */
export function packLine(t: T, p: Pack): { text: string; outdated: boolean } {
  const used = `${p.title} ${p.version}`;
  if (!p.outdated) return { text: used, outdated: false };
  const current = p.current_version ? `${p.title} ${p.current_version}` : t("no longer available");
  return { text: t("Audited with {used}; current {current}", { used, current }), outdated: true };
}
