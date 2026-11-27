import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, Plus, Sparkles } from "lucide-react";
import { useId, useState } from "react";
import { ApiError, postJson } from "../api/client";
import { useCopilotStatus } from "../api/queries";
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
type Field = keyof Brief;
/** POST /projects/{id}/concept-brief-drafts (R7 slice 2): drafts fields for the user to review and submit. */
type BriefDraft = {
  brief: Brief;
  source: Partial<Record<Field, "prompt" | "default">>;
  errors: Partial<Record<Field, string>>;
  unsupported: string[];
  model: string;
};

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
  const [draft, setDraft] = useState<BriefDraft>();
  const draftedLocally = draft?.model === "local parser";
  const hasDraftWarnings = draft && (draft.unsupported.length > 0 || Object.keys(draft.errors).length > 0);
  const applyDraft = (d: BriefDraft) => {
    setDraft(d);
    setValues(Object.fromEntries(Object.entries(d.brief).map(([k, v]) => [k, String(v)])));
  };
  // a mark describes the drafted value only; editing the field removes it
  const mark = (k: Field) => {
    if (!draft || values[k] !== String(draft.brief[k])) return null;
    const src = draft.source[k];
    return src === "prompt" ? t("from your text") : src === "default" ? t("default") : null;
  };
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
      <DraftFromText projectId={projectId} onDraft={applyDraft} />
      {(draftedLocally || hasDraftWarnings) && (
        <div role="status">
          {draftedLocally && <p className="text-xs text-muted">{t("Read on this server (no model used).")}</p>}
          {hasDraftWarnings && (
            <ul className="list-disc pl-5 text-xs text-sev-high">
              {draft.unsupported.map((u) => <li key={u}>{t("Not supported in a concept model: {item}", { item: u })}</li>)}
              {Object.entries(draft.errors).map(([k, msg]) => <li key={k}>{t("{field}: {message}; default kept.", { field: k === "name" ? t("Concept name") : labels[k as keyof typeof labels], message: msg })}</li>)}
            </ul>
          )}
        </div>
      )}
      <fieldset className="rounded-md border border-line">
        <legend className="ml-2 px-1 font-mono text-[11px] uppercase tracking-[0.08em] text-muted">{t("Concept brief")}</legend>
        <div className="grid gap-px bg-line sm:grid-cols-2 xl:grid-cols-3">
          <label className="flex items-center justify-between gap-3 bg-panel px-3 py-1.5 text-xs text-muted">
            <span>{t("Concept name")} <Mark text={mark("name")} /></span>
            <input className={`${input} w-40`} required maxLength={80} value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} />
          </label>
          {FIELDS.map(([k, min, max]) => (
            <label key={k} className="flex items-center justify-between gap-3 bg-panel px-3 py-1.5 text-xs text-muted">
              <span>{labels[k]} <Mark text={mark(k)} /></span>
              <input className={`${input} w-24 text-right font-mono`} type="number" required min={min} max={max} step="any" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex justify-end">
        <button className={btnPrimary} disabled={!values.name.trim() || m.isPending}>
          <Plus size={14} aria-hidden /> {t("Generate concept model")}
        </button>
      </div>
      {/* shortcut: mirrors axiom.concept.ASSUMPTIONS by hand; serve them from the API if they start changing */}
      <ul className="grid list-disc gap-x-6 pl-5 text-xs text-muted sm:grid-cols-2">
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

const Mark = ({ text }: { text: string | null }) => (text ? <span className="text-[10px] uppercase tracking-wide text-accent">· {text}</span> : null);

function DraftFromText({ projectId, onDraft }: { projectId: number; onDraft: (d: BriefDraft) => void }) {
  const { t } = useT();
  const hintId = useId();
  const status = useCopilotStatus().data;
  const showConsent = status?.available === true && status.egress_enabled === true;
  const [prompt, setPrompt] = useState("");
  const [consent, setConsent] = useState(false);
  const m = useMutation({
    mutationFn: () => postJson<BriefDraft>(`/projects/${projectId}/concept-brief-drafts`, {
      prompt: prompt.trim(),
      consent: showConsent && consent,
    }),
    onSuccess: onDraft,
  });
  const needsDimensions = !showConsent && m.error instanceof ApiError &&
    ((m.error.status === 403 && m.error.code === "copilot_forbidden") ||
      (m.error.status === 503 && m.error.code === "copilot_unavailable"));
  const send = () => prompt.trim() && !m.isPending && m.mutate();
  return (
    <div className="space-y-1.5">
      <div data-composer className="rounded-2xl border border-line bg-panel shadow-sm transition-colors hover:border-muted focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/25">
        <label className="block">
          <span className="sr-only">{t("Describe the concept")}</span>
          <textarea
            className="block max-h-48 min-h-16 w-full resize-y rounded-t-2xl bg-transparent px-4 pt-3 text-[15px] text-fg placeholder:text-muted focus:outline-none"
            rows={2}
            maxLength={500}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
                e.preventDefault(); // Enter drafts, Shift+Enter adds a line, as in chat apps
                send();
              }
            }}
            placeholder={t("e.g. a 12 by 8 m single-storey pavilion with 3.5 m walls")}
            aria-describedby={hintId}
          />
        </label>
        <div className="flex items-center gap-3 px-3 pb-2.5 pt-1">
          {showConsent && (
            <label className="flex items-center gap-2 text-xs text-muted">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              {t("Allow sending this text (no project data) to {model}.", { model: status.model })}
            </label>
          )}
          <span className="ml-auto font-mono text-[11px] text-muted">{prompt.length}/500</span>
          <button type="button" className={`${btnPrimary} rounded-full`} disabled={!prompt.trim() || m.isPending} onClick={send}>
            <Sparkles size={14} aria-hidden /> {t("Draft from text")} <ArrowUp size={14} aria-hidden />
          </button>
        </div>
      </div>
      <p id={hintId} className="px-1 text-xs text-muted">
        {t("Dimensions like “12 x 8 m, walls 3 m high” are read on this server; nothing is sent anywhere.")}
      </p>
      {m.isError && <ErrorState error={needsDimensions
        ? new Error(t("Could not read every part of this text on the server. Write sizes like “12 x 8 m, wall height 3 m, wall thickness 25 cm”."))
        : m.error} />}
    </div>
  );
}
