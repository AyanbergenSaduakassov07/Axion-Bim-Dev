import { useState, type FormEvent } from "react";
import { useParams } from "react-router";
import { postJson } from "../api/client";
import type { components } from "../api/schema";
import { locale, useT } from "../i18n";
import { btnPrimary, Empty, ErrorState, Panel, RevisionNav, Status } from "../ui";

const HEADER = "match,count_min,count_max,area_min_m2,area_max_m2\n";
type RoomResult = components["schemas"]["RoomResult"];

const formatValue = (value: number | null | undefined) =>
  value?.toLocaleString(locale(), { maximumSignificantDigits: 21 }) ?? "—";

function bounds(min: number | null | undefined, max: number | null | undefined) {
  if (min == null) return max == null ? "—" : `≤ ${formatValue(max)}`;
  return max == null ? `≥ ${formatValue(min)}` : `${formatValue(min)}–${formatValue(max)}`;
}

function RoomResults({ rows }: { rows: RoomResult[] }) {
  const { t } = useT();
  if (!rows.length) return <Empty>{t("The room programme has no rows.")}</Empty>;
  return (
    <div className="max-h-[66dvh] overflow-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">{t("Match")}</th>
            <th scope="col" className="text-right">{t("Count")}</th>
            <th scope="col" className="text-right">{t("Count bounds")}</th>
            <th scope="col" className="text-right">{t("Area (m²)")}</th>
            <th scope="col" className="text-right">{t("Area bounds (m²)")}</th>
            <th scope="col">{t("Status")}</th>
            <th scope="col" className="text-right">{t("Matched GlobalIds")}</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {rows.map((row, index) => (
            <tr key={index}>
              <td className="break-all">{row.match}</td>
              <td className="text-right">{formatValue(row.count)}</td>
              <td className="text-right">{bounds(row.count_min, row.count_max)}</td>
              <td className="text-right">{formatValue(row.area_m2)}</td>
              <td className="text-right">{bounds(row.area_min_m2, row.area_max_m2)}</td>
              <td className="whitespace-nowrap">
                <span className="inline-flex rounded border border-line px-1.5 py-0.5 text-xs">
                  <Status value={row.status} />
                </span>
              </td>
              <td className="text-right">{formatValue(row.global_ids.length)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RoomProgramme({ revisionId }: { revisionId: number }) {
  const { t } = useT();
  const [rows, setRows] = useState<RoomResult[] | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [isChecking, setIsChecking] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const csv = new FormData(event.currentTarget).get("programme_csv");
    setIsChecking(true);
    setError(null);
    setRows(null);
    try {
      setRows(await postJson<RoomResult[]>(`/revisions/${revisionId}/rooms`, { programme_csv: csv }));
    } catch (err) {
      setError(err instanceof Error ? err : new Error(t("Could not check the room programme.")));
    } finally {
      setIsChecking(false);
    }
  }

  return (
    <div className="space-y-4">
      <Panel>
        <form className="space-y-3" onSubmit={handleSubmit}>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Room programme CSV")}
            <textarea className="w-full rounded border border-line bg-bg p-2 font-mono text-sm text-fg"
              name="programme_csv" defaultValue={HEADER} rows={7} spellCheck={false} required disabled={isChecking} />
          </label>
          <button className={btnPrimary} type="submit" disabled={isChecking}>
            {isChecking ? t("Checking…") : t("Check")}
          </button>
          {error && <ErrorState error={error} />}
        </form>
      </Panel>
      {rows && <Panel><RoomResults rows={rows} /></Panel>}
    </div>
  );
}

export function Rooms() {
  const revisionId = Number(useParams().revisionId);
  const { t } = useT();
  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <RevisionNav revisionId={revisionId} title={t("Room programme")} />
      <RoomProgramme key={revisionId} revisionId={revisionId} />
    </div>
  );
}
