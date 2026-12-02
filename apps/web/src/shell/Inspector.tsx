import { ArrowLeft, ChevronRight, Plus } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { ApiError, type Element, type EntityRef, type Inspection, type PropertySet } from "../api/client";
import { useElement, useElementCalculations, useFindings, useInspect, useRevision, useSystems, useTree } from "../api/queries";
import { EditPanel } from "../edits/EditPanel";
import { useT } from "../i18n";
import { AnalysisPanel } from "../pages/Analysis";
import { ErrorState, Q, Severity, Skeleton, Status } from "../ui";
import { selectElement } from "./activeViewer";
import { propertyRows, quantityRows, valueText } from "./inspectorRows";

type Rows = [ReactNode, ReactNode][];

/** Revit-style property groups for one element, read from the stored IFC on demand (P24 D1). */
export function Inspector({ revisionId, projectId, globalId }: { revisionId: number; projectId?: number; globalId: string }) {
  const { t } = useT();
  const q = useInspect(revisionId, globalId);
  const element = useElement(revisionId, globalId);
  const error = element.error;
  const ambiguous = error instanceof ApiError && error.code === "ambiguous_global_id";
  return (
    <div className="space-y-2">
      <button type="button" className="inline-flex items-center gap-1 text-muted hover:text-accent" onClick={() => selectElement(null)}>
        <ArrowLeft size={12} aria-hidden /> {t("Revision properties")}
      </button>
      {ambiguous ? <ErrorState error={error} /> : element.isPending ? <Skeleton rows={8} /> : (
        <Q q={q} rows={8}>
          {(d: Inspection) => <Groups d={d} el={element.data} revisionId={revisionId} projectId={projectId} globalId={globalId} />}
        </Q>
      )}
    </div>
  );
}

