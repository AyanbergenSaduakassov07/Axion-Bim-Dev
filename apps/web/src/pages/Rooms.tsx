import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { useParams } from "react-router";
import { postForm, postJson } from "../api/client";
import type { components } from "../api/schema";
import { locale, useT } from "../i18n";
import { btnPrimary, Empty, ErrorState, Panel, RevisionNav, Status } from "../ui";

const HEADER = "match,count_min,count_max,area_min_m2,area_max_m2\n";
type RoomResult = components["schemas"]["RoomResult"];
type ScheduleResult = components["schemas"]["ScheduleResult"];
type ScheduleKind = components["schemas"]["ScheduleIn"]["kind"];
const SCHEDULE_HEADER: Record<ScheduleKind, string> = {
  rooms: "number,name,area_m2\n",
  openings: "mark,count\n",
  quantities: "ifc_class,type,unit,quantity\n",
};
const MAX_SCHEDULE_TEXT_BYTES = 256 * 1024;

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

function useIssueLabel() {
  const { t } = useT();
  const labels: Record<ScheduleResult["issue"], string> = {
    match: t("Matches"),
    missing_in_model: t("Missing in model"),
    missing_in_schedule: t("Missing in schedule"),
    duplicate: t("Duplicate"),
    name_differs: t("Name differs"),
    area_differs: t("Area differs"),
    area_unknown: t("Area not in model"),
    area_missing_in_schedule: t("Area not in schedule"),
    count_differs: t("Count differs"),
    count_missing_in_schedule: t("Count not in schedule"),
    quantity_differs: t("Quantity differs"),
    quantity_partial: t("Quantity missing for some elements"),
    quantity_unknown: t("Quantity not in model"),
  };
  return (issue: ScheduleResult["issue"]) => labels[issue];
}

function ScheduleResults({ rows }: { rows: ScheduleResult[] }) {
  const { t } = useT();
  const label = useIssueLabel();
  if (!rows.length) return <Empty>{t("The schedule and the model are both empty.")}</Empty>;
  return (
    <div className="max-h-[66dvh] overflow-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">{t("Schedule key")}</th>
            <th scope="col">{t("Result")}</th>
            <th scope="col" className="text-right">{t("In schedule")}</th>
            <th scope="col" className="text-right">{t("In model")}</th>
            <th scope="col">{t("Status")}</th>
            <th scope="col" className="text-right">{t("Matched GlobalIds")}</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {rows.map((row, index) => (
            <tr key={index}>
              <td className="break-all">{row.key}</td>
              <td>{label(row.issue)}</td>
              <td className="text-right">{row.expected ?? "—"}</td>
              <td className="text-right">{row.actual ?? "—"}</td>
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

function ScheduleCheck({ revisionId }: { revisionId: number }) {
  const { t } = useT();
  const [kind, setKind] = useState<ScheduleKind>("rooms");
  const [text, setText] = useState(SCHEDULE_HEADER.rooms);
  const [rows, setRows] = useState<ScheduleResult[] | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [isChecking, setIsChecking] = useState(false);
  const [isReading, setIsReading] = useState(false);
  const [upload, setUpload] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const isBusy = isChecking || isReading;

  function changeKind(next: ScheduleKind) {
    if (text === SCHEDULE_HEADER[kind]) setText(SCHEDULE_HEADER[next]);
    setKind(next);
    setRows(null);
    setError(null);
  }

  async function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    setRows(null);
    setError(null);
    if (/\.(xlsx|pdf)$/i.test(file.name)) {
      setUpload(file);
      return;
    }
    setUpload(null);
    setIsReading(true);
    try {
      if (file.size <= 2 * MAX_SCHEDULE_TEXT_BYTES + 2) {
        const buffer = await file.arrayBuffer();
        const bom = buffer.byteLength >= 2 ? new DataView(buffer).getUint16(0) : 0;
        const encoding = bom === 0xfffe ? "utf-16le" : bom === 0xfeff ? "utf-16be" : "utf-8";
        const decoded = new TextDecoder(encoding, { fatal: true }).decode(buffer);
        if (new TextEncoder().encode(decoded).byteLength <= MAX_SCHEDULE_TEXT_BYTES) {
          setText(decoded);
          return;
        }
      }
      setError(new Error(t("Schedule text exceeds 256 KiB.")));
    } catch {
      setError(new Error(t("Could not read the schedule file.")));
    } finally {
      input.value = "";
      setIsReading(false);
    }
  }

  function clearFile() {
    if (fileInput.current) fileInput.current.value = "";
    setUpload(null);
    setRows(null);
    setError(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsChecking(true);
    setError(null);
    setRows(null);
    try {
      const url = `/revisions/${revisionId}/schedule-check`;
      if (upload) {
        const format = /\.pdf$/i.test(upload.name) ? "pdf" : "xlsx";
        const form = new FormData();
        form.set("kind", kind);
        form.set("file", upload);
        setRows(await postForm<ScheduleResult[]>(`${url}/${format}`, form));
      } else {
        setRows(await postJson<ScheduleResult[]>(url, { kind, schedule_csv: text }));
      }
    } catch (err) {
      setError(err instanceof Error ? err : new Error(t("Could not check the schedule.")));
    } finally {
      setIsChecking(false);
    }
  }

  return (
    <div className="space-y-4">
      <Panel>
        <form className="space-y-3" onSubmit={handleSubmit}>
          <h2 className="text-sm font-medium">{t("Cross-check with drawing schedules")}</h2>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Schedule")}
            <select className="w-fit rounded border border-line bg-bg p-1 text-sm text-fg" value={kind}
              onChange={(e) => changeKind(e.target.value as ScheduleKind)} disabled={isBusy}>
              <option value="rooms">{t("Room schedule (number, name, area)")}</option>
              <option value="openings">{t("Door and window schedule (mark, count)")}</option>
              <option value="quantities">{t("Quantity schedule (IFC class, type, unit, quantity)")}</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted">
            {t("Schedule file (.csv, .txt, .tsv, .xlsx, .pdf)")}
            <input ref={fileInput} className="w-fit max-w-full text-sm text-fg" type="file"
              accept=".csv,.txt,.tsv,.xlsx,.pdf" onChange={handleFile} disabled={isBusy} />
          </label>
          {upload ? (
            <button type="button" className="block text-sm underline" onClick={clearFile} disabled={isBusy}>
              {t("Clear schedule file")}
            </button>
          ) : (
            <label className="flex flex-col gap-1 text-xs text-muted">
              {t("Schedule text")}
              <textarea className="w-full rounded border border-line bg-bg p-2 font-mono text-sm text-fg"
                value={text} onChange={(e) => setText(e.target.value)} rows={7} spellCheck={false} required
                disabled={isBusy} />
            </label>
          )}
          <button className={btnPrimary} type="submit" disabled={isBusy}>
            {isChecking ? t("Checking…") : t("Check")}
          </button>
          {error && <ErrorState error={error} />}
        </form>
      </Panel>
      {rows && <Panel><ScheduleResults rows={rows} /></Panel>}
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
      <ScheduleCheck key={`s${revisionId}`} revisionId={revisionId} />
    </div>
  );
}
