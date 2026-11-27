import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import type { Predicate, QueryResult, RevisionSummary, VocabField, VocabPack } from "../api/client";
import { useProjectQuery, useRevision, useRevisions, useVocabPacks } from "../api/queries";
import { useT } from "../i18n";
import { btn, btnPrimary, Empty, ErrorState, input, Panel, Q, RevisionNav } from "../ui";
import { buildPredicate, packLabel, queryRefusal } from "./queryForm";

export function Query() {
  const revisionId = Number(useParams().revisionId);
  const revision = useRevision(revisionId);
  const { t } = useT();
  const [packRef, setPackRef] = useState("");
  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <RevisionNav revisionId={revisionId} title={t("Query")} />
      <Q q={revision}>{(r) => <QueryPanel key={r.id} revision={r} packRef={packRef} onPack={setPackRef} />}</Q>
    </div>
  );
}

function QueryPanel({ revision, packRef, onPack }: { revision: RevisionSummary; packRef: string; onPack: (ref: string) => void }) {
  const { t } = useT();
  const navigate = useNavigate();
  const packs = useVocabPacks();
  const revisions = useRevisions(revision.model_id);
  const pack = packs.data?.find((entry) => entry.ref === packRef) ?? packs.data?.[0];
  return (
    <Panel>
      <div className="mb-4 flex flex-wrap gap-4">
        <Q q={revisions} rows={1}>
          {(rows) => (
            <label className="flex items-center gap-2 text-sm">
              {t("Revision")}
              <select className={input} value={revision.id} onChange={(e) => navigate(`/revisions/${e.target.value}/query`)}>
                {rows.map((r) => <option key={r.id} value={r.id}>r{r.seq}</option>)}
              </select>
            </label>
          )}
        </Q>
        {pack && (
          <label className="flex min-w-0 flex-wrap items-center gap-2 text-sm">
            {t("Vocabulary pack")}
            <select className={`${input} max-w-full`} value={pack.ref} onChange={(e) => onPack(e.target.value)}>
              {packs.data?.map((p) => <option key={p.ref} value={p.ref}>{p.title} · {p.ref}</option>)}
            </select>
          </label>
        )}
      </div>
      <Q q={packs} empty={(rows) => rows.length === 0 && t("No vocabulary packs are available.")}>
        {() => pack && <PackQuery key={`${pack.ref}:${pack.digest}`} pack={pack} revision={revision} />}
      </Q>
    </Panel>
  );
}

function PackQuery({ pack, revision }: { pack: VocabPack; revision: RevisionSummary }) {
  const { lang, t } = useT();
  const [term, setTerm] = useState(pack.terms[0]?.id ?? "");
  if (!term) return <Empty>{t("This pack has no terms.")}</Empty>;
  return (
    <div className="space-y-4">
      <label className="flex items-center gap-2 text-sm">
        {t("Term")}
        <select className={input} value={term} onChange={(e) => setTerm(e.target.value)}>
          {pack.terms.map((entry) => <option key={entry.id} value={entry.id}>{packLabel(entry, lang)}</option>)}
        </select>
      </label>
      <QueryForm key={term} pack={pack} revision={revision} term={term} />
    </div>
  );
}

type Filter = { id: number; field: VocabField; op: Predicate["op"]; raw: string };
const listField = (field: VocabField) => field.path.kind === "material" || field.path.kind === "classification";
const newFilter = (id: number, field: VocabField): Filter => ({ id, field, op: listField(field) ? "contains" : "eq", raw: "" });
const PAGE_SIZE = 50;

