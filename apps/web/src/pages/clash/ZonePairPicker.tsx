import { useT } from "../../i18n";
import { input } from "../../ui";
import { splitPatterns, type ZoneElementGlobs } from "./zonePairs";

type Props = {
  models: readonly { id: number; name: string }[];
  elementGlobs: ZoneElementGlobs;
  runGlobs: string;
  onChange: (id: number, globs: string | undefined) => void;
};

export function ZonePairPicker({ models, elementGlobs, runGlobs, onChange }: Props) {
  const { t } = useT();
  const label = t("Zone names");
  const placeholder = splitPatterns(runGlobs).length ? runGlobs : t("All spaces");
  return (
    <fieldset className="space-y-1 text-xs text-muted">
      <legend>{t("Elements from")}</legend>
      {models.map(({ id, name }) => (
        <div key={id} className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1 text-fg">
            <input type="checkbox" checked={elementGlobs[id] != null} onChange={(e) => onChange(id, e.target.checked ? "" : undefined)} />
            {name}
          </label>
          {elementGlobs[id] != null && (
            <label className="flex items-center gap-1">
              {label}
              <input
                className={`${input} text-fg`}
                aria-label={`${name} · ${label}`}
                placeholder={placeholder}
                value={elementGlobs[id]}
                onChange={(e) => onChange(id, e.target.value)}
              />
            </label>
          )}
        </div>
      ))}
      {models.every(({ id }) => elementGlobs[id] == null) && <p>{t("Select at least one element model.")}</p>}
    </fieldset>
  );
}
