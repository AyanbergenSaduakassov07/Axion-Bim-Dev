import { Fragment, useState } from "react";
import { useLoin } from "../api/queries";
import type { components } from "../api/schema";
import { useT } from "../i18n";
import { Q } from "../ui";
import { stageLabel } from "./Gate";

type Loin = components["schemas"]["LoinOut"];

const geometryFacets = {
  detail: "detail",
  dimensionality: "dimensionality",
  location: "location",
  appearance: "appearance",
  parametric_behaviour: "parametric behaviour",
};
const actorRoles = { requesting: "Requesting", providing: "Providing", checking: "Checking" };
const statusLabels = { verified: "Verified", customer_choice: "Customer choice", pending_source: "Pending source" };
const tableClass = "w-full text-left [&_td]:px-2 [&_td]:py-1 [&_th]:px-2 [&_th]:py-1";

const text = (value: unknown) => typeof value === "string" ? value : "";
const strings = (value: unknown) => Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
const muted = (status: unknown) => status === "customer_choice" || status === "pending_source" ? "text-muted" : undefined;

function Status({ value }: { value: unknown }) {
  const { t } = useT();
  const label = Object.entries(statusLabels).find(([status]) => status === value)?.[1];
  return label && <span className={muted(value)}>{t(label)}</span>;
}

function SectionEvidence({ section }: { section: Record<string, unknown> }) {
  const { t } = useT();
  const sources = typeof section.source === "string" ? [section.source] : strings(section.source);
  return (
    <p className="flex flex-wrap gap-x-2">
      <Status value={section.status} />
      {sources.length > 0 && <span className="text-muted">{t("Sources")} {sources.join(", ")}</span>}
    </p>
  );
}

function Geometry({ geometry }: { geometry: Loin["geometry"] }) {
  const { t } = useT();
  return (
    <div className="overflow-x-auto">
      <table className={tableClass}>
        <caption className="text-left font-medium">{t("Geometry")}</caption>
        <thead className="text-muted">
          <tr>
            <th scope="col">{t("Facet")}</th>
            <th scope="col">{t("Value")}</th>
            <th scope="col">{t("Status")}</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(geometryFacets).map(([key, label]) => (
            <tr key={key} className="border-t border-line">
              <th scope="row" className="font-medium">{t(label)}</th>
              <td className={muted(geometry.status)}>{t(text(geometry[key]))}</td>
              <td><Status value={geometry.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type LodRow = { object: string; table: string; lod: Record<string, string> };

const lodRows = (value: unknown): LodRow[] =>
  Array.isArray(value)
    ? value.filter((row): row is LodRow => typeof row?.object === "string" && typeof row?.lod === "object" && row.lod !== null)
    : [];

function LodByObject({ geometry }: { geometry: Loin["geometry"] }) {
  const { t } = useT();
  const rows = lodRows(geometry.by_object);
  if (rows.length === 0) return null;
  return (
    <div className="overflow-x-auto">
      <table className={tableClass}>
        <caption className="text-left font-medium">{t("Geometry by object and stage")}</caption>
        <thead className="text-muted">
          <tr>
            <th scope="col">{t("Object")}</th>
            <th scope="col">{t("Stage")}</th>
            <th scope="col">{t("Level of detail")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.flatMap((row) =>
            Object.entries(row.lod).map(([stage, detail], i) => (
              <tr key={`${row.object}-${stage}`} className={i === 0 ? "border-t border-line align-top" : "align-top"}>
                <th scope="row" className="font-medium">{i === 0 ? `${row.object} (${row.table})` : ""}</th>
                <td>{stage}</td>
                <td>{detail}</td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}

function Objects({ objects }: { objects: Loin["objects"] }) {
  const { t } = useT();
  return (
    <div className="overflow-x-auto">
      <table className={`${tableClass} break-words`}>
        <caption className="text-left font-medium">{t("Objects")}</caption>
        <thead className="text-muted">
          <tr>
            <th scope="col">{t("Specification name")}</th>
            <th scope="col">{t("Object facets")}</th>
            <th scope="col">{t("Alphanumeric requirements")}</th>
          </tr>
        </thead>
        <tbody>
          {objects.map((obj) => (
            <tr key={obj.specification} className="border-t border-line align-top">
              <th scope="row" className="font-medium">
                <span className="block font-mono">{obj.specification}</span>
                {t(obj.name)}
              </th>
              <td className="font-mono [overflow-wrap:anywhere]">{obj.object.join(", ")}</td>
              <td className="font-mono [overflow-wrap:anywhere]">{obj.alphanumeric.join(", ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LoinContent({ loin }: { loin: Loin }) {
  const { t } = useT();
  return (
    <div className="space-y-3 pt-2">
      <section>
        <h4 className="font-medium">{t("Purpose")}</h4>
        <p className={muted(loin.purpose.status)}>{t(text(loin.purpose.text))}</p>
        <SectionEvidence section={loin.purpose} />
      </section>
      <section>
        <h4 className="font-medium">{t("Actors")}</h4>
        <dl className={`grid grid-cols-[max-content_1fr] gap-x-2 ${muted(loin.actors.status) ?? ""}`}>
          {Object.entries(actorRoles).map(([role, label]) => (
            <Fragment key={role}>
              <dt>{t(label)}</dt>
              <dd>{t(text(loin.actors[role]))}</dd>
            </Fragment>
          ))}
        </dl>
        <SectionEvidence section={loin.actors} />
      </section>
      <section>
        <h4 className="font-medium">{t("Milestones")}</h4>
        <ul className="list-disc pl-4">
          {loin.milestones.map((stage) => <li key={stage}>{stageLabel(t, stage)}</li>)}
        </ul>
      </section>
      <Geometry geometry={loin.geometry} />
      <LodByObject geometry={loin.geometry} />
      <section>
        <h4 className="font-medium">{t("Documentation")}</h4>
        <ul className={`list-disc pl-4 ${muted(loin.documentation.status) ?? ""}`}>
          {strings(loin.documentation.items).map((item) => <li key={item}>{t(item)}</li>)}
        </ul>
        <SectionEvidence section={loin.documentation} />
      </section>
      <Objects objects={loin.objects} />
    </div>
  );
}

export function LoinPanel({ packId }: { packId: string }) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const loin = useLoin(packId, open);
  return (
    <details className="rounded border border-line px-2 py-1" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer font-medium">{t("Level of information need (ISO 7817-1)")}</summary>
      {open && <Q q={loin} rows={2}>{(data) => <LoinContent loin={data} />}</Q>}
    </details>
  );
}
