import { GitCompareArrows, LoaderCircle } from "lucide-react";
import type { Comparison, IdentityMatch } from "../api/client";
import { useDecideMatch, useIdentityMatches, useRequestComparison } from "../api/queries";
import { btn, btnPrimary, Panel, Q } from "../ui";
import { useT } from "../i18n";

type T = ReturnType<typeof useT>["t"];

// stable codes from src/axiom/revision/match.py; a reviewer decides on these, so they read as evidence
export function reasonLabel(t: T, code: string): string {
  const pct = code.match(/^properties:(\d+)$/);
  if (pct) return t("{n}% of property values equal", { n: pct[1] });
  const words: Record<string, string> = {
    tag: t("same tag"),
    origin: t("same position"),
    origin_near: t("position within 5 cm"),
    name: t("same name"),
    object_type: t("same type"),
    container: t("same storey"),
    material: t("same materials"),
  };
  return words[code] ?? code;
}

/** Likely removed → added pairs from a re-export; editors confirm, then a re-compare treats them as one element. */
export function IdentityMatches({ c, canWrite }: { c: Comparison; canWrite: boolean }) {
  const matches = useIdentityMatches(c.id);
  const ambiguous = c.summary_json.identity?.ambiguous ?? 0;
  const { t } = useT();
  if (!matches.data?.length && !ambiguous) return null;
  return (
    <div role="region" aria-label={t("Possible re-exported elements")}>
      <Panel title={t("Possible re-exported elements")}>
        <Q q={matches} rows={3}>
          {(ms: IdentityMatch[]) => <Body c={c} matches={ms} ambiguous={ambiguous} canWrite={canWrite} />}
        </Q>
      </Panel>
    </div>
  );
}

function Body({ c, matches, ambiguous, canWrite }: { c: Comparison; matches: IdentityMatch[]; ambiguous: number; canWrite: boolean }) {
  const decide = useDecideMatch(c.id);
  const recompare = useRequestComparison(c.base_revision_id, c.head_revision_id);
  const { t } = useT();
  const confirmed = matches.filter((m) => m.status === "confirmed").length;
  // this comparison already used the confirmed pairs it had; re-comparing only helps after a decision changed that set
  const stale = confirmed !== (c.summary_json.identity?.confirmed ?? 0);
  const act = (m: IdentityMatch, decision: "confirm" | "reject" | "clear", label: string) => (
    <button className={btn} disabled={decide.isPending} onClick={() => decide.mutate({ id: m.id, decision })} aria-label={`${label} ${m.base_global_id} → ${m.head_global_id}`}>
      {label}
    </button>
  );
  return (
    <div className="space-y-3 text-sm">
      <p className="text-muted">
        {t("These elements were removed and added with new GlobalIds but look the same. Nothing is matched until someone confirms it.")}
        {ambiguous > 0 && " " + t("{n} more had two equally likely partners and are not listed.", { n: ambiguous })}
      </p>
      {matches.length > 0 && (
        <div className="max-h-96 overflow-auto">
          <table className="w-full">
            <thead className="sticky top-0 bg-panel text-xs text-muted">
              <tr>
                {["Class", "Removed", "Added", "Confidence", "Why", "Decision"].map((h) => (
                  <th key={h} className="py-1 pr-3 text-left font-normal">{t(h)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matches.map((m) => (
                <tr key={m.id} className="border-t border-line align-top">
                  <td className="py-1 pr-3">{m.ifc_class}</td>
                  <td className="py-1 pr-3 font-mono text-xs">{m.base_global_id}</td>
                  <td className="py-1 pr-3 font-mono text-xs">{m.head_global_id}</td>
                  <td className="py-1 pr-3 tabular-nums">{Math.round(m.confidence * 100)}%</td>
                  <td className="py-1 pr-3">{m.reasons.map((r) => reasonLabel(t, r)).join(", ")}</td>
                  <td className="py-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={m.status === "confirmed" ? "text-ok" : m.status === "rejected" ? "text-muted" : ""}>{{ suggested: t("Not decided"), confirmed: t("Confirmed"), rejected: t("Rejected") }[m.status]}</span>
                      {canWrite && m.status === "suggested" && (
                        <>
                          {act(m, "confirm", t("Confirm"))}
                          {act(m, "reject", t("Reject"))}
                        </>
                      )}
                      {canWrite && m.status !== "suggested" && act(m, "clear", t("Undo"))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {decide.error && <p role="alert" className="text-sev-critical">{decide.error.message}</p>}
      {canWrite && (
        <div className="flex flex-wrap items-center gap-3">
          <button className={btnPrimary} disabled={!stale || recompare.busy} onClick={recompare.start}>
            {recompare.busy ? <LoaderCircle size={14} className="animate-spin" aria-hidden /> : <GitCompareArrows size={14} aria-hidden />}
            {t("Re-compare with confirmed matches")}
          </button>
          {recompare.error != null && (
            <span role="alert" className="text-sev-critical">{t("Comparison failed: {msg}", { msg: recompare.error || t("unknown error") })}</span>
          )}
        </div>
      )}
    </div>
  );
}
