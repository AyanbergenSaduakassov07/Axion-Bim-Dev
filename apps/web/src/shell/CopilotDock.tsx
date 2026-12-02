import { X } from "lucide-react";
import { ProjectChat } from "../copilot/CopilotChat";
import { CopilotMark } from "../copilot/CopilotMark";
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
      <div className="flex h-10 shrink-0 items-center gap-1.5 border-b border-line/60 bg-panel px-2 text-xs text-muted">
        <CopilotMark size={16} />
        <span className="font-medium text-fg">{t("Copilot")}</span>
        <kbd className="ml-2 font-mono text-[10px] text-muted">{copilotShortcutLabel(onMac())}</kbd>
        <button type="button" aria-label={t("Close Copilot")} title={t("Close Copilot")} onClick={onClose} className="ml-auto cursor-pointer rounded-md p-1.5 transition-colors hover:bg-raised hover:text-fg">
          <X size={16} aria-hidden />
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
