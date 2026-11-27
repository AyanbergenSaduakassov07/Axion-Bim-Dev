import { useIsFetching } from "@tanstack/react-query";
import { useT } from "../i18n";
import type { Workspace } from "./workspace";

/** Bottom status bar, like a CAD tool's: sync state, open revision and the unit system. */
export function StatusBar({ ws }: { ws: Workspace }) {
  const { t } = useT();
  const busy = useIsFetching() > 0;
  return (
    <footer className="flex h-6 items-center gap-4 border-t border-chrome-line bg-chrome-2 px-3 font-mono text-[11px] text-chrome-muted">
      <span className="flex items-center gap-1.5">
        <span aria-hidden className={`size-1.5 rounded-full ${busy ? "animate-pulse bg-pending" : "bg-proof"}`} />
        {busy ? t("Syncing…") : t("Ready")}
      </span>
      {ws.seq != null && (
        <span>
          r{ws.seq} · {ws.schema}
        </span>
      )}
      <span className="ml-auto">{t("SI units")} · m, m², m³</span>
      <span className="hidden sm:inline">axiom bim</span>
    </footer>
  );
}
