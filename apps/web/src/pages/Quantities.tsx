import { useParams, useSearchParams } from "react-router";
import { download, type Quantities as Q_, type QuantityDelta } from "../api/client";
import { decisionLabel } from "./Gate";
import { useQuantities, useRevision, useRevisions } from "../api/queries";
import { btn, Empty, fmt, input, Panel, Q, RevisionNav } from "../ui";
import { useT } from "../i18n";

const GROUPS = ["class", "storey", "material", "classification", "property"] as const;
const SUSPECT_LABEL = { en: "suspect", ru: "сомнительно", kk: "күмәнді" };
const keyOf = (r: Pick<QuantityDelta, "group" | "qto" | "quantity" | "method">) =>
  JSON.stringify([r.group, r.qto, r.quantity, r.method]);

/** Grouped quantities, with changes in totals against an earlier revision. */
export function Quantities() {
  const revisionId = Number(useParams().revisionId);
  const [params, setParams] = useSearchParams();
  const by = params.get("by") ?? "class";
  const pset = params.get("pset") ?? "";
  const prop = params.get("prop") ?? "";
  const rev = useRevision(revisionId).data;
  const revs = useRevisions(rev?.model_id ?? 0).data;
  const earlier = revs?.filter((r) => rev && r.seq < rev.seq) ?? [];
  const prev = earlier.find((r) => String(r.id) === params.get("against")) ?? earlier.at(-1);
  const set = (key: string, value: string) => setParams({ ...Object.fromEntries(params), [key]: value });
  const canLoad = by !== "property" || Boolean(pset.trim() && prop.trim());
  const search = new URLSearchParams({ by });
  if (prev) search.set("against", String(prev.id));
  if (by === "property" && canLoad) {
    search.set("pset", pset);
    search.set("prop", prop);
  }
  const q = useQuantities(revisionId, search.toString(), canLoad);
  const { t } = useT();
  const exportUrl = `/revisions/${revisionId}/quantities/export?${search}`;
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
    <div className="mx-auto max-w-7xl space-y-4">
      <RevisionNav
        revisionId={revisionId}
        title={t("Quantities")}
        actions={
          <div className="flex flex-wrap items-center justify-end gap-3">
            {groupBy}
            {by === "property" && (
              <form
                key={JSON.stringify([pset, prop])}
                className="flex flex-wrap items-center gap-2 text-sm"
                onSubmit={(event) => {
                  event.preventDefault();
                  const fields = new FormData(event.currentTarget);
                  setParams({ ...Object.fromEntries(params), pset: String(fields.get("pset")), prop: String(fields.get("prop")) });
                }}
              >
                <label className="flex items-center gap-2">
                  {t("Property set")}
                  <input className={`${input} w-40`} name="pset" defaultValue={pset} required pattern=".*\S.*" />
                </label>
                <label className="flex items-center gap-2">
                  {t("Property name")}
                  <input className={`${input} w-40`} name="prop" defaultValue={prop} required pattern=".*\S.*" />
                </label>
                <button className={btn} type="submit">{t("Apply")}</button>
              </form>
            )}
            {earlier.length > 1 && (
              <label className="flex items-center gap-2 text-sm">
                {t("Compare with")}
                <select className={input} value={prev?.id} onChange={(e) => set("against", e.target.value)}>
                  {earlier.map((r) => (
                    <option key={r.id} value={r.id}>
                      r{r.seq}
                      {r.decision ? ` · ${decisionLabel(t, r.decision)}` : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button className={btn} disabled={!canLoad} onClick={() => download(`${exportUrl}&format=csv`)}>
              {t("Export CSV (Excel)")}
            </button>
            <button className={btn} disabled={!canLoad} onClick={() => download(`${exportUrl}&format=xlsx`)}>
              {t("Download XLSX")}
            </button>
          </div>
        }
      />
      <Panel>
        {canLoad ? (
          <Q q={q} empty={(d) => d.rows.length === 0 && t("No quantity sets (Qto_*) in this revision.")}>
            {(d: Q_) => <div className="max-h-[66dvh] overflow-auto"><QuantityTable data={d} prevSeq={prev?.seq} /></div>}
          </Q>
        ) : <Empty>{t("Enter a property set and property name to group quantities.")}</Empty>}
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
  const { t, lang } = useT();
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th>{t("Group")}</th>
          <th>{t("Quantity")}</th>
          <th>{t("Method")}</th>
          <th className="text-right">{t("Value")}</th>
          <th>{t("Unit")}</th>
          <th className="text-right">{t("Elements")}</th>
          <th className="text-right">{t("Missing")}</th>
          {prevSeq != null && <th className="text-right">{t("Δ vs r{n}", { n: prevSeq })}</th>}
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {data.rows.map((r) => {
          const d = deltas.get(keyOf(r));
          const change = d && d.old != null && d.new != null ? d.new - d.old : null;
          const value = fmt(r.total ?? r.min, 2);
          const display = r.total == null && r.min != null && r.max != null && r.min !== r.max
            ? `${value}–${fmt(r.max, 2)}`
            : value;
          return (
            <tr key={keyOf(r)}>
              <td>{r.group}</td>
              <td>
                {r.qto}.{r.quantity}
                {r.suspect && (
                  <span className="ml-2 rounded border border-line px-1 text-xs" title={r.suspect_reason ?? undefined}>
                    {SUSPECT_LABEL[lang]}
                  </span>
                )}
              </td>
              <td>
                {t(r.method)}
                {r.assumption && <div className="text-xs text-muted">{r.assumption}</div>}
              </td>
              <td className="text-right">{display}</td>
              <td>{r.unit ?? "—"}</td>
              <td className="text-right">{r.count}</td>
              <td className="text-right" title={r.missing.join(", ")}>
                {r.missing.length}
              </td>
              {prevSeq != null && (
                <td className="text-right">{r.total == null || d == null ? "—" : change == null ? (d.old == null ? t("new") : t("removed")) : `${change >= 0 ? "+" : "−"}${fmt(Math.abs(change), 2)}`}</td>
              )}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