function QueryForm({ pack, revision, term }: { pack: VocabPack; revision: RevisionSummary; term: string }) {
  const { t, lang } = useT();
  const [selected, setSelected] = useState<string[]>([]);
  const [filters, setFilters] = useState<Filter[]>([]);
  const nextFilterId = useRef(0);
  const query = useProjectQuery(revision.project_id);
  const fields = pack.fields.filter((field) => field.applies_to.includes(term));
  const refusal = queryRefusal(query.error);
  const sent = query.variables;

  const changeFilters = (next: Filter[]) => {
    setFilters(next);
    query.reset();
  };
  const run = () => query.mutate({
    pack: pack.ref, revision_id: revision.id, term, select: selected,
    where: filters.map(({ field, op, raw }) => buildPredicate(field, op, raw)),
    limit: PAGE_SIZE, offset: 0, allow_unverified: false,
  });
  const retry = sent && (refusal || query.data?.evidence.authoritative === false) ? (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={sent.allow_unverified} onChange={(e) => query.mutate({ ...sent, offset: 0, allow_unverified: e.target.checked })} />
      {t("Include unverified (non-authoritative)")}
    </label>
  ) : null;

  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); run(); }}>
        <fieldset disabled={query.isPending} className="space-y-3">
          {fields.length > 0 && (
            <fieldset>
              <legend className="mb-1 text-sm font-medium">{t("Select fields")}</legend>
              <div className="flex flex-wrap gap-x-4 gap-y-2">
                {fields.map((field) => (
                  <label key={field.id} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={selected.includes(field.id)} onChange={(e) => {
                      setSelected(e.target.checked ? [...selected, field.id] : selected.filter((id) => id !== field.id));
                      query.reset();
                    }} />
                    {packLabel(field, lang)}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {filters.map((filter) => (
            <FilterRow key={filter.id} filter={filter} fields={fields}
              onChange={(next) => changeFilters(filters.map((row) => row.id === filter.id ? next : row))}
              onRemove={() => changeFilters(filters.filter((row) => row.id !== filter.id))} />
          ))}
          <div className="flex gap-2">
            <button className={btnPrimary} type="submit">{t("Run query")}</button>
            {fields[0] && <button className={btn} type="button" onClick={() => {
              const first = fields.find((field) => field.id === "name") ?? fields[0];
              changeFilters([...filters, newFilter(nextFilterId.current++, first)]);
            }}>{t("Add filter")}</button>}
          </div>
        </fieldset>
      </form>
      {query.isPending && <p role="status" className="text-sm text-muted">{t("Loading")}</p>}
      {refusal ? (
        <div className="space-y-2">
          <p role="alert" className="text-sm">{t("Mapping not verified")} · <code>{refusal.join(", ")}</code></p>
          {retry}
        </div>
      ) : query.error && <ErrorState error={query.error} />}
      {query.data && sent && (
        <>
          <QueryResults result={query.data} fields={fields} selected={sent.select ?? []} />
          {(sent.offset > 0 || query.data.has_more) && (
            <div className="flex gap-2">
              <button className={btn} disabled={sent.offset === 0} onClick={() => query.mutate({ ...sent, offset: sent.offset - sent.limit })}>{t("Previous page")}</button>
              <button className={btn} disabled={!query.data.has_more} onClick={() => query.mutate({ ...sent, offset: sent.offset + sent.limit })}>{t("Next page")}</button>
            </div>
          )}
          {retry}
        </>
      )}
    </div>
  );
}

const OP_LABELS: Record<Predicate["op"], string> = {
  eq: "Equals", ne: "Does not equal", lt: "Less than", le: "At most", gt: "Greater than", ge: "At least",
  contains: "Contains", missing: "Missing", present: "Present",
};

function FilterRow({ filter, fields, onChange, onRemove }: {
  filter: Filter; fields: VocabField[]; onChange: (filter: Filter) => void; onRemove: () => void;
}) {
  const { t, lang } = useT();
  const { field, op, raw } = filter;
  const list = listField(field);
  const ops: Predicate["op"][] = list ? ["contains"] : ["eq", "ne"];
  if (field.value_type === "number") ops.push("lt", "le", "gt", "ge");
  if (field.value_type === "string" && !list) ops.push("contains");
  ops.push("missing", "present");
  return (
    <div className="flex flex-wrap items-end gap-2 text-sm">
      <label className="grid gap-1">
        {t("Field")}
        <select className={input} value={field.id} onChange={(e) => {
          const next = fields.find((entry) => entry.id === e.target.value);
          if (next) onChange(newFilter(filter.id, next));
        }}>
          {fields.map((entry) => <option key={entry.id} value={entry.id}>{packLabel(entry, lang)}</option>)}
        </select>
      </label>
      <label className="grid gap-1">
        {t("Operator")}
        <select className={input} value={op} onChange={(e) => onChange({ ...filter, op: e.target.value as Predicate["op"] })}>
          {ops.map((operator) => <option key={operator} value={operator}>{t(OP_LABELS[operator])}</option>)}
        </select>
      </label>
      {op !== "missing" && op !== "present" && (
        <label className="grid gap-1">
          {t("Value")}
          {field.value_type === "boolean" ? (
            <select className={input} required value={raw} onChange={(e) => onChange({ ...filter, raw: e.target.value })}>
              <option value="">—</option>
              <option value="true">{t("Yes")}</option>
              <option value="false">{t("No")}</option>
            </select>
          ) : (
            <input className={input} type={field.value_type === "number" ? "number" : "text"} step="any"
              required={field.value_type === "number"} value={raw} onChange={(e) => onChange({ ...filter, raw: e.target.value })} />
          )}
        </label>
      )}
      <button className={btn} type="button" onClick={onRemove}>{t("Remove filter")}</button>
    </div>
  );
}

function QueryResults({ result, fields, selected }: { result: QueryResult; fields: VocabField[]; selected: string[] }) {
  const { t, lang } = useT();
  const label = (id: string) => packLabel(fields.find((field) => field.id === id) ?? { id, labels: {} }, lang);
  const evidence = result.evidence;
  return (
    <>
      <p aria-live="polite" className="text-sm text-muted">{t("{n} matching elements", { n: result.total })}</p>
      {result.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm [&_td]:p-2 [&_th]:p-2">
            <thead><tr>
              {!selected.includes("name") && <th scope="col">{t("Name")}</th>}
              <th scope="col">GlobalId</th>
              {selected.map((id) => <th key={id} scope="col">{label(id)}</th>)}
            </tr></thead>
            <tbody>
              {result.items.map((item, i) => <tr key={`${item.global_id}:${i}`} className="border-t border-line">
                {!selected.includes("name") && <td>{item.name ?? "—"}</td>}
                <td><code>{item.global_id}</code></td>
                {selected.map((id) => {
                  const value = item.values[id];
                  return <td key={id}>{Array.isArray(value) ? value.join(", ") : typeof value === "boolean" ? t(value ? "Yes" : "No") : value ?? "—"}</td>;
                })}
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
      <section aria-label={t("Evidence")} className="space-y-2 rounded border border-line p-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">{t("Evidence")}</h2>
          <span className={`rounded-full border px-2 py-0.5 text-xs ${evidence.authoritative ? "border-line text-muted" : "border-sev-warning text-sev-warning"}`}>
            {t(evidence.authoritative ? "Authoritative" : "Non-authoritative")}
          </span>
        </div>
        <dl className="grid gap-2 sm:grid-cols-[auto_1fr]">
          <dt>{t("Vocabulary pack")}</dt><dd><code>{evidence.pack_ref}</code> · <code title={evidence.pack_digest}>{evidence.pack_digest.slice(0, 12)}</code></dd>
          <dt>{t("Revision")}</dt><dd><code>#{evidence.revision_id}</code></dd>
          <dt>{t("IFC paths")}</dt>
          <dd>{Object.entries(evidence.paths).map(([id, path]) => (
            <div key={id}>{label(id)} · <code>{[path.pset ?? path.qto ?? path.system, path.name].filter(Boolean).join(".") || path.kind}</code></div>
          ))}{Object.keys(evidence.paths).length === 0 && "—"}</dd>
          <dt>{t("Unverified mappings")}</dt><dd><code>{evidence.unverified.join(", ") || "—"}</code></dd>
        </dl>
      </section>
    </>
  );
}
