import { BoxSelect, RotateCcw } from "lucide-react";
import { useId, useState } from "react";
import { useT } from "../i18n";
import { btn, fmt } from "../ui";
import { FULL_SECTION, type Extent } from "./scene";
import type { Viewer } from "./viewer";

export function SectionControls({ viewer, extent }: { viewer: Viewer; extent: Extent }) {
  const [range, setRange] = useState(FULL_SECTION);
  const [open, setOpen] = useState(false);
  const { t } = useT();
  const panelId = useId();
  const coordinateLabelId = `${panelId}-label`;
  const axes = ["X", "Y", "Z"] as const;
  const adjust = (edge: keyof Extent, axis: number, value: number) => {
    const values = [...range[edge]] as Extent["min"];
    values[axis] = value;
    const next = { ...range, [edge]: values };
    setRange(next);
    viewer.setSection(next);
  };
  const reset = () => {
    setRange(FULL_SECTION);
    viewer.setSection(null);
  };

  return (
    <>
      <button
        type="button"
        aria-label={t("Section box")}
        title={t("Section box")}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
        className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-md text-muted transition-colors hover:bg-panel hover:text-fg aria-expanded:bg-panel aria-expanded:text-accent"
      >
        <BoxSelect size={16} aria-hidden />
      </button>
      <div id={panelId} hidden={!open} role="group" aria-labelledby={coordinateLabelId}
        className="absolute left-2 top-2 max-h-[calc(100%-5rem)] w-44 max-w-[calc(100%-1rem)] space-y-2 overflow-y-auto rounded border border-line bg-raised/95 p-2 text-xs shadow">
        <p id={coordinateLabelId} className="text-muted">{t("Recentred scene coordinates")}</p>
        {axes.map((axis, index) => (
          <fieldset key={axis} className="space-y-1">
            <legend className="font-semibold">{axis}</legend>
            {(["min", "max"] as const).map((edge) => {
              const label = edge === "min" ? t("Minimum {axis}", { axis }) : t("Maximum {axis}", { axis });
              const length = extent.max[index] - extent.min[index];
              const position = extent.min[index] + length * range[edge][index] / 100;
              return (
                <label key={edge} className="block">
                  <span className="flex justify-between gap-1">
                    <span>{label}</span>
                    <span aria-hidden>{fmt(position, 2)} m</span>
                  </span>
                  <input
                    type="range"
                    className="block w-full accent-accent focus-visible:outline-2 focus-visible:outline-accent"
                    aria-valuetext={`${fmt(position, 2)} m`}
                    min={edge === "min" ? 0 : range.min[index]}
                    max={edge === "max" ? 100 : range.max[index]}
                    value={range[edge][index]}
                    disabled={length === 0}
                    onChange={(e) => adjust(edge, index, e.currentTarget.valueAsNumber)}
                  />
                </label>
              );
            })}
          </fieldset>
        ))}
        <button type="button" className={btn} title={t("Reset section box")} onClick={reset}>
          <RotateCcw size={14} aria-hidden />
          {t("Reset section box")}
        </button>
      </div>
    </>
  );
}
