import { useState, type FormEvent } from "react";
import { postJson } from "../api/client";
import type { components } from "../api/schema";
import { useT } from "../i18n";
import { btnPrimary, Empty, ErrorState, Panel, Status } from "../ui";

type PlanResult = components["schemas"]["PlanResult"];

function PlanResults({ rows }: { rows: PlanResult[] }) {
  const { t } = useT();
  const labels: Record<PlanResult["issue"], string> = {
    delivered: t("Delivered"),
    missing: t("Missing container"),
    suitability_unmet: t("Suitability requirement unmet"),
    no_suitability: t("No suitability code"),
    unplanned: t("Unplanned container"),
    duplicate: t("Duplicate"),
  };
  if (!rows.length) return <Empty>{t("The plan and project have no containers.")}</Empty>;
  return (
    <div className="max-h-[66dvh] overflow-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">{t("Container")}</th>
            <th scope="col">{t("Result")}</th>
            <th scope="col">{t("Planned suitability")}</th>
            <th scope="col">{t("Latest suitability")}</th>
            <th scope="col">{t("Status")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              <td className="break-all">{row.container}</td>
              <td>{labels[row.issue]}</td>
              <td>{row.expected ?? "—"}</td>
              <td>{row.actual ?? "—"}</td>
              <td className="whitespace-nowrap"><Status value={row.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DeliveryPlanCheck({ projectId }: { projectId: number }) {
  const { t } = useT();
  const [text, setText] = useState("container,suitability,due_stage\n");
  const [order, setOrder] = useState("");
  const [rows, setRows] = useState<PlanResult[] | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [isChecking, setIsChecking] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsChecking(true);
    setRows(null);
    setError(null);
    try {
      setRows(await postJson<PlanResult[]>(`/projects/${projectId}/delivery-plan-check`, {
        plan_csv: text,
        suitability_order: order.split(",").map((code) => code.trim()).filter(Boolean),
      }));
    } catch (err) {
      setError(err instanceof Error ? err : new Error(t("Could not check the delivery plan.")));
    } finally {
      setIsChecking(false);
    }
  }

  return (
    <div className="space-y-4">
      <Panel title={t("Information delivery plan check")}>
        <form className="space-y-3" onSubmit={handleSubmit}>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("TIDP/MIDP CSV")}
            <textarea className="w-full rounded border border-line bg-bg p-2 font-mono text-sm text-fg"
              value={text} onChange={(event) => setText(event.target.value)} rows={7} spellCheck={false}
              required disabled={isChecking} />
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Suitability order from the BEP (optional, lowest first)")}
            <input className="w-full rounded border border-line bg-bg p-2 font-mono text-sm text-fg"
              value={order} onChange={(event) => setOrder(event.target.value)} placeholder="S1, S2, S3, S4"
              spellCheck={false} disabled={isChecking} />
          </label>
          <button className={btnPrimary} type="submit" disabled={isChecking}>
            {isChecking ? t("Checking…") : t("Check")}
          </button>
          {error && <ErrorState error={error} />}
        </form>
      </Panel>
      {rows && <Panel><PlanResults rows={rows} /></Panel>}
    </div>
  );
}
