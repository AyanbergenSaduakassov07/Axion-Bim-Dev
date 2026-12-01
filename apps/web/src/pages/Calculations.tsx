import { Info, Plus } from "lucide-react";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";
import type { CalcStatus, Calculation, Discipline } from "../api/client";
import { useCalculations } from "../api/queries";
import { useT } from "../i18n";
import { btnPrimary, date, input, Panel, Q } from "../ui";
import { CalculationForm, DISCIPLINES, disciplineLabel, ReviewButton } from "./CalculationForm";

const STATUSES: CalcStatus[] = ["draft", "checked", "approved"];
const STATUS_LABEL: Record<CalcStatus, string> = { draft: "Draft", checked: "Checked", approved: "Approved" };
const STATUS_TONE: Record<CalcStatus, string> = { draft: "text-muted", checked: "text-sev-low", approved: "text-ok" };

/** Per-project register of engineer calculations (P24 C1). `?element=<GlobalId>` opens a new entry linked to it. */
export function Calculations() {
  const projectId = Number(useParams().projectId);
  const [params, setParams] = useSearchParams();
  const linked = params.get("element");
  const q = useCalculations(projectId);
  const { t } = useT();
  const [discipline, setDiscipline] = useState<Discipline | "">("");
  const [status, setStatus] = useState<CalcStatus | "">("");
  const [editing, setEditing] = useState<number | "new" | null>(linked ? "new" : null);

  const close = () => {
    setEditing(null);
    if (linked) setParams({}, { replace: true });
  };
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
        <button className={btnPrimary} onClick={() => setEditing("new")}>
          <Plus size={14} aria-hidden /> {t("New calculation")}
        </button>
      </div>
      <p role="note" className="flex items-center gap-2 rounded border border-line bg-raised px-3 py-1.5 text-xs">
        <Info size={14} className="shrink-0 text-accent" aria-hidden />
        {t("Calculations are a register. They never change the gate, the score or the findings.")}
      </p>

      {editing != null && (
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
                      <td className="px-2 py-1"><ReviewButton projectId={projectId} calc={c} /></td>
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
    </div>
  );
}
