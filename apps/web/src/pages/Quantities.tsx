import { useParams, useSearchParams } from "react-router";
import { download, type Quantities as Q_, type QuantityDelta } from "../api/client";
import { decisionLabel } from "./Gate";
import { useQuantities, useRevision, useRevisions } from "../api/queries";
import { btn, fmt, input, num, Panel, Q, RevisionNav, row, table, thead } from "../ui";
import { useT } from "../i18n";

const GROUPS = ["class", "storey", "material", "classification"] as const;
const keyOf = (r: { group: string; qto: string; quantity: string }) => `${r.group}|${r.qto}|${r.quantity}`;

/** Grouped quantities, with changes in totals against an earlier revision. */
export function Quantities() {
  const revisionId = Number(useParams().revisionId);
  const [params, setParams] = useSearchParams();
  const by = params.get("by") ?? "class";
  const rev = useRevision(revisionId).data;
  const revs = useRevisions(rev?.model_id ?? 0).data;
  const earlier = revs?.filter((r) => rev && r.seq < rev.seq) ?? [];
  const prev = earlier.find((r) => String(r.id) === params.get("against")) ?? earlier.at(-1);
  const set = (key: string, value: string) => setParams({ ...Object.fromEntries(params), [key]: value });
  const q = useQuantities(revisionId, by, prev?.id);
  const { t } = useT();
  const groupBy = (
    <label className="flex items-center gap-2 text-sm">
      {t("Group by")}
      <select className={input} value={by} onChange={(e) => set("by", e.target.value)}>
        {GROUPS.map((g) => (
          <option key={g} value={g}>
            {t(g)}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <div className="mx-auto max-w-7xl space-y-3 [&_h1]:text-base">
      <RevisionNav
        revisionId={revisionId}
        title={t("Quantities")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {groupBy}
            {earlier.length > 1 && (
              <label className="flex items-center gap-2 text-sm">
                {t("Compare with")}
                <select className={`${input} font-mono text-muted`} value={prev?.id} onChange={(e) => set("against", e.target.value)}>
                  {earlier.map((r) => (
                    <option key={r.id} value={r.id}>
                      r{r.seq}
                      {r.decision ? ` · ${decisionLabel(t, r.decision)}` : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button className={btn} onClick={() => download(`/revisions/${revisionId}/quantities?by=${by}&format=csv${prev ? `&against=${prev.id}` : ""}`)}>
              {t("Export CSV (Excel)")}
            </button>
          </div>
        }
      />
      <Panel>
        <Q q={q} empty={(d) => d.rows.length === 0 && t("No quantity sets (Qto_*) in this revision.")}>
          {(d: Q_) => <div className="max-h-[65dvh] overflow-auto"><QuantityTable data={d} prevSeq={prev?.seq} /></div>}
        </Q>
      </Panel>
      <p className="text-xs text-muted">
        {t(
          "Method qto: values declared in the model's Qto_* property sets. Method geometry: volume measured from the element's 3D shape (shown after a geometry audit). Missing: elements of the group without that quantity.",
        )}
      </p>
    </div>
  );
}

function QuantityTable({ data, prevSeq }: { data: Q_; prevSeq?: number }) {
  const deltas = new Map<string, QuantityDelta>(data.delta.map((d) => [keyOf(d), d]));
  const { t } = useT();
  return (
    <table className={`${table} [&_td]:px-2 [&_th]:px-2`}>
      <thead className={thead}>
        <tr>
          <th className="py-1.5">{t("Group")}</th>
          <th>{t("Quantity")}</th>
          <th>{t("Method")}</th>
          <th className={num}>{t("Value")}</th>
          <th>{t("Unit")}</th>
          <th className={num}>{t("Elements")}</th>
          <th className={num}>{t("Missing")}</th>
          {prevSeq != null && <th className={num}>{t("Δ vs r{n}", { n: prevSeq })}</th>}
        </tr>
      </thead>
      <tbody>
        {data.rows.map((r) => {
          const d = deltas.get(keyOf(r));
          const change = d && d.old != null && d.new != null ? d.new - d.old : null;
          const value = fmt(r.total ?? r.min, 2);
          const display = r.total == null && r.min !== r.max ? `${value}–${fmt(r.max, 2)}` : value;
          return (
            <tr key={keyOf(r)} className={row}>
              <td className="py-1.5">{r.group}</td>
              <td className="font-mono text-xs">
                {r.qto}.{r.quantity}
              </td>
              <td className="text-muted">{t(r.method)}</td>
              <td className={`${num} whitespace-nowrap`}>{display}</td>
              <td className="font-mono text-xs text-muted">{r.unit ?? "—"}</td>
              <td className={num}>{r.count}</td>
              <td className={num} title={r.missing.join(", ")}>
                {r.missing.length}
              </td>
              {prevSeq != null && (
                <td className={`${num} whitespace-nowrap`}>{r.total == null || d == null ? "—" : change == null ? (d.old == null ? t("new") : t("removed")) : `${change >= 0 ? "+" : "−"}${fmt(Math.abs(change), 2)}`}</td>
              )}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
