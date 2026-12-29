import { Info, Plus } from "lucide-react";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";
import type { CalcStatus, Calculation, Discipline, FrameFormIn, FrameIfcIn, FrameResult } from "../api/client";
import {
  useCalculationMutations, useCalculations, useCan, useFrameAnalysis, useModels, useProjects, useRevisions,
  useStructuralAnalysis,
} from "../api/queries";
import { locale, useT } from "../i18n";
import { btn, btnPrimary, date, input, Panel, Q } from "../ui";
import { CalculationForm, DISCIPLINES, disciplineLabel, ReviewButton } from "./CalculationForm";
import { parseCalcParam } from "./calcForm";

const STATUSES: CalcStatus[] = ["draft", "checked", "approved"];
const STATUS_LABEL: Record<CalcStatus, string> = { draft: "Draft", checked: "Checked", approved: "Approved" };
const STATUS_TONE: Record<CalcStatus, string> = { draft: "text-muted", checked: "text-sev-low", approved: "text-ok" };

/** Per-project register of engineer calculations (P24 C1). `?element=<GlobalId>` opens a new entry linked to it. */
export function Calculations() {
  const projectId = Number(useParams().projectId);
  const [params, setParams] = useSearchParams();
  const linked = params.get("element");
  const deepLinked = parseCalcParam(params.get("calc"));
  const q = useCalculations(projectId);
  const { t } = useT();
  const [discipline, setDiscipline] = useState<Discipline | "">("");
  const [status, setStatus] = useState<CalcStatus | "">("");
  const [editing, setEditing] = useState<number | "new" | null>(deepLinked ?? (linked ? "new" : null));

  const close = () => {
    setEditing(null);
    if (linked || deepLinked) setParams({}, { replace: true });
  };
  const { write } = useCan(projectId);
  const current = typeof editing === "number" ? q.data?.find((c) => c.id === editing) ?? null : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold">{t("Calculations")}</h1>
        <label className="ml-auto flex items-center gap-1 text-xs text-muted">
          {t("Discipline")}
          <select className={input} value={discipline} onChange={(e) => setDiscipline(e.target.value as Discipline | "")}>
            <option value="">{t("All")}</option>
            {DISCIPLINES.map((d) => <option key={d} value={d}>{t(disciplineLabel(d))}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-1 text-xs text-muted">
          {t("Status")}
          <select className={input} value={status} onChange={(e) => setStatus(e.target.value as CalcStatus | "")}>
            <option value="">{t("All")}</option>
            {STATUSES.map((s) => <option key={s} value={s}>{t(STATUS_LABEL[s])}</option>)}
          </select>
        </label>
        {write && <button className={btnPrimary} onClick={() => setEditing("new")}>
          <Plus size={14} aria-hidden /> {t("New calculation")}
        </button>}
      </div>
      <p role="note" className="flex items-center gap-2 rounded border border-line bg-raised px-3 py-1.5 text-xs">
        <Info size={14} className="shrink-0 text-accent" aria-hidden />
        {t("Calculations are a register. They never change the gate, the score or the findings.")}
      </p>

      {((editing === "new" && write) || current) && (
        <Panel title={current ? t("Edit calculation") : t("New calculation")}>
          <CalculationForm
            key={editing}
            projectId={projectId}
            calc={current}
            initialIds={linked ? [linked] : []}
            onDone={close}
          />
        </Panel>
      )}

      <Q q={q} rows={6} empty={(d) => d.length === 0 && t("No calculations yet. Add the first one with New calculation.")}>
        {(all: Calculation[]) => {
          const rows = all.filter((c) => (!discipline || c.discipline === discipline) && (!status || c.status === status));
          return (
            <div className="overflow-x-auto rounded border border-line bg-panel">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-line bg-raised text-muted">
                  <tr>
                    {["Title", "Discipline", "Method", "Clause", "Status", "Elements", "Updated", ""].map((h, i) => (
                      <th key={i} scope="col" className="px-2 py-1.5 font-medium">{h && t(h)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((c) => (
                    <tr key={c.id} className={`border-b border-line last:border-0 ${c.id === editing ? "bg-raised" : ""}`}>
                      <td className="px-2 py-1">
                        <button className="cursor-pointer text-left font-medium hover:text-accent" onClick={() => setEditing(c.id)}>{c.title}</button>
                      </td>
                      <td className="px-2 py-1">{t(disciplineLabel(c.discipline))}</td>
                      <td className="max-w-48 truncate px-2 py-1" title={c.method}>{c.method}</td>
                      <td className="px-2 py-1">
                        {c.clause_source === "pending_source" ? (
                          <span className="rounded-full border border-sev-medium px-1.5 text-sev-medium">{t("source pending")}</span>
                        ) : (
                          c.clause
                        )}
                      </td>
                      <td className={`px-2 py-1 font-medium ${STATUS_TONE[c.status]}`}>{t(STATUS_LABEL[c.status])}</td>
                      <td className="px-2 py-1 font-mono">{c.element_global_ids?.length ?? 0}</td>
                      <td className="px-2 py-1 font-mono text-muted">{date(c.updated_at)}</td>
                      <td className="px-2 py-1">{write && <ReviewButton projectId={projectId} calc={c} />}</td>
                    </tr>
                  ))}
                  {rows.length === 0 && (
                    <tr><td colSpan={8} className="px-2 py-3 text-center text-muted">{t("No calculations match these filters.")}</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          );
        }}
      </Q>

      <FrameAid key={projectId} projectId={projectId} />
    </div>
  );
}

type FrameLoad = FrameFormIn["loads"][number];
type NodalLoad = Extract<FrameLoad, { node_id: number }>;
type UniformLoad = Extract<FrameLoad, { member_id: number }>;
type MemberProperties = NonNullable<FrameIfcIn["member_properties"]>[number];
type FrameColumn<Row> = { key: keyof Row; label: string; kind?: "whole" | "check" | "optional" | "read" };

const FRAME_WARNING = "Engineering aid, not a code check. Linear elastic, small displacements, no buckling, no load combinations unless entered.";
const SAMPLE_FRAME: FrameFormIn = {
  nodes: [{ id: 1, x_m: 0, y_m: 0 }, { id: 2, x_m: 6, y_m: 0 }],
  members: [{ id: 1, start_node: 1, end_node: 2, e_pa: 200e9, a_m2: 0.02, i_m4: 8e-5 }],
  supports: [
    { node_id: 1, fix_x: true, fix_y: true, fix_rz: false },
    { node_id: 2, fix_x: false, fix_y: true, fix_rz: false },
  ],
  loads: [{ member_id: 1, udl_n_per_m: -12000 }],
};
const FRAME_PROPERTIES = [
  { key: "e_pa", label: "E (Pa)" }, { key: "a_m2", label: "A (m²)" }, { key: "i_m4", label: "I (m⁴)" },
] as const;
const NODE_COLUMNS: FrameColumn<FrameFormIn["nodes"][number]>[] = [
  { key: "id", label: "Node ID", kind: "whole" }, { key: "x_m", label: "X (m)" }, { key: "y_m", label: "Y (m)" },
];
const MEMBER_COLUMNS: FrameColumn<FrameFormIn["members"][number]>[] = [
  { key: "id", label: "Member ID", kind: "whole" }, { key: "start_node", label: "Start node", kind: "whole" },
  { key: "end_node", label: "End node", kind: "whole" }, ...FRAME_PROPERTIES,
];
const SUPPORT_COLUMNS: FrameColumn<FrameFormIn["supports"][number]>[] = [
  { key: "node_id", label: "Node ID", kind: "whole" }, { key: "fix_x", label: "Fix X", kind: "check" },
  { key: "fix_y", label: "Fix Y", kind: "check" }, { key: "fix_rz", label: "Fix rotation", kind: "check" },
];
const NODAL_LOAD_COLUMNS: FrameColumn<NodalLoad>[] = [
  { key: "node_id", label: "Node ID", kind: "whole" },
  { key: "fx_n", label: "Fx (N)" }, { key: "fy_n", label: "Fy (N)" }, { key: "mz_nm", label: "Mz (N·m)" },
];
const UDL_COLUMNS: FrameColumn<UniformLoad>[] = [
  { key: "member_id", label: "Member ID", kind: "whole" }, { key: "udl_n_per_m", label: "Local y (N/m)" },
];
const OVERRIDE_COLUMNS: FrameColumn<MemberProperties>[] = [
  { key: "member_id", label: "Member ID", kind: "read" },
  ...FRAME_PROPERTIES.map((column) => ({ ...column, kind: "optional" as const })),
];

interface FrameTableProps<Row> {
  title: string;
  rows: Row[];
  columns: FrameColumn<Row>[];
  onChange: (rows: Row[]) => void;
  newRow?: () => Row;
}

function FrameTable<Row extends object>({ title, rows, columns, onChange, newRow }: FrameTableProps<Row>) {
  const { t } = useT();
  const edit = (index: number, key: keyof Row, value: number | boolean | undefined) =>
    onChange(rows.map((row, i) => i === index ? { ...row, [key]: value } : row));
  return (
    <fieldset className="min-w-0 space-y-1 rounded border border-line p-2">
      <legend className="px-1 text-xs font-medium">{t(title)}</legend>
      <div className="overflow-x-auto">
        <table aria-label={t(title)} className="w-full text-left text-xs">
          <thead><tr>
            {columns.map(({ key, label }) => <th key={String(key)} scope="col" className="px-1 pb-1 font-medium text-muted">{t(label)}</th>)}
            {newRow && <th scope="col"><span className="sr-only">{t("Remove row")}</span></th>}
          </tr></thead>
          <tbody>{rows.map((row, i) => (
            <tr key={i}>
              {columns.map(({ key, label, kind }) => {
                const value = row[key];
                const common = {
                  "aria-label": t("{field}, row {row}", { field: t(label), row: i + 1 }),
                };
                return <td key={String(key)} className="p-1">
                  {kind === "read" ? <span className="font-mono">{String(value)}</span> : kind === "check" ? (
                    <input {...common} type="checkbox" checked={value === true} onChange={(e) => edit(i, key, e.target.checked)} />
                  ) : (
                    <input {...common} type="number" required={kind !== "optional"} min={kind === "whole" ? 1 : undefined}
                      step={kind === "whole" ? 1 : "any"} className={`${input} w-full min-w-20 font-mono`}
                      value={typeof value === "number" && Number.isFinite(value) ? value : ""}
                      onChange={(e) => {
                        if (!e.target.validity.badInput) edit(i, key, e.target.value === "" && kind === "optional" ? undefined : e.target.valueAsNumber);
                      }} />
                  )}
                </td>;
              })}
              {newRow && <td className="p-1">
                <button type="button" className={btn} aria-label={t("Remove {table} row {row}", { table: t(title), row: i + 1 })}
                  onClick={() => onChange(rows.filter((_, index) => i !== index))}>×</button>
              </td>}
            </tr>
          ))}</tbody>
        </table>
      </div>
      {newRow && <button type="button" className={btn} onClick={() => onChange([...rows, newRow()])}>{t("Add row")}</button>}
    </fieldset>
  );
}

interface FrameGeometryProps {
  body: FrameFormIn;
  onChange: (body: FrameFormIn) => void;
}

function ManualFrameFields({ body, onChange }: FrameGeometryProps) {
  const { t } = useT();
  return (
    <>
      <p className="text-xs text-muted">{t("Example values are prefilled. Replace them with your inputs.")}</p>
      <FrameTable title="Frame nodes" columns={NODE_COLUMNS} rows={body.nodes} onChange={(nodes) => onChange({ ...body, nodes })}
        newRow={() => ({ id: Math.max(0, ...body.nodes.map((row) => row.id || 0)) + 1, x_m: 0, y_m: 0 })} />
      <FrameTable title="Frame members" columns={MEMBER_COLUMNS} rows={body.members} onChange={(members) => onChange({ ...body, members })}
        newRow={() => ({ ...SAMPLE_FRAME.members[0], id: Math.max(0, ...body.members.map((row) => row.id || 0)) + 1 })} />
      <FrameTable title="Frame supports" columns={SUPPORT_COLUMNS} rows={body.supports} onChange={(supports) => onChange({ ...body, supports })}
        newRow={() => ({ node_id: body.nodes.find((node) => !body.supports.some((support) => node.id === support.node_id))?.id ?? 1, fix_x: true, fix_y: true, fix_rz: false })} />
      <FrameLoadFields loads={body.loads} onChange={(loads) => onChange({ ...body, loads })} />
    </>
  );
}

function FrameLoadFields({ loads, onChange }: { loads: FrameLoad[]; onChange: (loads: FrameLoad[]) => void }) {
  const nodal = loads.filter((load): load is NodalLoad => "node_id" in load);
  const uniform = loads.filter((load): load is UniformLoad => "member_id" in load);
  return (
    <>
      <FrameTable title="Nodal loads" rows={nodal} columns={NODAL_LOAD_COLUMNS}
        onChange={(next) => onChange([...next, ...uniform])} newRow={() => ({ node_id: 1, fx_n: 0, fy_n: 0, mz_nm: 0 })} />
      <FrameTable title="Uniform member loads" rows={uniform} columns={UDL_COLUMNS}
        onChange={(next) => onChange([...nodal, ...next])} newRow={() => ({ member_id: 1, udl_n_per_m: 0 })} />
    </>
  );
}

interface IfcFrameSource {
  modelId?: number;
  revisionId?: number;
  analysisId?: number;
  loadGroup?: number;
  replacementLoads?: FrameLoad[];
  properties?: MemberProperties[];
}

function IfcFrameFields({ projectId, state, onChange }: {
  projectId: number; state: IfcFrameSource; onChange: (state: IfcFrameSource) => void;
}) {
  const { t } = useT();
  const models = useModels(projectId);
  const revisions = useRevisions(state.modelId);
  const structural = useStructuralAnalysis(state.revisionId);
  const current = structural.data?.models.find((model) => model.step_id === state.analysisId);
  const error = models.error ?? revisions.error ?? structural.error;
  const pending = models.isLoading || revisions.isLoading || structural.isLoading;
  const supportLabel = "flex flex-col gap-1 text-xs text-muted";
  return (
    <>
      <div className="grid gap-2 sm:grid-cols-3">
        <label className={supportLabel}>{t("Model")}
          <select className={input} required value={state.modelId ?? ""}
            onChange={(e) => onChange({ modelId: Number(e.target.value) || undefined })}>
            <option value="">{t("Select a model")}</option>
            {models.data?.map((model) => <option key={model.id} value={model.id}>{model.name}</option>)}
          </select>
        </label>
        <label className={supportLabel}>{t("Revision")}
          <select className={input} required disabled={!state.modelId} value={state.revisionId ?? ""}
            onChange={(e) => onChange({ modelId: state.modelId, revisionId: Number(e.target.value) || undefined })}>
            <option value="">{t("Select a revision")}</option>
            {revisions.data?.map((rev) => <option key={rev.id} value={rev.id}>r{rev.seq} · {date(rev.created_at)}</option>)}
          </select>
        </label>
        <label className={supportLabel}>{t("IFC analysis model")}
          <select className={input} required disabled={!structural.data?.models.length} value={state.analysisId ?? ""}
            onChange={(e) => onChange({ modelId: state.modelId, revisionId: state.revisionId, analysisId: Number(e.target.value) || undefined })}>
            <option value="">{t("Select an analysis model")}</option>
            {structural.data?.models.map((model) => <option key={model.step_id} value={model.step_id}>{model.name || `#${model.step_id}`}</option>)}
          </select>
        </label>
      </div>
      {pending && <p role="status" className="text-xs text-muted">{t("Loading")}</p>}
      {structural.data?.models.length === 0 && <p className="text-xs text-muted">{t("This revision has no IFC analysis models.")}</p>}
      {error && <p role="alert" className="text-xs text-sev-critical">{t(error.message)}</p>}
      {current && (
        <>
          <p className="text-xs text-muted">{t("Enter any missing member properties in SI. For I, use the axis normal to the frame plane.")}</p>
          <FrameTable title="IFC member properties" columns={OVERRIDE_COLUMNS}
            rows={state.properties ?? current.members.map((member) => ({ member_id: member.step_id }))}
            onChange={(properties) => onChange({ ...state, properties })} />
          <label className={supportLabel}>{t("Frame loads")}
            <select className={input}
              value={state.replacementLoads ? "manual" : state.loadGroup ?? ""}
              onChange={(e) => {
                const value = e.target.value;
                onChange({ ...state, loadGroup: value === "" || value === "manual" ? undefined : Number(value),
                  replacementLoads: value === "manual" ? [] : undefined });
              }}>
              <option value="">{t("Use the sole IFC load group")}</option>
              {current.loads.some((load) => !load.load_group) && <option value={0}>{t("Ungrouped IFC loads")}</option>}
              {current.load_groups.map((load) => <option key={load.step_id} value={load.step_id}>{load.name || `#${load.step_id}`}</option>)}
              <option value="manual">{t("Enter replacement loads")}</option>
            </select>
          </label>
          {state.replacementLoads && (
            <>
              <p className="text-xs text-muted">{t("Use IFC STEP IDs for load targets. Node IDs are {nodes}.", { nodes: current.connections.map((node) => node.step_id).join(", ") })}</p>
              <FrameLoadFields loads={state.replacementLoads} onChange={(replacementLoads) => onChange({ ...state, replacementLoads })} />
            </>
          )}
        </>
      )}
    </>
  );
}

const MAX_RESULT_FIELDS = [
  ["Maximum |N|", "N", "max_n_n"], ["Maximum |V|", "N", "max_v_n"], ["Maximum |M|", "N·m", "max_m_nm"],
  ["Maximum transverse displacement", "m", "max_transverse_displacement_m"],
  ["Maximum deflection from chord", "m", "max_chord_deflection_m"],
] as const;

function FrameAid({ projectId }: { projectId: number }) {
  const { t } = useT();
  const [source, setSource] = useState("manual");
  const [manual, setManual] = useState(SAMPLE_FRAME);
  const [ifc, setIfc] = useState<IfcFrameSource>({});
  const run = useFrameAnalysis(projectId);
  const { create } = useCalculationMutations(projectId);
  const role = useProjects().data?.find((project) => project.id === projectId)?.role;
  const busy = run.isPending || create.isPending;
  const clearResult = () => { run.reset(); create.reset(); };
  const submit = () => {
    create.reset();
    if (source === "manual") run.mutate(manual);
    else if (ifc.revisionId && ifc.analysisId) run.mutate({
      revision_id: ifc.revisionId, model_step_id: ifc.analysisId, load_group_step_id: ifc.loadGroup,
      loads: ifc.replacementLoads, member_properties: ifc.properties,
    });
  };
  const save = (result: FrameResult) => create.mutate({
    title: t("Frame aid"),
    discipline: "structural",
    method: result.method_version,
    clause: "",
    element_global_ids: result.element_global_ids,
    results_json: [
      { name: t("Assumptions"), value: t(result.warning), unit: "" },
      ...MAX_RESULT_FIELDS.map(([name, unit, key]) => ({
        name: t(name), unit, value: Math.max(...Object.values(result.member_forces).map((member) => member[key])),
      })),
    ],
  });

  return (
    <Panel title={t("Frame aid")}>
      <p className="mb-3 text-xs">{t(FRAME_WARNING)}</p>
      <form aria-label={t("Frame aid")} onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <fieldset disabled={busy} className="space-y-2">
          <label className="flex items-center gap-2 text-xs text-muted">{t("Frame input source")}
            <select className={input} value={source} onChange={(e) => { clearResult(); setSource(e.target.value); }}>
              <option value="manual">{t("Manual frame input")}</option>
              <option value="ifc">{t("IFC analysis model")}</option>
            </select>
          </label>
          {source === "manual" ? (
            <ManualFrameFields body={manual} onChange={(next) => { clearResult(); setManual(next); }} />
          ) : (
            <IfcFrameFields projectId={projectId} state={ifc} onChange={(next) => { clearResult(); setIfc(next); }} />
          )}
          <p className="text-xs text-muted">{t("Member local +x points from start to end. Local +y is 90° counterclockwise.")}</p>
          <button className={btnPrimary} disabled={source === "ifc" && !ifc.analysisId}>
            {run.isPending ? t("Solving frame…") : t("Solve frame")}
          </button>
        </fieldset>
      </form>
      {run.error && <p role="alert" className="mt-2 text-sm text-sev-critical">{t(run.error.message)}</p>}
      {run.data && (
        <div className="mt-4 space-y-2">
          <FrameResults result={run.data} />
          <button type="button" className={btn} disabled={role === "viewer" || busy || create.isSuccess}
            onClick={() => { if (run.data) save(run.data); }}>{t("Save as draft")}</button>
          {role === "viewer" && <p className="text-xs text-muted">{t("Your role in this project does not allow this.")}</p>}
          {create.isSuccess && <p role="status" className="text-xs text-ok">{t("Frame result saved as a draft calculation.")}</p>}
          {create.error && <p role="alert" className="text-sm text-sev-critical">{t(create.error.message)}</p>}
        </div>
      )}
    </Panel>
  );
}

function FrameResults({ result }: { result: FrameResult }) {
  const { t } = useT();
  return (
    <>
      <p className="text-xs font-mono text-muted">{t("Method")} {result.method_version}</p>
      {result.plane && <p className="text-xs font-mono text-muted">
        {t("IFC plane origin (m) ({origin}), x-axis ({x}), y-axis ({y})", {
          origin: result.plane.origin_m.map(frameNumber).join(", "),
          x: result.plane.x_axis.map(frameNumber).join(", "), y: result.plane.y_axis.map(frameNumber).join(", "),
        })}
      </p>}
      <FrameResultTable title="Node displacements" columns={["Node ID", "Ux (m)", "Uy (m)", "Rz (rad)"]}
        rows={Object.entries(result.displacements).map(([id, value]) => [id, value.ux_m, value.uy_m, value.rz_rad])} />
      <FrameResultTable title="Support reactions" columns={["Node ID", "Fx (N)", "Fy (N)", "Mz (N·m)"]}
        rows={Object.entries(result.reactions).map(([id, value]) => [id, value.fx_n, value.fy_n, value.mz_nm])} />
      <FrameResultTable title="Member end forces (local axes)" columns={["Member ID", "End", "N (N)", "V (N)", "M (N·m)"]}
        rows={Object.entries(result.member_forces).flatMap(([id, member]) => [
          [id, t("Start node"), member.start.n_n, member.start.v_n, member.start.m_nm],
          [id, t("End node"), member.end.n_n, member.end.v_n, member.end.m_nm],
        ])} />
      <FrameResultTable title="Member maxima" columns={["Member ID", ...MAX_RESULT_FIELDS.map(([name, unit]) => `${t(name)} (${unit})`)]}
        rows={Object.entries(result.member_forces).map(([id, member]) => [id, ...MAX_RESULT_FIELDS.map(([, , key]) => member[key])])} />
    </>
  );
}

const frameNumber = (value: number) => value.toLocaleString(locale(), {
  maximumSignificantDigits: 7, notation: value !== 0 && Math.abs(value) < 0.001 ? "scientific" : "standard",
});

function FrameResultTable({ title, columns, rows }: { title: string; columns: string[]; rows: (string | number)[][] }) {
  const { t } = useT();
  return (
    <div className="overflow-x-auto rounded border border-line">
      <table className="w-full text-left text-xs">
        <caption className="px-2 py-1 text-left font-medium">{t(title)}</caption>
        <thead className="bg-raised text-muted"><tr>
          {columns.map((label) => <th key={label} scope="col" className="px-2 py-1 font-medium">{t(label)}</th>)}
        </tr></thead>
        <tbody>{rows.map((row, i) => <tr key={i} className="border-t border-line">
          {row.map((cell, j) => <td key={j} className="px-2 py-1 font-mono">{typeof cell === "number" ? frameNumber(cell) : cell}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
  );
}
