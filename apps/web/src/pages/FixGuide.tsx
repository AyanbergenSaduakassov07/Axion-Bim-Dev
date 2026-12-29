import { Link } from "react-router";
import type { Finding } from "../api/client";
import { useCanModel } from "../api/queries";
import { useT } from "../i18n";
import { btn } from "../ui";
import { guidanceSections } from "./fix-loop";

/** How to fix a finding (when the API sends guidance), then the way to verify: upload the next revision. */
export function FixGuide({ finding, modelId }: { finding: Finding; modelId: number | undefined }) {
  const { t } = useT();
  const { write } = useCanModel(modelId);
  const sections = guidanceSections((finding as Finding & { fix_guidance?: unknown }).fix_guidance);
  const open = finding.status === "fail" || finding.status === "warning";
  const heading: Record<string, string> = { summary: "", revit: "Revit", archicad: "Archicad", notes: t("Not verified") };
  if (!sections.length && !open) return null;
  return (
    <div className="space-y-1 rounded border border-line p-2" data-testid="fix-guide">
      <div className="font-medium">{t("How to fix")}</div>
      {sections.map((s) => (
        <div key={s.key}>
          {(heading[s.key] ?? s.key) && <div className="text-xs text-muted">{heading[s.key] ?? s.key}</div>}
          {s.lines.length === 1 ? <p>{s.lines[0]}</p> : <ol className="list-decimal pl-5">{s.lines.map((line) => <li key={line}>{line}</li>)}</ol>}
        </div>
      ))}
      {open && <p className="text-xs text-muted">{t("Fix the model, upload it as a new revision and compare: the finding shows as resolved or still open.")}</p>}
      {open && write && modelId != null && <Link className={btn} to={`/models/${modelId}/upload`}>{t("Upload a new revision")}</Link>}
    </div>
  );
}
