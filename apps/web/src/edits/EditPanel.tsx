import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import type { Element, Revision } from "../api/client";
import { useCanModel, useEditMutations, useEdits, useRevisions } from "../api/queries";
import { useT } from "../i18n";
import { btn, btnPrimary, ErrorState, input, Panel, RoleNote } from "../ui";
import {
  canApply, canApprove, canReject, canUndo, editable, type EditAction, fieldLabel, formatValue, isStaleFor, propertyOp,
  shortDigest,
} from "./editModel";

/** P17 edit panel: propose a property change on the head revision, approve it with its digest, apply, undo. */
export function EditPanel({ el, revisionId, modelId }: { el: Element; revisionId: number; modelId: number }) {
  const revisions = useRevisions(modelId);
  const edits = useEdits(modelId);
  const m = useEditMutations(modelId);
  const { t } = useT();
  const can = useCanModel(modelId);
  const head = headOf(revisions.data ?? []);
  if (!head) return null;
  const mine = (edits.data ?? []).filter((a) => a.preview.global_id === el.global_id);
  const error = [m.propose, m.approve, m.apply, m.reject, m.undo].find((x) => x.error)?.error;

  return (
    <Panel title={t("Edit history")}>
      {!can.write ? <RoleNote /> : revisionId === head.id ? (
        <ProposeForm el={el} pending={m.propose.isPending} onPropose={(op) => m.propose.mutate(op)} />
      ) : (
        <p className="mb-2 text-xs text-muted">{t("Edits apply to the latest revision only.")}</p>
      )}
      {error && <ErrorState error={error} />}
      <ul className="space-y-2">
        {mine.map((a) => (
          <li key={a.id} data-testid={`edit-${a.id}`} className="rounded border border-line p-2 text-xs">
            <ActionCard action={a} head={head.id} revisions={revisions.data ?? []} m={m} can={can} />
          </li>
        ))}
      </ul>
    </Panel>
  );
}

const headOf = (revs: Revision[]) => revs.reduce<Revision | null>((h, r) => (h && h.seq > r.seq ? h : r), null);

function ProposeForm({ el, pending, onPropose }: {
  el: Element; pending: boolean; onPropose: (op: ReturnType<typeof propertyOp>) => void;
}) {
  const { t } = useT();
  const props = el.properties.filter((p) => editable(p.value));
  const [key, setKey] = useState("");
  const [raw, setRaw] = useState("");
  const [bad, setBad] = useState(false);
  const p = props.find((x) => `${x.pset}.${x.name}` === key);
  if (props.length === 0) return null;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!p) return;
    try {
      onPropose(propertyOp(el, p as { pset: string; name: string; value: string | number | null }, raw));
      setRaw("");
      setBad(false);
    } catch {
      setBad(true);
    }
  };
  // shortcut: property edits only in the UI; classification edits go through the API/copilot until a user asks for a form.
  return (
    <form onSubmit={submit} className="mb-2 grid grid-cols-1 gap-1">
      <label className="text-xs text-muted" htmlFor="edit-prop">{t("Proposed change")}</label>
      <select id="edit-prop" className={input} value={key} onChange={(e) => setKey(e.target.value)}>
        <option value="">—</option>
        {props.map((x) => (
          <option key={`${x.pset}.${x.name}`} value={`${x.pset}.${x.name}`}>{`${x.pset}.${x.name}`}</option>
        ))}
      </select>
      <input
        className={input}
        aria-label={t("After")}
        aria-invalid={bad}
        placeholder={p ? formatValue(p.value as string | number | null) : ""}
        value={raw}
        onChange={(e) => setRaw(e.target.value)}
      />
      <button type="submit" className={btnPrimary} disabled={!p || !raw.trim() || pending}>{t("Propose")}</button>
    </form>
  );
}

function ActionCard({ action: a, head, revisions, m, can }: {
  can: { write: boolean; approve: boolean };
  action: EditAction; head: number; revisions: Revision[]; m: ReturnType<typeof useEditMutations>;
}) {
  const { t } = useT();
  const result = revisions.find((r) => r.id === a.result_revision_id);
  const busy = [m.approve, m.apply, m.reject, m.undo].some((x) => x.isPending);
  return (
    <>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-1">
        <span className="font-medium">{fieldLabel(a.preview.path).label}</span>
        <span data-testid="edit-state">{t(a.state)}</span>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-2">
        <dt className="text-muted">{t("Before")}</dt><dd>{formatValue(a.preview.before)}</dd>
        <dt className="text-muted">{t("After")}</dt><dd>{formatValue(a.preview.after)}</dd>
        <dt className="text-muted">{t("Preview digest")}</dt><dd className="font-mono" title={a.preview_digest}>{shortDigest(a.preview_digest)}</dd>
        <dt className="text-muted">{t("Proposed by")}</dt><dd>{a.proposed_by}</dd>
      </dl>
      {isStaleFor(a, head) && <p className="mt-1 text-warn">{t("This proposal is out of date: the model has a newer revision.")}</p>}
      {a.state === "failed" && <p className="mt-1 text-bad">{t("Edit failed")}{a.error_code ? `: ${a.error_code}` : ""}</p>}
      {result && (
        <Link className="mt-1 block underline" to={`/revisions/${result.id}/explorer`}>
          {t("Applied as revision {seq}").replace("{seq}", String(result.seq))}
        </Link>
      )}
      <div className="mt-1 flex flex-wrap gap-1">
        {can.approve && canApprove(a, head) && <button className={btnPrimary} disabled={busy} onClick={() => m.approve.mutate(a)}>{t("Approve")}</button>}
        {can.approve && canApply(a, head) && <button className={btnPrimary} disabled={busy} onClick={() => m.apply.mutate(a)}>{t("Apply")}</button>}
        {can.write && canReject(a) && <button className={btn} disabled={busy} onClick={() => m.reject.mutate(a)}>{t("Reject")}</button>}
        {can.approve && canUndo(a, head) && <button className={btn} disabled={busy} onClick={() => m.undo.mutate(a)}>{t("Undo")}</button>}
      </div>
    </>
  );
}
