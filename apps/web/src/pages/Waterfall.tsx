import type { ComparisonSummary } from "../api/client";
import { fmt, num } from "../ui";
import { tokenLabel, useT } from "../i18n";
import { buildSteps } from "./waterfall-steps";

const AXIS_PAD = 5;

/** Base score → one floating bar per dimension's contribution change → head score. */
export function Waterfall({ mhi, seqs }: { mhi: ComparisonSummary["mhi"]; seqs: [number, number] }) {
  const { t } = useT();
  if (mhi.base == null || mhi.head == null) {
    return <p className="text-sm text-muted">{t("Score withheld in at least one revision (blocking findings), so there is no score change to break down.")}</p>;
  }
  const { steps, unchanged } = buildSteps(mhi.base, mhi.head, mhi.dimensions, seqs);
  const values = steps.flatMap((s) => [s.from, s.to]);
  // shortcut: the axis starts near the lowest value so sub-point moves stay visible; labelled below
  const lo = Math.max(0, Math.floor((Math.min(...values) - AXIS_PAD) / AXIS_PAD) * AXIS_PAD);
  const pct = (v: number) => ((v - lo) / (100 - lo)) * 100;
  return (
    <figure className="space-y-1.5 text-sm">
      {steps.map((s) => {
        const [a, b] = [Math.max(lo, Math.min(s.from, s.to)), Math.max(s.from, s.to)];
        const color = s.kind === "total" ? "bg-muted" : s.kind === "up" ? "bg-ok" : "bg-sev-high";
        return (
          <div key={s.label} className="grid grid-cols-[minmax(0,9rem)_minmax(3rem,1fr)_auto] items-center gap-2">
            <span className="truncate font-mono text-xs text-muted" title={s.label}>{s.kind === "total" ? s.label : tokenLabel(t, s.label)}</span>
            <div className="relative h-3 overflow-hidden rounded-sm bg-raised">
              <div className={`absolute inset-y-0 rounded-sm ${color}`} style={{ left: `${pct(a)}%`, width: `max(2px, ${pct(b) - pct(a)}%)` }} />
            </div>
            <span className={`${num} min-w-14 text-xs`}>{s.kind === "total" ? fmt(s.to) : `${s.to > s.from ? "+" : "−"}${fmt(Math.abs(s.to - s.from))}`}</span>
          </div>
        );
      })}
      <figcaption className="border-t border-line pt-1.5 font-mono text-xs tabular-nums text-muted">
        {t("Axis {lo}–100 MHI points.", { lo })}
        {unchanged > 0 && " " + t("Dimensions unchanged: {n}.", { n: unchanged })}
      </figcaption>
    </figure>
  );
}
