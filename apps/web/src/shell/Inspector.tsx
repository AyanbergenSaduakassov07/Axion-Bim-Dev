import { ArrowLeft, Plus } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { EntityRef, Inspection, PropertySet } from "../api/client";
import { useElementCalculations, useInspect, useSystems, useTree } from "../api/queries";
import { useT } from "../i18n";
import { Q } from "../ui";
import { selectElement } from "./activeViewer";
import { propertyRows, valueText } from "./inspectorRows";

type Rows = [ReactNode, ReactNode][];

/** Revit-style property groups for one element, read from the stored IFC on demand (P24 D1). */
export function Inspector({ revisionId, projectId, globalId }: { revisionId: number; projectId?: number; globalId: string }) {
  const { t } = useT();
  const q = useInspect(revisionId, globalId);
  return (
    <div className="space-y-2">
      <button type="button" className="inline-flex items-center gap-1 text-muted hover:text-accent" onClick={() => selectElement(null)}>
        <ArrowLeft size={12} aria-hidden /> {t("Revision properties")}
      </button>
      <Q q={q} rows={8}>
        {(d: Inspection) => <Groups d={d} revisionId={revisionId} projectId={projectId} />}
      </Q>
    </div>
  );
}

function Groups({ d, revisionId, projectId }: { d: Inspection; revisionId: number; projectId?: number }) {
  const { t } = useT();
  const a = d.attributes;
  const ref = (r: EntityRef | null | undefined) => (r ? <Ref r={r} revisionId={revisionId} /> : "—");
  const refs = (rs: EntityRef[]) => (rs.length ? <span className="flex flex-col items-start">{rs.map((r) => <Ref key={r.step_id} r={r} revisionId={revisionId} />)}</span> : "—");
  const structural = (d as Inspection & { structural?: unknown }).structural; // T4 adds this key; the group appears when it does

  return (
    <div className="space-y-1">
      <h2 className="truncate text-sm font-semibold" title={String(a.Name ?? "")}>{valueText(a.Name ?? d.class)}</h2>
      <Group title={t("Identity")} rows={[
        [t("Class"), <span className="font-mono">{d.class}</span>],
        ["GlobalId", <span className="font-mono">{d.global_id}</span>],
        [t("Step id"), <span className="font-mono">#{d.step_id}</span>],
        [t("Name"), valueText(a.Name)],
        [t("Object type"), valueText(a.ObjectType)],
        [t("Tag"), valueText(a.Tag)],
      ]} />
      <Group title={t("Attributes")} open={false} rows={Object.entries(a).map(([k, v]) => [k, valueText(v)])} />
      {d.type && <Group title={t("Type")} rows={[[t("Type"), ref(d.type)]]} />}
      {[...d.psets, ...d.qtos].map((p) => <PsetGroup key={`${p.source}-${p.step_id}`} p={p} />)}
      {d.material && <Group title={t("Materials")} rows={materialRows(d.material)} />}
      {d.classification_refs.length > 0 && (
        <Group title={t("Classification")} rows={d.classification_refs.map((c) => [
          valueText(c.attributes.Identification ?? c.attributes.ItemReference),
          `${valueText(c.attributes.Name)} (${valueText(c.classification?.attributes.Name)})`,
        ])} />
      )}
      <Group title={t("Spatial")} rows={[
        [t("Container"), ref(d.spatial_container)],
        [t("Parent"), ref(d.aggregate_parent as EntityRef | null)],
        ...(d.aggregate_children.length ? [[t("Children"), refs(d.aggregate_children)] as [ReactNode, ReactNode]] : []),
      ]} />
      {d.systems.length > 0 && <Group title={t("Systems")} rows={[[t("Member of"), refs(d.systems)]]} />}
      {d.ports.length > 0 && (
        <Group title={t("Ports and connected elements")} rows={d.ports.map((p) => [
          `${valueText(p.attributes.Name ?? p.class)} · ${valueText(p.attributes.FlowDirection)}`,
          refs(p.connected_elements),
        ])} />
      )}
      {structural !== undefined && <Group title={t("Structural")} rows={structuralRows(structural, t("No analysis members linked."))} />}
      <CalculationsGroup revisionId={revisionId} projectId={projectId} globalId={d.global_id ?? ""} />
    </div>
  );
}

function PsetGroup({ p }: { p: PropertySet }) {
  const { t } = useT();
  const title = (
    <span className="normal-case [overflow-wrap:anywhere]">
      {valueText(p.attributes.Name ?? p.class)}
      {p.source === "type" && <span className="ml-1 rounded border border-line px-1 font-normal normal-case text-muted">{t("from type")}</span>}
    </span>
  );
  return <Group title={title} rows={propertyRows(p.members)} />;
}

function materialRows(m: NonNullable<Inspection["material"]>): Rows {
  const rows: Rows = [[m.class.replace("IfcMaterial", "") || "Material", valueText(m.attributes.Name ?? m.attributes.LayerSetName)]];
  for (const l of m.layers) rows.push([valueText(l.material?.attributes.Name ?? l.class), valueText(l.attributes.LayerThickness)]);
  for (const p of m.profiles) rows.push([valueText(p.material?.attributes.Name ?? p.class), valueText(p.attributes.Name ?? p.profile)]);
  return rows;
}

// shortcut: T4's structural payload shape is not frozen yet, so it renders generically; give it its own table when T4 merges
function structuralRows(s: unknown, empty: string): Rows {
  const items = Array.isArray(s) ? s : s && typeof s === "object" ? [s] : [];
  if (!items.length) return [["", empty]];
  return items.flatMap((item, i) =>
    item && typeof item === "object"
      ? Object.entries(item as Record<string, unknown>).map(([k, v]) => [`${i + 1}. ${k}`, valueText(v)] as [ReactNode, ReactNode])
      : [[String(i + 1), valueText(item)] as [ReactNode, ReactNode]],
  );
}

function CalculationsGroup({ revisionId, projectId, globalId }: { revisionId: number; projectId?: number; globalId: string }) {
  const { t } = useT();
  const calcs = useElementCalculations(revisionId, globalId).data ?? [];
  const rows: Rows = calcs.map((c) => [
    projectId ? <Link className="hover:text-accent" to={`/projects/${projectId}/calculations`}>{c.title}</Link> : c.title,
    t(c.status === "draft" ? "Draft" : c.status === "checked" ? "Checked" : "Approved"),
  ]);
  return (
    <Group title={t("Calculations")} rows={rows}>
      {projectId != null && (
        <Link className="mt-1 inline-flex items-center gap-1 text-accent hover:underline" to={`/projects/${projectId}/calculations?element=${encodeURIComponent(globalId)}`}>
          <Plus size={12} aria-hidden /> {t("Add calculation")}
        </Link>
      )}
    </Group>
  );
}

/** A linked entity; clicking selects it, and the explorer flies to it when it has geometry. */
function Ref({ r, revisionId }: { r: EntityRef; revisionId: number }) {
  const tree = useTree(revisionId).data;
  const systems = useSystems(revisionId).data;
  const name = (tree?.elements.find((e) => e.global_id === r.global_id) ?? systems?.find((s) => s.global_id === r.global_id))?.name;
  if (!r.global_id) return <span className="font-mono">{r.class} #{r.step_id}</span>;
  return (
    <button type="button" className="max-w-full truncate text-left text-accent hover:underline" title={r.global_id} onClick={() => selectElement(r.global_id!)}>
      {name ?? r.class} <span className="font-mono text-[10px] text-muted">{r.global_id}</span>
    </button>
  );
}

function Group({ title, rows, open = true, children }: { title: ReactNode; rows: Rows; open?: boolean; children?: ReactNode }) {
  return (
    <details open={open} className="border-b border-line pb-1">
      <summary className="cursor-pointer select-none bg-raised px-1 py-0.5 text-[11px] font-semibold uppercase tracking-wide">
        {title} <span className="font-normal text-muted">{rows.length || ""}</span>
      </summary>
      <dl className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-2 gap-y-0.5 px-1 pt-1">
        {rows.map(([k, v], i) => (
          <div key={i} className="contents">
            <dt className="truncate text-muted" title={typeof k === "string" ? k : undefined}>{k}</dt>
            <dd className="min-w-0 break-words">{v}</dd>
          </div>
        ))}
      </dl>
      {children}
    </details>
  );
}
