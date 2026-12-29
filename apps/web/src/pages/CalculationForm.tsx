import { Paperclip, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import type { CalcStatus, Calculation, CalculationResult, Discipline } from "../api/client";
import { useCalculationMutations, useCan, useMe } from "../api/queries";
import { useT } from "../i18n";
import { useActiveViewer } from "../shell/activeViewer";
import { btn, btnPrimary, bytes, input, RoleNote } from "../ui";
import { NEXT_STATUS, parseGlobalIds, resultValue } from "./calcForm";

export const DISCIPLINES: Discipline[] = ["structural", "geotechnical", "mep", "civil", "other"];
const DISCIPLINE_LABEL: Record<Discipline, string> = {
  structural: "Structural", geotechnical: "Geotechnical", mep: "MEP", civil: "Civil", other: "Other",
};
export const disciplineLabel = (d: Discipline) => DISCIPLINE_LABEL[d];

type Row = { name: string; value: string; unit: string };
const toRow = (r: CalculationResult): Row => ({ name: r.name, value: String(r.value), unit: r.unit });
const label = "flex flex-col gap-1 text-xs text-muted";

/** Create or edit one register entry; files upload right after the entry is saved. */
export function CalculationForm({ projectId, calc, initialIds, onDone }: {
  projectId: number; calc: Calculation | null; initialIds: string[]; onDone: (saved: Calculation | null) => void;
}) {
  const { t } = useT();
  const m = useCalculationMutations(projectId);
  const { write } = useCan(projectId);
  const { selected } = useActiveViewer();
  const [title, setTitle] = useState(calc?.title ?? "");
  const [discipline, setDiscipline] = useState<Discipline>(calc?.discipline ?? "structural");
  const [method, setMethod] = useState(calc?.method ?? "");
  const [clause, setClause] = useState(calc?.clause ?? "");
  const [ids, setIds] = useState((calc?.element_global_ids ?? initialIds).join("\n"));
  const [rows, setRows] = useState<Row[]>(calc?.results_json?.map(toRow) ?? []);
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const busy = m.create.isPending || m.update.isPending || m.attach.isPending;

  const setRow = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const addSelected = () => selected && setIds(parseGlobalIds(`${ids}\n${selected}`).join("\n"));

  const save = async () => {
    setError(null);
    const body = {
      title: title.trim(), discipline, method: method.trim(), clause: clause.trim(),
      element_global_ids: parseGlobalIds(ids),
      results_json: rows.filter((r) => r.name.trim()).map((r) => ({ name: r.name.trim(), unit: r.unit.trim(), value: resultValue(r.value) })),
    };
    try {
      let saved = calc ? await m.update.mutateAsync({ id: calc.id, patch: body }) : await m.create.mutateAsync(body);
      for (const file of files) saved = await m.attach.mutateAsync({ id: saved.id, file });
      onDone(saved);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <form
      aria-label={calc ? t("Edit calculation") : t("New calculation")}
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      {!write && <RoleNote />}
      <fieldset disabled={!write} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={`${label} sm:col-span-2`}>
          {t("Title")}
          <input className={input} required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className={label}>
          {t("Discipline")}
          <select className={input} value={discipline} onChange={(e) => setDiscipline(e.target.value as Discipline)}>
            {DISCIPLINES.map((d) => <option key={d} value={d}>{t(disciplineLabel(d))}</option>)}
          </select>
        </label>
        <label className={label}>
          {t("Method / software")}
          <input className={input} required value={method} placeholder={t("e.g. Lira-SAPR 2024 frame model")} onChange={(e) => setMethod(e.target.value)} />
        </label>
        <label className={`${label} sm:col-span-2`}>
          {t("Clause")}
          <input className={input} value={clause} placeholder={t("e.g. SP RK EN 1992-1-1, 6.2.2")} onChange={(e) => setClause(e.target.value)} />
          <span>{t("Leave empty when the source is not in hand; it shows as source pending.")}</span>
        </label>
      </div>

      <fieldset className="space-y-1">
        <legend className="text-xs text-muted">{t("Key results")}</legend>
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1">
            <input aria-label={t("Result name")} className={`${input} min-w-0 flex-1`} value={r.name} placeholder={t("e.g. Utilisation")} onChange={(e) => setRow(i, { name: e.target.value })} />
            <input aria-label={t("Value")} className={`${input} w-24`} value={r.value} onChange={(e) => setRow(i, { value: e.target.value })} />
            <input aria-label={t("Unit")} className={`${input} w-20`} value={r.unit} placeholder="kN·m" onChange={(e) => setRow(i, { unit: e.target.value })} />
            <button type="button" aria-label={t("Remove result")} className={btn} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
              <Trash2 size={14} aria-hidden />
            </button>
          </div>
        ))}
        <button type="button" className={btn} onClick={() => setRows([...rows, { name: "", value: "", unit: "" }])}>
          <Plus size={14} aria-hidden /> {t("Add result")}
        </button>
      </fieldset>

      <label className={label}>
        {t("Element GlobalIds (one per line, or paste a list)")}
        <textarea className={`${input} h-20 py-1 font-mono text-xs`} value={ids} onChange={(e) => setIds(e.target.value)} />
      </label>
      {selected && (
        <button type="button" className={btn} onClick={addSelected}>
          <Plus size={14} aria-hidden /> {t("Add selected element")}
        </button>
      )}

      <div className="space-y-1">
        {calc?.files.map((f) => (
          <p key={f.id} className="flex items-center gap-1 text-xs"><Paperclip size={12} aria-hidden /> {f.filename} <span className="text-muted">{bytes(f.size_bytes)}</span></p>
        ))}
        <label className={label}>
          {t("Attach files (PDF, XLSX, CSV, model files; up to 50 MB each)")}
          <input type="file" multiple className="text-xs" onChange={(e) => setFiles([...(e.target.files ?? [])])} />
        </label>
      </div>
      </fieldset>

      {calc && calc.status !== "draft" && <p className="text-xs text-sev-medium">{t("Saving changes returns this calculation to draft.")}</p>}
      {error && <p role="alert" className="text-sm text-sev-critical">{error}</p>}
      <div className="flex gap-2">
        <button className={btnPrimary} disabled={!write || busy}>{calc ? t("Save changes") : t("Create calculation")}</button>
        <button type="button" className={btn} onClick={() => onDone(null)}>{t("Cancel")}</button>
      </div>
    </form>
  );
}