function Groups({ d, el, revisionId, projectId, globalId }: {
  d: Inspection; el?: Element; revisionId: number; projectId?: number; globalId: string;
}) {
  const { t } = useT();
  const revision = useRevision(revisionId).data;
  const a = d.attributes;
  const ref = (r: EntityRef | null | undefined) => (r ? <Ref r={r} revisionId={revisionId} /> : "—");
  const refs = (rs: EntityRef[]) => (rs.length ? <span className="flex flex-col items-start">{rs.map((r) => <Ref key={r.step_id} r={r} revisionId={revisionId} />)}</span> : "—");

  return (
    <div className="space-y-1">
      <h2 className="truncate text-sm font-semibold" title={String(a.Name ?? "")}>{valueText(a.Name ?? d.class)}</h2>
      <FindingsGroup auditId={revision?.latest_audit_id} globalId={globalId} />
      <Group title={t("Identity")} rows={[
        [t("Class"), <span className="font-mono">{d.class}</span>],
        ["GlobalId", <span className="font-mono">{d.global_id}</span>],
        [t("Step id"), <span className="font-mono">#{d.step_id}</span>],
        [t("Object type"), valueText(a.ObjectType)],
        [t("Tag"), valueText(a.Tag)],
      ]} />
      <Group title={t("Attributes")} open={false} rows={Object.entries(a).map(([k, v]) => [k, valueText(v)])} />
      {d.type && <Group title={t("Type")} rows={[[t("Type"), ref(d.type)]]} />}
      {d.psets.map((p) => <PsetGroup key={`${p.source}-${p.step_id}`} p={p} />)}
      {d.qtos.map((p) => (
        <PsetGroup key={`${p.source}-${p.step_id}`} p={p} rows={el && quantityRows(p, d.qtos, el.quantities, (q, value) =>
          `${value} ${q.unit ?? t("(unit not declared)")} · ${t(q.method)}`)} />
      ))}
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
      {d.structural.length > 0 && <Group title={t("Structural")} rows={structuralRows(d.structural, t("No analysis members linked."))} />}
      <CalculationsGroup revisionId={revisionId} projectId={projectId} globalId={d.global_id ?? ""} />
      {d.class === "IfcBeam" && (
        <Group title={t("Beam check")}>
          <AnalysisPanel revisionId={revisionId} globalId={globalId} />
        </Group>
      )}
      {el && revision?.model_id != null && (
        <Group title={t("Propose change")}>
          <EditPanel el={el} revisionId={revisionId} modelId={revision.model_id} />
        </Group>
      )}
    </div>
  );
}

function FindingsGroup({ auditId, globalId }: { auditId: number | null | undefined; globalId: string }) {
  const { t } = useT();
  const findings = useFindings(auditId, { global_id: globalId }, { size: 1000 });
  const mine = findings.data ?? [];
  const empty = <p className="px-1 pt-1 text-muted">{t("No findings for this element in the latest audit.")}</p>;
  return (
    <Group title={`${t("Findings")} (${mine.length})`}>
      {auditId == null ? empty : (
        <Q q={findings} rows={2}>
          {() => mine.length === 0 ? empty : (
            <ul className="space-y-1 px-1 pt-1">
              {mine.map((f) => (
                <li key={f.identity_key} className="flex flex-wrap items-center gap-2">
                  <Severity value={f.severity} /> <Status value={f.status} /> <span className="text-xs">{f.rule_id}</span>
                </li>
              ))}
            </ul>
          )}
        </Q>
      )}
    </Group>
  );
}

function PsetGroup({ p, rows = propertyRows(p.members) }: { p: PropertySet; rows?: Rows }) {
  const { t } = useT();
  const title = (
    <span className="normal-case [overflow-wrap:anywhere]">
      {valueText(p.attributes.Name ?? p.class)}
      {p.source === "type" && <span className="ml-1 rounded border border-line px-1 font-normal normal-case text-muted">{t("from type")}</span>}
    </span>
  );
  return <Group title={title} rows={rows} />;
}

function materialRows(m: NonNullable<Inspection["material"]>): Rows {
  const rows: Rows = [[m.class.replace("IfcMaterial", "") || "Material", valueText(m.attributes.Name ?? m.attributes.LayerSetName)]];
  for (const l of m.layers) rows.push([valueText(l.material?.attributes.Name ?? l.class), valueText(l.attributes.LayerThickness)]);
  for (const p of m.profiles) rows.push([valueText(p.material?.attributes.Name ?? p.class), valueText(p.attributes.Name ?? p.profile)]);
  return rows;
}

type Members = Inspection["structural"];
const amount = (c: { value: number | boolean | null; unit: string | null } | null | undefined) =>
  c?.value == null ? "—" : `${c.value}${c.unit ? ` ${c.unit}` : ""}`;

/** One row per analysis member, then one per reaction with its force/moment components as written in the file. */
function structuralRows(members: Members, empty: string): Rows {
  if (!members.length) return [["", empty]];
  return members.flatMap((m) => [
    [m.name ?? m.class, `${m.class.replace("IfcStructural", "")} · L ${amount(m.length)}`] as [ReactNode, ReactNode],
    ...m.reactions.map(
      (r) =>
        [
          `↳ ${r.result_group.name ?? r.class}`,
          Object.entries(r.applied_load?.components ?? {})
            .map(([k, c]) => `${k} ${amount(c)}`)
            .join(", ") || "—",
        ] as [ReactNode, ReactNode],
    ),
  ]);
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

function Group({ title, rows = [], open = true, children }: { title: ReactNode; rows?: Rows; open?: boolean; children?: ReactNode }) {
  return (
    <details open={open} className="group border-b border-line/60 pb-1 last:border-b-0">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-md px-1 py-0.5 text-xs font-medium text-muted transition-colors select-none hover:bg-raised hover:text-fg">
        <ChevronRight size={12} aria-hidden className="shrink-0 transition-transform group-open:rotate-90" />
        {title} <span className="ml-auto font-normal text-muted">{rows.length || ""}</span>
      </summary>
      {rows.length > 0 && (
        <dl className="panel-enter grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-2 pt-1">
          {rows.map(([k, v], i) => (
            <div key={i} className="col-span-2 grid grid-cols-subgrid rounded-md px-1 transition-colors hover:bg-raised">
              <dt className="truncate text-muted" title={typeof k === "string" ? k : undefined}>{k}</dt>
              <dd className="min-w-0 break-words">{v}</dd>
            </div>
          ))}
        </dl>
      )}
      {children}
    </details>
  );
}
