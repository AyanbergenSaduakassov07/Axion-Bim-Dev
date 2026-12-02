import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { putJson, type Model, type RequiredSections, type SectionCode } from "../api/client";
import { useT } from "../i18n";
import { btn, ErrorState, input, Panel } from "../ui";

export function SectionSelect({ codes, value, onChange, disabled }: {
  codes: SectionCode[];
  value: SectionCode | null;
  onChange: (section: SectionCode | null) => void;
  disabled?: boolean;
}) {
  const { t } = useT();
  return (
    <label className="flex items-center gap-2 text-xs text-muted">
      {t("Project section")}
      <select
        className={`${input} text-fg`}
        value={value ?? ""}
        disabled={disabled || codes.length === 0}
        onChange={(event) => onChange(codes.find((code) => code === event.target.value) ?? null)}
      >
        <option value="">{t("No section")}</option>
        {codes.map((code) => <option key={code} value={code}>{code}</option>)}
      </select>
    </label>
  );
}

export function ModelSectionForm({ model, codes }: { model: Model; codes: SectionCode[] }) {
  const { t } = useT();
  const qc = useQueryClient();
  const [draft, setDraft] = useState<SectionCode | null | undefined>();
  const section = draft === undefined ? model.section : draft;
  const save = useMutation({
    mutationFn: () => putJson<Model>(`/models/${model.id}/section`, { section }),
    onSuccess: async (updated) => {
      qc.setQueryData<Model[]>(["models", model.project_id], (models) =>
        models?.map((item) => item.id === updated.id ? updated : item));
      setDraft(undefined);
      await qc.invalidateQueries({ queryKey: ["gate", "coordination", model.project_id] });
    },
  });
  return (
    <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <div className="flex flex-wrap items-center gap-2">
        <SectionSelect codes={codes} value={section} onChange={setDraft} disabled={save.isPending} />
        <button className={btn} disabled={section === model.section || save.isPending}>{t("Save")}</button>
      </div>
      {save.isError && <ErrorState error={save.error} />}
    </form>
  );
}

export function RequiredSectionsPanel({ projectId, settings, canWrite }: {
  projectId: number;
  settings: RequiredSections;
  canWrite: boolean;
}) {
  const { t } = useT();
  const qc = useQueryClient();
  const [draft, setDraft] = useState<SectionCode[] | null>(null);
  const selected = draft ?? settings.required_sections;
  const save = useMutation({
    mutationFn: () => putJson<RequiredSections>(`/projects/${projectId}/required-sections`, { required_sections: selected }),
    onSuccess: async (updated) => {
      qc.setQueryData(["required-sections", projectId], updated);
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["gate", "coordination", projectId] });
    },
  });
  const changed = selected.length !== settings.required_sections.length
    || selected.some((code) => !settings.required_sections.includes(code));
  return (
    <Panel title={t("Required project sections")}>
      <p className="px-3 py-2 text-sm">{settings.required_sections.join(", ") || t("No required sections configured")}</p>
      {canWrite && (
        <details className="border-t border-line px-3 py-2 text-sm">
          <summary className="cursor-pointer">{t("Choose required sections from the project's EIR")}</summary>
          <form className="space-y-2 pt-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
            <fieldset className="grid max-h-44 grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-6" disabled={save.isPending}>
              <legend className="sr-only">{t("Required project sections")}</legend>
              {settings.available_sections.map((code) => (
                <label key={code} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={selected.includes(code)}
                    onChange={(event) => setDraft(event.target.checked ? [...selected, code] : selected.filter((item) => item !== code))}
                  />
                  {code}
                </label>
              ))}
            </fieldset>
            <button className={btn} disabled={!changed || save.isPending}>{t("Save")}</button>
            {save.isError && <ErrorState error={save.error} />}
          </form>
        </details>
      )}
    </Panel>
  );
}
