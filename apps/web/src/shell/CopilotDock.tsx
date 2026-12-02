import { X } from "lucide-react";
import { ProjectChat } from "../copilot/CopilotChat";
import { useT } from "../i18n";
import { useActiveViewer } from "./activeViewer";
import { copilotShortcutLabel, onMac } from "./copilotShortcut";
import type { RouteContext } from "./commands";

/** Right-side Copilot drawer on every workspace page; it tells Copilot where the user is. */
export function CopilotDock({ ctx, onClose }: { ctx: RouteContext; onClose: () => void }) {
  const { t } = useT();
  const { selected } = useActiveViewer();
  const context = [
    ctx.revisionId != null && `revision ${ctx.revisionId}`,
    selected && `selected element GlobalId ${selected}`,
  ].filter(Boolean);
  return (
    <aside aria-label={t("Copilot dock")} className="panel-enter absolute inset-y-0 right-0 z-20 flex w-96 max-w-full shrink-0 flex-col border-l border-line/60 bg-bg lg:static">
      <div className="flex h-8 shrink-0 items-center border-b border-line/60 bg-panel px-2 text-xs text-muted">
        <span className="font-medium">{t("Copilot")}</span>
        <kbd className="ml-2 font-mono text-[10px] text-muted">{copilotShortcutLabel(onMac())}</kbd>
        <button type="button" aria-label={t("Close Copilot")} title={t("Close Copilot")} onClick={onClose} className="ml-auto cursor-pointer rounded-md p-1 transition-colors hover:bg-raised hover:text-fg">
          <X size={14} aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1">
        {ctx.projectId != null ? (
          <ProjectChat key={ctx.projectId} projectId={ctx.projectId} compact context={context.length ? `[Context: ${context.join(", ")}]` : undefined} />
        ) : (
          <p className="p-4 text-sm text-muted">{t("Open a project to ask Copilot about it.")}</p>
        )}
      </div>
    </aside>
  );
}
