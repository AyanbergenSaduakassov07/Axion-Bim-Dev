import { useState } from "react";
import type { Borehole, IfcSystem } from "../api/client";
import { useGeotechnics, useSystems } from "../api/queries";
import { useT } from "../i18n";
import { fmt } from "../ui";
import { selectElement, useActiveViewer } from "./activeViewer";

const row = "flex w-full items-center gap-1 truncate px-2 py-0.5 text-left hover:bg-raised disabled:cursor-not-allowed disabled:opacity-50";
const head = "px-2 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-muted";
const level = (v: number | null | undefined) => (v == null ? "—" : fmt(v, 2));

/** Left-panel tab: the revision's MEP systems (click isolates members in 3D) and its boreholes with strata. */
export function SystemsPanel({ revisionId }: { revisionId: number }) {
  const { t } = useT();
  const { viewer } = useActiveViewer();
  const systems = useSystems(revisionId);
  const boreholes = useGeotechnics(revisionId);
  const [isolated, setIsolated] = useState<string | null>(null);
  const noViewer = viewer ? undefined : t("Open the explorer to isolate in 3D.");

  const isolate = (s: IfcSystem | null) => {
    setIsolated(s?.global_id ?? null);
    void viewer?.isolate(s ? s.member_global_ids : null);
  };

  return (
    <div className="text-sm">
      <h2 className={head}>{t("Systems")}</h2>
      {systems.isError && <p className="px-2 text-xs text-sev-critical">{systems.error.message}</p>}
      {systems.data?.length === 0 && <p className="px-2 text-xs text-muted">{t("No systems in this revision.")}</p>}
      <ul>
        {systems.data?.map((s) => (
          <li key={s.step_id}>
            <button type="button" className={`${row} ${isolated === s.global_id ? "text-accent" : ""}`} aria-pressed={isolated === s.global_id} disabled={!viewer} title={noViewer} onClick={() => isolate(s)}>
              <span className="truncate">{s.name ?? s.class}</span>
              <span className="ml-auto shrink-0 font-mono text-[10px] text-muted">{s.predefined_type ?? ""} · {s.member_global_ids.length}</span>
            </button>
          </li>
        ))}
      </ul>
      {isolated && <button type="button" className={`${row} text-accent`} onClick={() => isolate(null)}>{t("Show all")}</button>}

      <h2 className={head}>{t("Geotechnics")}</h2>
      {boreholes.isError && <p className="px-2 text-xs text-sev-critical">{boreholes.error.message}</p>}
      {boreholes.data?.length === 0 && <p className="px-2 text-xs text-muted">{t("No boreholes in this revision.")}</p>}
      <ul>{boreholes.data?.map((b) => <BoreholeItem key={b.step_id} b={b} />)}</ul>
    </div>
  );
}

function BoreholeItem({ b }: { b: Borehole }) {
  const pick = (gid: string | null | undefined) => gid && selectElement(gid);
  return (
    <li>
      <button type="button" className={row} onClick={() => pick(b.global_id)}>
        <span className="truncate">{b.name ?? b.class}</span>
        <span className="ml-auto shrink-0 font-mono text-[10px] text-muted">{level(b.top_level)} … {level(b.bottom_level)}</span>
      </button>
      <ul>
        {b.strata.map((s) => (
          <li key={s.step_id}>
            <button type="button" className={`${row} pl-5 text-xs`} onClick={() => pick(s.global_id)}>
              <span className="truncate">{s.name ?? s.class}</span>
              <span className="ml-auto shrink-0 font-mono text-[10px] text-muted">{level(s.top_level)} … {level(s.bottom_level)}</span>
            </button>
          </li>
        ))}
      </ul>
    </li>
  );
}
