import type { RuleMeta } from "../api/client";
import type { T } from "../i18n";

export function ruleSource(t: T, rule?: RuleMeta): string {
  const source = rule?.source;
  if (!source || source.kind === "unknown") return t("Source not recorded for this audit");
  const kinds = { ifc_spec: t("IFC specification"), ids: t("IDS requirement"), project_rule: t("Project rule"), heuristic: t("Heuristic") };
  return [kinds[source.kind], source.reference ?? t("Source reference unavailable"), source.edition, source.clause, source.uri,
    source.review === "draft" && t("Draft, not verified by a specialist")].filter(Boolean).join(" · ");
}
