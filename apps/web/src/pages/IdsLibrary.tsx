import { FileCheck2, Pencil, Star, Trash2 } from "lucide-react";
import type { IdsEntry } from "../api/client";
import type { components } from "../api/schema";
import { useState } from "react";
import { useIdsDiff, useIdsLibrary, useIdsMutations, useSetStandards, useStandards, useStandardsPacks } from "../api/queries";
import { useT } from "../i18n";
import { btn, date, ErrorState, input, Panel, Q } from "../ui";
import { LoinPanel } from "./LoinPanel";

/** Project IDS library (D-34): the client's requirement files, kept once and offered on every upload. */
export function IdsLibrary({ projectId, canWrite }: { projectId: number; canWrite: boolean }) {
  const q = useIdsLibrary(projectId);
  const { add, setDefault, rename, remove } = useIdsMutations(projectId);
  const { t } = useT();
  return (
    <Panel
      title={t("Requirements (IDS)")}
      actions={
        <label className={btn}>
          {add.isPending ? t("Uploading…") : t("Add IDS file")}
          <input
            type="file"
            accept=".ids,.xml"
            className="sr-only"
            aria-label={t("Add IDS file")}
            disabled={add.isPending}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) add.mutate(f);
              e.target.value = "";
            }}
          />
        </label>
      }
    >
      {add.isError && <ErrorState error={add.error} />}
      <Q q={q} empty={(d) => d.length === 0 && t("No requirement files yet. Add the client's IDS once; every upload can then check against it.")}>
        {(rows: IdsEntry[]) => (
          <ul className="divide-y divide-line text-sm">
            {rows.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-1.5">
                <FileCheck2 size={14} aria-hidden className="shrink-0 text-muted" />
                <span className="min-w-0 flex-1 truncate font-medium" title={r.ids_hash}>{r.name}</span>
                <span className="shrink-0 text-xs text-muted">{date(r.created_at)}</span>
                <button
                  className={`${btn} shrink-0`}
                  aria-pressed={r.is_default}
                  disabled={setDefault.isPending}
                  onClick={() => setDefault.mutate({ id: r.id, is_default: !r.is_default })}
                >
                  <Star size={12} aria-hidden className={r.is_default ? "fill-accent text-accent" : ""} />
                  {r.is_default ? t("Default for uploads") : t("Make default")}
                </button>
                <button
                  className={`${btn} shrink-0`}
                  aria-label={t("Rename {name}", { name: r.name })}
                  title={t("Rename")}
                  onClick={() => {
                    const name = window.prompt(t("Rename"), r.name)?.trim();
                    if (name && name !== r.name) rename.mutate({ id: r.id, name });
                  }}
                >
                  <Pencil size={12} aria-hidden />
                </button>
                <button
                  className={`${btn} shrink-0`}
                  aria-label={t("Remove {name}", { name: r.name })}
                  title={t("Remove")}
                  onClick={() => {
                    if (window.confirm(t("Remove “{name}” from the library? Past audits keep their results.", { name: r.name }))) remove.mutate(r.id);
                  }}
                >
                  <Trash2 size={12} aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Q>
      <StandardsPicker projectId={projectId} canWrite={canWrite} />
      {(q.data?.length ?? 0) > 1 && <IdsCompare projectId={projectId} entries={q.data!} />}
    </Panel>
  );
}

/** EIR v1 -> v2: which specifications were added, removed or changed. Computed by the backend. */
function IdsCompare({ projectId, entries }: { projectId: number; entries: IdsEntry[] }) {
  const { t } = useT();
  const [base, setBase] = useState<number>();
  const [head, setHead] = useState<number>();
  const d = useIdsDiff(projectId, head, base).data;
  const pick = (label: string, value: number | undefined, set: (v: number | undefined) => void) => (
    <label className="flex items-center gap-2">
      {label}
      <select className={`${input} text-fg`} value={value ?? ""} onChange={(e) => set(e.target.value ? Number(e.target.value) : undefined)}>
        <option value="">—</option>
        {entries.map((e) => (
          <option key={e.id} value={e.id}>
            {e.name}
          </option>
        ))}
      </select>
    </label>
  );
  const list = (title: string, items: { key: string; name: string; parts?: string[] }[]) =>
    items.length > 0 && (
      <div>
        <div className="text-xs text-muted">{title}</div>
        <ul className="list-disc pl-5">
          {items.map((s) => (
            <li key={s.key}>
              {s.name}{" "}
              <span className="text-xs text-muted">
                {s.key !== s.name && s.key} {s.parts?.join(", ")}
              </span>
            </li>
          ))}
        </ul>
      </div>
    );
  return (
    <div className="space-y-2 border-t border-line px-3 py-2 text-sm" data-testid="ids-compare">
      <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
        {pick(t("Compare requirements: from"), base, setBase)}
        {pick(t("to"), head, setHead)}
      </div>
      {d && (
        <>
          {list(t("Added specifications"), d.added)}
          {list(t("Removed specifications"), d.removed)}
          {list(t("Changed specifications"), d.changed)}
          <p className="text-xs text-muted">{t("{n} specifications unchanged", { n: d.unchanged })}</p>
        </>
      )}
    </div>
  );
}

/** Standards pack selection (P23/S0-c): jurisdiction and object type; the revision's stage picks the packs. */
function StandardsPicker({ projectId, canWrite }: { projectId: number; canWrite: boolean }) {
  const { t } = useT();
  const catalog = useStandardsPacks().data ?? [];
  const sel = useStandards(projectId).data;
  const set = useSetStandards(projectId);
  const jurisdictions = [...new Set(catalog.map((p) => p.jurisdiction))];
  const types = (j: string | null | undefined) => [...new Set(catalog.filter((p) => p.jurisdiction === j).flatMap((p) => p.object_types))];
  const choose = (jurisdiction: string, object_type?: string) =>
    set.mutate(jurisdiction ? { jurisdiction, object_type: object_type ?? types(jurisdiction)[0] ?? null } : { jurisdiction: null, object_type: null });
  const disabled = !canWrite || !sel || set.isPending;
  const uses = {
    school: t("School"),
    preschool: t("Preschool"),
    healthcare: t("Healthcare"),
    residential: t("Residential"),
    public: t("Public building"),
    administrative: t("Administrative building"),
    multifunctional: t("Multifunctional building"),
  } satisfies Record<NonNullable<components["schemas"]["StandardsIn"]["building_use"]>, string>;
  const helpId = `building-use-help-${projectId}`;
  return (
    <div className="space-y-2 border-t border-line px-3 py-2 text-sm" data-testid="standards-picker">
      <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
        <label className="flex items-center gap-2">
          {t("Jurisdiction")}
          <select className={`${input} text-fg`} value={sel?.jurisdiction ?? ""} disabled={disabled} onChange={(e) => choose(e.target.value)}>
            <option value="">{t("Not selected")}</option>
            {jurisdictions.map((j) => (
              <option key={j} value={j}>{j}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          {t("Object type")}
          <select className={`${input} text-fg`} value={sel?.object_type ?? ""} disabled={disabled || !sel?.jurisdiction} onChange={(e) => choose(sel!.jurisdiction!, e.target.value)}>
            {types(sel?.jurisdiction).map((o) => (
              <option key={o} value={o}>{t(o === "building" ? "Building" : o)}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="space-y-1 text-xs text-muted">
        <label className="flex items-center gap-2">
          {t("Building use")}
          <select
            className={`${input} text-fg`}
            value={sel?.building_use ?? ""}
            disabled={disabled}
            aria-describedby={helpId}
            onChange={(e) => set.mutate({ building_use: (e.target.value as keyof typeof uses) || null })}
          >
            <option value="">{t("Not selected")}</option>
            {Object.entries(uses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <p id={helpId}>{t("Used if the model does not specify the building use (Pset_BuildingCommon.OccupancyType)")}</p>
      </div>
      {set.isError && <ErrorState error={set.error} />}
      {sel?.packs.map((p) => (
        <div key={p.id} className="space-y-1 text-xs">
          <p>
            <span className="font-medium">{p.id}@{p.version}</span>{" "}
            {p.draft && <span className="rounded bg-line px-1.5 py-0.5 text-muted" title={t("Not verified against the official text")}>{t("Draft")}</span>}
          </p>
          {p.loin && <LoinPanel packId={p.id} />}
        </div>
      ))}
      {sel?.jurisdiction && sel.packs.length === 0 && <p className="text-xs text-muted">{t("No pack matches this selection")}</p>}
    </div>
  );
}