const STATUS_ACTION: Record<CalcStatus, string> = { draft: "", checked: "Mark checked", approved: "Approve" };

/** The one forward step the API allows; disabled with the reason when the viewer wrote the entry. */
export function ReviewButton({ projectId, calc }: { projectId: number; calc: Calculation }) {
  const { t } = useT();
  const me = useMe().data;
  const { update } = useCalculationMutations(projectId);
  const next = NEXT_STATUS[calc.status];
  if (!next) return null;
  const ownCheck = next === "checked" && me?.auth === "on" && me.id != null && me.id === calc.created_by;
  const reason = ownCheck ? t("You wrote this calculation; another engineer must check it.") : "";
  return (
    <span className="inline-flex flex-col gap-1">
      <button
        type="button"
        className={btn}
        disabled={ownCheck || update.isPending}
        aria-describedby={ownCheck ? `review-${calc.id}` : undefined}
        title={reason || undefined}
        onClick={() => update.mutate({ id: calc.id, patch: { status: next } })}
      >
        {t(STATUS_ACTION[next])}
      </button>
      {ownCheck && <span id={`review-${calc.id}`} className="text-xs text-muted">{reason}</span>}
      {update.error && <span role="alert" className="text-xs text-sev-critical">{update.error.message}</span>}
    </span>
  );
}
