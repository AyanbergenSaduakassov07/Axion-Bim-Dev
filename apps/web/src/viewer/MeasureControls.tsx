import { Ruler } from "lucide-react";
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { fmt } from "../ui";
import type { Measurement } from "./measure";
import type { Viewer } from "./viewer";

type State = { on: false } | { on: true; result: Measurement | null };

export function MeasureControls({ viewer }: { viewer: Viewer }) {
  const [state, setState] = useState<State>({ on: false });
  const { t } = useT();

  useEffect(() => {
    if (!state.on) return;
    viewer.setMeasuring((result) => setState({ on: true, result }));
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setState({ on: false });
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      viewer.setMeasuring(null);
    };
  }, [viewer, state.on]);

  const m = state.on ? state.result : null;
  return (
    <div className="absolute bottom-2 right-2 max-w-[calc(100%-1rem)] rounded border border-line bg-raised/95 p-1 text-xs shadow">
      <button
        type="button"
        aria-pressed={state.on}
        onClick={() => setState(state.on ? { on: false } : { on: true, result: null })}
        className={`flex items-center gap-1 rounded px-2 py-1 hover:bg-panel focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent ${state.on ? "bg-panel text-accent" : "text-muted"}`}
      >
        <Ruler size={14} aria-hidden />
        {t("Measure")}
      </button>
      {state.on && (
        <div className="px-2 pb-1 pt-1" aria-live="polite">
          {m ? (
            <dl className="grid grid-cols-[auto_auto] gap-x-3" data-testid="measure-result">
              <dt>{t("Distance")}</dt>
              <dd className="font-mono">{fmt(m.distance, 3)} m</dd>
              <dt className="text-muted">{t("Horizontal")}</dt>
              <dd className="font-mono text-muted">{fmt(m.horizontal, 3)} m</dd>
              <dt className="text-muted">{t("Vertical")}</dt>
              <dd className="font-mono text-muted">{fmt(m.vertical, 3)} m</dd>
            </dl>
          ) : (
            <p className="text-muted">{t("Click two points on the model. Esc stops.")}</p>
          )}
          <p className="mt-1 max-w-56 text-[10px] text-muted">
            {t("Between picked surface points; precision follows the display mesh.")}
          </p>
        </div>
      )}
    </div>
  );
}
