import { useState } from "react";
import type { Coordination } from "../api/client";
import { useCoordination } from "../api/queries";
import { locale, useT, type T } from "../i18n";
import { input, Panel, Status } from "../ui";
import { decisionLabel, STAGES, stageLabel, TONE } from "./Gate";

function checkLabel(t: T, c: Coordination["checks"][number]["check"]): string {
  if (c === "length_unit") return t("Length unit");
  if (c === "georeferencing") return t("Georeferencing");
  if (c === "site_coordinates") return t("Site coordinates");
  if (c === "base_grid") return t("Base model grid and levels");
  if (c === "model_sections") return t("Model sections");
  return t("Storey levels");
}

/** Display rounding only: drops float noise like 2.70000000000008 (the backend keeps full values). */
const round = (x: unknown, digits: number) => (typeof x === "number" ? String(Number(x.toFixed(digits))) : String(x));

function value(v: unknown): string {
  if (v == null) return "—";
  if (Array.isArray(v)) return v.map((e) => `${round(e, 3)} m`).join(", ") || "—"; // storey levels to the mm
  if (typeof v === "object") return Object.entries(v).filter(([k]) => k !== "map_unit_scale")
    .map(([k, x]) => `${k} ${round(x, 6)}`).join(", "); // ~0.1 m
  return String(v);
}

type BaseGridEvidence = {
  has_grid_axes: boolean | null;
  storeys: { name: string | null; elevation_m: number | null }[];
};

function gridValue(t: T, evidence: BaseGridEvidence | null): string {
  if (!evidence) return t("no delivery");
  const axes = evidence.has_grid_axes == null
    ? t("Grid axes unavailable")
    : t(evidence.has_grid_axes ? "Tagged U and V axes present" : "Tagged U and V axes missing");
  const levels = evidence.storeys.map(({ name, elevation_m }) => {
    const elevation = elevation_m == null ? "—" : t("{value} m", { value: round(elevation_m, 3) });
    return name ? `${name} (${elevation})` : elevation;
  });
  return [axes, ...levels].join(" · ");
}

const OFFSET_LABELS = [
  ["dE_m", "East offset"],
  ["dN_m", "North offset"],
  ["dH_m", "Height offset"],
  ["horizontal_m", "Horizontal offset"],
  ["rotation_deg", "Rotation offset"],
] as const;

function offsetValue(t: T, offset: unknown): string {
  if (!offset || typeof offset !== "object") return "—";
  const values = offset as Record<string, unknown>;
  const format = (n: number) => n.toLocaleString(locale(), { maximumFractionDigits: 2 });
  return OFFSET_LABELS.flatMap(([key, label]) => {
    const n = values[key];
    if (typeof n !== "number" || !Number.isFinite(n)) return [];
    const inCentimetres = Math.abs(n) < 1;
    const measurement = key === "rotation_deg"
      ? `${format(n)}°`
      : t(inCentimetres ? "{value} cm" : "{value} m", { value: format(inCentimetres ? n * 100 : n) });
    return [`${t(label)} ${measurement}`];
  }).join(" · ") || "—";
}

function CheckValues({ check, t }: { check: Coordination["checks"][number]; t: T }) {
  const offsets = check.offsets;
  return (
    <>
      {Object.entries(check.actual).map(([model, v]) => (
        <div key={model}>
          {model}: {check.check === "base_grid" ? gridValue(t, v as BaseGridEvidence | null)
            : check.check === "model_sections" && v == null ? t("No section") : value(v)}
          {check.check === "site_coordinates" && <div className="text-xs">{t("Site coordinates look like an exporter default")}</div>}
          {offsets && <div className="text-xs">{t("Georeference offsets")} · {offsetValue(t, offsets[model])}</div>}
        </div>
      ))}
      {check.missing_sections && check.missing_sections.length > 0 && (
        <div>{t("Missing sections: {sections}", { sections: check.missing_sections.join(", ") })}</div>
      )}
      {check.untagged_models && check.untagged_models.length > 0 && (
        <div>{t("Models without a section: {models}", { models: check.untagged_models.join(", ") })}</div>
      )}
      {check.reasons?.map((reason) => <div className="text-xs" key={reason}>{t(reason)}</div>)}
      {check.source && <div className="text-xs">{check.source}</div>}
    </>
  );
}

/** Project-level decision over every model's latest delivery and cross-model consistency (D-39). */
export function CoordinationPanel({ projectId }: { projectId: number }) {
  const { t } = useT();
  const [stage, setStage] = useState("");
  const d = useCoordination(projectId, stage).data;
  if (!d || (d.models.length === 0 && !d.checks.some((c) => c.check === "model_sections" && c.status === "warning"))) return null;
  return (
    <Panel title={t("Project coordination")}>
      <div className="space-y-3 px-3 py-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded border px-2 py-0.5 font-semibold ${TONE[d.decision]}`} data-testid="project-decision">
            {decisionLabel(t, d.decision)}
          </span>
          {d.models.map((m) => (
            <span key={m.model_id} className="text-muted">
              {m.name} {m.seq != null ? `r${m.seq}` : ""}: {m.decision ? decisionLabel(t, m.decision) : t("no delivery")}
            </span>
          ))}
          <label className="ml-auto flex items-center gap-1 text-xs text-muted">
            {t("Stage")}
            <select className={`${input} text-fg`} value={stage} onChange={(e) => setStage(e.target.value)}>
              <option value="">{t("Latest delivery")}</option>
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {stageLabel(t, s)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <table className="w-full text-left">
          <tbody>
            {d.checks.map((c) => (
              <tr key={c.check} className="border-t border-line">
                <td className="py-1 pr-3">{checkLabel(t, c.check)}</td>
                <td className="py-1 pr-3">
                  <Status value={c.status} />
                </td>
                <td className="py-1 text-muted">
                  <CheckValues check={c} t={t} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-xs text-muted">
          {t("Latest revision of each model. Storey levels lists only the levels that the other models do not have (10 mm tolerance).")}
        </p>
      </div>
    </Panel>
  );
}
