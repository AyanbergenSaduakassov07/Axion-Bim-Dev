import type { Dispatch, SetStateAction } from "react";
import { useT } from "../../i18n";
import { input } from "../../ui";
import { MAX_CLEARANCE_MM, MAX_TOLERANCE_MM, MIN_CLEARANCE_MM, pairKey, type Pair, type PairMode, type PairOverride, type PairOverrides } from "./pairSettings";

export type PairRow = { pair: Pair; label: string };

type Props = {
  formId: string;
  pairs: PairRow[];
  off: Set<string>;
  setOff: Dispatch<SetStateAction<Set<string>>>;
  mode: PairMode;
  overrides: PairOverrides;
  setOverrides: Dispatch<SetStateAction<PairOverrides>>;
};

export function PairPicker({ formId, pairs, off, setOff, mode, overrides, setOverrides }: Props) {
  const { t } = useT();
  if (!pairs.length) return null;

  const hard = mode === "hard";
  const thresholdField = hard ? "toleranceMm" : "clearanceMm";
  const thresholdLabel = hard ? t("Pair tolerance (mm)") : t("Pair clearance (mm)");
  const responsibleLabel = t("Responsible");
  const insulationLabel = t("Insulation");
  const toggle = (key: string) => setOff((current) => {
    const next = new Set(current);
    if (!next.delete(key)) next.add(key);
    return next;
  });
  const update = (key: string, change: PairOverride) =>
    setOverrides((current) => ({ ...current, [key]: { ...current[key], ...change } }));

  return (
    <fieldset className="space-y-1 text-xs text-muted" data-testid="clash-pairs">
      <legend>{t("Model pairs")}</legend>
      {pairs.map(({ pair, label }) => {
        const key = pairKey(pair);
        const checked = !off.has(key);
        return (
          <div key={key} className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <label className="flex items-center gap-1 text-fg">
              <input type="checkbox" checked={checked} onChange={() => toggle(key)} />
              {label}
            </label>
            {checked && (
              <>
                <label className="flex items-center gap-1">
                  {thresholdLabel}
                  <input
                    className={`${input} w-28 text-fg`}
                    form={formId}
                    type="number"
                    aria-label={`${label} · ${thresholdLabel}`}
                    min={hard ? 0 : MIN_CLEARANCE_MM}
                    max={hard ? MAX_TOLERANCE_MM : MAX_CLEARANCE_MM}
                    step="any"
                    placeholder={t("Run default")}
                    value={overrides[key]?.[thresholdField] ?? ""}
                    onChange={(e) => update(key, { [thresholdField]: e.target.value })}
                  />
                </label>
                {hard && (
                  <label className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      aria-label={`${label} · ${insulationLabel}`}
                      checked={overrides[key]?.insulation !== false}
                      onChange={(e) => update(key, { insulation: e.target.checked })}
                    />
                    {insulationLabel}
                  </label>
                )}
                <label className="flex items-center gap-1">
                  {responsibleLabel}
                  <input
                    className={`${input} w-32 text-fg`}
                    form={formId}
                    aria-label={`${label} · ${responsibleLabel}`}
                    maxLength={80}
                    value={overrides[key]?.responsible ?? ""}
                    onChange={(e) => update(key, { responsible: e.target.value })}
                  />
                </label>
              </>
            )}
          </div>
        );
      })}
    </fieldset>
  );
}
