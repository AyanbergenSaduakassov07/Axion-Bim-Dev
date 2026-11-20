import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { postJson } from "../api/client";
import { useT } from "../i18n";
import { btnPrimary, ErrorState, input } from "../ui";
import { JobStatus } from "./Upload";

const FIELDS = [
  ["length_m", 2, 100, 8],
  ["width_m", 2, 100, 6],
  ["wall_height_m", 2, 10, 3],
  ["wall_thickness_m", 0.05, 1, 0.2],
  ["slab_thickness_m", 0.05, 1, 0.15],
] as const;

type Brief = { name: string } & Record<(typeof FIELDS)[number][0], number>;

/** Typed brief → generated one-storey concept IFC (P19/R7). The server validates again. */
export function ConceptForm({ projectId, onCreated }: { projectId: number; onCreated: (modelId: number) => void }) {
  const { t } = useT();
  const labels = {
    length_m: t("Length, m"),
    width_m: t("Width, m"),
    wall_height_m: t("Wall height, m"),
    wall_thickness_m: t("Wall thickness, m"),
    slab_thickness_m: t("Slab thickness, m"),
  };
  const qc = useQueryClient();
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries([["name", ""], ...FIELDS.map(([k, , , d]) => [k, String(d)])]),
  );
  const m = useMutation({
    mutationFn: (brief: Brief) => postJson<{ model_id: number; job_id: number }>(`/projects/${projectId}/concept-models`, brief),
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ["models", projectId] });
      onCreated(out.model_id);
    },
  });
  const submit = (e: { preventDefault(): void }) => {
    e.preventDefault();
    const brief = { name: values.name.trim(), ...Object.fromEntries(FIELDS.map(([k]) => [k, Number(values[k])])) } as Brief;
    m.mutate(brief);
  };
  return (
    <form onSubmit={submit} className="space-y-3" aria-label={t("New concept model")}>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs text-muted">
          {t("Concept name")}
          <input className={`${input} w-48`} required maxLength={80} value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} />
        </label>
        {FIELDS.map(([k, min, max]) => (
          <label key={k} className="flex flex-col gap-1 text-xs text-muted">
            {labels[k]}
            <input className={`${input} w-24`} type="number" required min={min} max={max} step="any" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />
          </label>
        ))}
        <button className={btnPrimary} disabled={!values.name.trim() || m.isPending}>
          <Plus size={14} aria-hidden /> {t("Generate concept model")}
        </button>
      </div>
      {/* shortcut: mirrors axiom.concept.ASSUMPTIONS by hand; serve them from the API if they start changing */}
      <ul className="list-disc pl-5 text-xs text-muted">
        <li>{t("One storey with a rectangular footprint.")}</li>
        <li>{t("No openings or roof.")}</li>
        <li>{t("Material not specified.")}</li>
        <li>{t("Slab sits below floor level (top of slab at 0.0 m).")}</li>
        <li>{t("Concept only — not for construction. It cannot receive a delivery certificate.")}</li>
      </ul>
      {m.isError && <ErrorState error={m.error} />}
      {m.data && <JobStatus jobId={m.data.job_id} modelId={m.data.model_id} />}
    </form>
  );
}
